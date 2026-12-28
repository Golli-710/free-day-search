#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the static site, high-value SEO landing pages, and sitemap."""
import argparse
import hashlib
import calendar
import html
import json
import os
import re
import shutil
from datetime import date, timedelta
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import quote, urlencode
from breadcrumbs import add_breadcrumbs
from foundation import add_foundation
from editorial_guides import add_guides

ROOT = Path(__file__).resolve().parent.parent
SITE_FILES = ["index.html", "app.js", "data.js", "styles.css", "favicon.svg", "analytics.js"]
AREAS = [("tokyo", "東京都"), ("kanagawa", "神奈川県"), ("osaka", "大阪府"), ("chiba", "千葉県"), ("saitama", "埼玉県"), ("gunma", "群馬県"), ("ibaraki", "茨城県")]
CATEGORIES = ["美術館", "博物館", "科学館", "動物園", "水族館", "植物園", "庭園", "工場見学", "展望施設"]
CATEGORY_SLUGS = {"美術館": "art-museum", "博物館": "museum", "科学館": "science-museum", "動物園": "zoo", "水族館": "aquarium", "植物園": "botanical-garden", "庭園": "garden", "工場見学": "factory-tour", "展望施設": "observation-deck"}
WEEKDAYS = ["月", "火", "水", "木", "金", "土", "日"]


def facility_data():
    """Parse the project's JSON-compatible JavaScript object literals safely."""
    source = (ROOT / "data.js").read_text(encoding="utf-8").split("window.FACILITIES =", 1)[1].split(";", 1)[0]
    out, i, quote_char, escaped = [], 0, None, False
    while i < len(source):
        char = source[i]
        if quote_char:
            out.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote_char:
                quote_char = None
            i += 1
            continue
        if char in "\"'":
            quote_char = char
            out.append('"' if char == "'" else char)
            i += 1
            continue
        if char.isalpha() or char in "_$":
            end = i + 1
            while end < len(source) and (source[end].isalnum() or source[end] in "_$"):
                end += 1
            look = end
            while look < len(source) and source[look].isspace():
                look += 1
            prior = len(out) - 1
            while prior >= 0 and out[prior].isspace():
                prior -= 1
            word = source[i:end]
            if look < len(source) and source[look] == ":" and prior >= 0 and out[prior] in "{,":
                word = json.dumps(word)
            out.append(word)
            i = end
            continue
        out.append(char)
        i += 1
    return json.loads("".join(out))


def eligible(rule):
    if rule.get("eligibility"):
        e = rule["eligibility"]
        return "general" if e.get("adult_general") else "conditional" if e.get("adult_eligible") else "excluded"
    audience = str(rule.get("audience", ""))
    if not audience:
        return "general" if rule.get("type") != "eligibility" else "excluded"
    youth = bool(re.search(r"未就学児|小学生|中学生|高校生|18歳未満|\d+歳以下", audience)) and not bool(re.search(r"60歳以上|65歳以上|70歳以上|障害|手帳|大人|一般", audience))
    student = "学生" in audience and not bool(re.search(r"小学生|中学生|高校生|大学生", audience))
    adult_condition = bool(re.search(r"60歳以上|65歳以上|70歳以上|障害|手帳", audience)) or (not youth and bool(re.search(r"市内在住|都内在住|東京都民|横浜市民|区民", audience)))
    return "excluded" if youth or student or not adult_condition else "conditional"


def approved(f):
    a = f.get("audit", {})
    fields = a.get("field_status", {})
    return a.get("status") == "confirmed" and all(fields.get(k) not in ("needs_review", "unverified") for k in ("free_rules", "free_days", "free_conditions"))


def date_rules(f):
    return [r for r in f.get("free_rules", []) if r.get("type") in {"annual_date", "holiday", "specific_date", "nth_weekday", "weekly_weekday", "nearest_weekday", "annual_period"} and eligible(r) != "excluded"]


def open_on(f, day):
    if f.get("schedule_confirmed_until") and day.isoformat() > f["schedule_confirmed_until"]:
        return False
    weekday = (day.weekday() + 1) % 7  # Match JavaScript: Sunday is 0.
    if "open_weekdays" in f and weekday not in f["open_weekdays"]:
        return False
    if weekday in f.get("closed_weekdays", []) and not (day.strftime("%m-%d") in f.get("open_month_days", []) or (day in holidays(day.year) and weekday in f.get("open_on_holidays", []))):
        return False
    if f.get("closed_holidays") and day in holidays(day.year):
        return False
    if f.get("closed_day_after_holiday") and day - timedelta(days=1) in holidays(day.year):
        return False
    # Shift only the holiday that coincides with this facility's usual closure.
    for offset in range(1, 8):
        holiday = day - timedelta(days=offset)
        if (holiday.weekday() + 1) % 7 not in f.get("holiday_shifted_closure_weekdays", []) or holiday not in holidays(holiday.year):
            continue
        closure = holiday + timedelta(days=1)
        if f.get("holiday_closure_shift") == "next_weekday":
            while closure.weekday() >= 5 or closure in holidays(closure.year):
                closure += timedelta(days=1)
        if f.get("holiday_closure_shift") == "next_nonholiday":
            while closure in holidays(closure.year):
                closure += timedelta(days=1)
        if day == closure:
            return False
    if any(weekday == rule["weekday"] and rule.get("month") in (None, day.month) and (day.day - 1) // 7 + 1 == rule["ordinal"] for rule in f.get("closed_nth_weekdays", [])):
        return False
    if day.strftime("%m-%d") in f.get("closed_month_days", []) or day.isoformat() in f.get("closed_dates", []):
        return False
    return True


def has_always(f, day=None):
    return not f.get("reservation_required") and approved(f) and any(r.get("type") == "always_free" for r in f.get("free_rules", [])) and (day is None or open_on(f, day))


def equinox(year, spring):
    if not 1980 <= year <= 2099:
        return None
    base = year - 1980
    return int((20.8431 if spring else 23.2488) + 0.242194 * base - base // 4)


def nth_weekday(year, month, ordinal, weekday):
    first = date(year, month, 1)
    day = 1 + ((weekday - first.weekday() - 1) % 7) + (ordinal - 1) * 7
    try:
        return date(year, month, day)
    except ValueError:
        return None


def holidays(year):
    names = {}
    for y in (year - 1, year):
        fixed = [(1, 1, "元日"), (2, 11, "建国記念の日"), (2, 23, "天皇誕生日"), (4, 29, "昭和の日"), (5, 3, "憲法記念日"), (5, 4, "みどりの日"), (5, 5, "こどもの日"), (8, 11, "山の日"), (11, 3, "文化の日"), (11, 23, "勤労感謝の日")]
        for m, d, name in fixed:
            names[date(y, m, d)] = name
        for m, n, name in [(1, 2, "成人の日"), (7, 3, "海の日"), (9, 3, "敬老の日"), (10, 2, "スポーツの日")]:
            names[nth_weekday(y, m, n, 0)] = name
        for m, spring in [(3, True), (9, False)]:
            d = equinox(y, spring)
            if d:
                names[date(y, m, d)] = "春分の日" if spring else "秋分の日"
    for current in (date(year, 1, 2) + timedelta(days=i) for i in range(364)):
        if current.year != year:
            break
        if current not in names and current - timedelta(days=1) in names and current + timedelta(days=1) in names:
            names[current] = "国民の休日"
    for holiday in list(names):
        if holiday.weekday() == 6:
            substitute = holiday + timedelta(days=1)
            while substitute in names:
                substitute += timedelta(days=1)
            if substitute.year == year:
                names[substitute] = "振替休日"
    return {d: n for d, n in names.items() if d.year == year}


def movable(label, year):
    for pattern, month, ordinal in [("成人の日", 1, 2), ("海の日", 7, 3), ("敬老の日", 9, 3), ("スポーツの日|体育の日", 10, 2)]:
        if re.search(pattern, label):
            return nth_weekday(year, month, ordinal, 0)
    if "春分の日" in label:
        d = equinox(year, True)
        return date(year, 3, d) if d else None
    if "秋分の日" in label:
        d = equinox(year, False)
        return date(year, 9, d) if d else None
    return None


def matches(rule, day):
    typ = rule["type"]
    md = day.strftime("%m-%d")
    if typ in ("annual_date", "holiday"):
        moved = movable(str(rule.get("label", "")), day.year)
        return moved == day if moved else md == rule.get("month_day")
    if typ == "specific_date":
        return day.isoformat() == rule.get("date")
    if typ == "nth_weekday":
        return (rule.get("month", 0) in (0, day.month) and day.month not in rule.get("excluded_months", []) and day.weekday() == (rule.get("weekday", -1) + 6) % 7 and (day.day - 1) // 7 + 1 == rule.get("ordinal"))
    if typ == "weekly_weekday":
        return day.weekday() == (rule.get("weekday", -1) + 6) % 7
    if typ == "nearest_weekday":
        if day.month != rule.get("month"):
            return False
        candidates = []
        for offset in range(-7, 8):
            try:
                candidate = date(day.year, rule["month"], rule["day"]) + timedelta(days=offset)
                if candidate.weekday() == (rule.get("weekday", -1) + 6) % 7:
                    candidates.append((abs(offset), offset, candidate))
            except ValueError:
                pass
        return bool(candidates) and min(candidates)[2] == day
    if typ == "annual_period":
        return rule.get("start", "99-99") <= md <= rule.get("end", "00-00")
    return False


def free_events(f, day):
    if f.get("reservation_required") or not approved(f) or not open_on(f, day):
        return []
    found = [r for r in date_rules(f) if matches(r, day)]
    if found:
        return found
    return [{"label": "常時無料", "type": "always_free"}] if has_always(f) else []


def esc(value):
    return html.escape(str(value or ""), quote=True)


def human_date(day):
    holiday = "・祝" if day in holidays(day.year) else ""
    return f"{day.year}年{day.month}月{day.day}日（{WEEKDAYS[day.weekday()]}{holiday}）"


def reservation_free(f):
    return bool(f.get("reservation_required")) and approved(f) and any(r.get("type") == "always_free" and eligible(r) == "general" for r in f.get("free_rules", []))


def eligible_facilities(rows):
    """Confirmed facilities with adult-general or explicit conditional-adult free rules."""
    return [f for f in rows if approved(f) and (has_always(f) or date_rules(f) or reservation_free(f))]


def listing_occurrence(f, today):
    if reservation_free(f):
        return None, [r for r in f.get("free_rules", []) if r.get("type") == "always_free"]
    return next_occurrence(f, today)


def next_occurrence(f, today):
    if f.get("reservation_required") or not approved(f):
        return None
    if has_always(f):
        for offset in range(8 * 366):
            day = today + timedelta(days=offset)
            if has_always(f, day):
                return day, [{"label": "常時無料", "type": "always_free"}]
    for offset in range(8 * 366):
        day = today + timedelta(days=offset)
        if not open_on(f, day):
            continue
        found = [r for r in date_rules(f) if matches(r, day)]
        if found:
            return day, found
    return None


def visit_info_html(f, compact=False):
    info = f.get("visit_info", {})
    if info.get("status") != "confirmed" or not str(info.get("source_url", "")).startswith("https://"):
        return ""
    if compact:
        return "".join(f"<p>{label}：{esc(info[key])}</p>" for label, key in [("予約", "reservation"), ("アクセス", "access")] if info.get(key))
    fields = [("無料になる範囲", "free_scope"), ("予約・団体見学", "reservation"), ("最寄駅・アクセス", "access"), ("訪問前の確認", "notes")]
    details = "".join(f'<div><dt>{esc(label)}</dt><dd>{esc(info[key])}</dd></div>' for label, key in fields if info.get(key))
    return f'<section class="content-section visit-planning"><h2>お出かけ前に確認すること</h2><dl class="info-list">{details}</dl><p class="source-line">訪問情報の確認日：{esc(info.get("verified_at"))} ・ <a href="{esc(info["source_url"])}">予約・アクセスの公式案内</a></p></section>'


def ad_placement(name):
    # Prepared markup only: never request ads before approval/activation.
    return f'<aside class="ad-placement" data-ad-placement="{name}" aria-label="広告" hidden></aside>'


def calendar_link(base, page_path):
    parts = page_path.strip('/').split('/')
    params = {'view': 'calendar'}
    areas = dict(AREAS)
    categories = {slug: category for category, slug in CATEGORY_SLUGS.items()}
    if parts[0] in areas:
        params['prefecture'] = areas[parts[0]]
        if len(parts) > 2 and parts[1] in categories:
            params['category'] = categories[parts[1]]
    elif len(parts) == 2 and parts[0] == 'free' and parts[1] in categories:
        params['category'] = categories[parts[1]]
    return base + '?' + urlencode(params)


def museum_comparison_html(facilities, base):
    """One comparison card per eligible facility; preserve conditional free rules."""
    items = []
    for f, event_date, event_rules in facilities:
        info = f.get("visit_info", {})
        confirmed = info.get("status") == "confirmed" and str(info.get("source_url", "")).startswith("https://")
        access = info.get("access") if confirmed else None
        reservation = info.get("reservation") if confirmed else None
        always = any(r.get("type") == "always_free" for r in event_rules)
        conditional = any(eligible(r) == "conditional" for r in event_rules)
        badge = "対象条件付きで無料" if conditional else "通常の開館日に無料" if always else "特定日に無料"
        free_day = human_date(event_date) if event_date else "開館日・無料範囲を確認"
        detail = base + "facility/" + quote(f["facility_id"]) + "/"
        audience = "・".join(dict.fromkeys(r.get("audience", "") for r in event_rules if r.get("audience"))) or "大人・一般"
        fields = [("対象者", audience), ("無料になる範囲", f.get("free_conditions") or "公式情報をご確認ください"),
                  ("行きやすさ", access or "アクセス情報は詳細・公式サイトで確認"),
                  ("開館時間", f.get("hours") or "公式情報をご確認ください"),
                  ("休館日", f.get("closed") or "公式情報をご確認ください"),
                  ("予約", reservation or "予約の要否は公式サイトで確認")]
        details = "".join(f'<div><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>' for label, value in fields)
        items.append(f'<article class="museum-choice">{editorial_image(f, base)}<div class="museum-choice-body"><p class="eyebrow">{esc(f["municipality"])}</p><h2><a href="{detail}">{esc(f["name"])}</a></h2><span class="tag">{esc(badge)}</span><p class="museum-free-day">無料日：{esc(free_day)}</p><dl class="museum-facts">{details}</dl><p class="source-line">情報確認日：{esc(f.get("last_checked") or "未確認")}</p><div class="museum-choice-links"><a class="text-link" href="{detail}">施設の詳細を見る →</a><a class="text-link" href="{esc(f.get("official_url"))}" target="_blank" rel="noopener">公式の最新情報 ↗</a></div></div></article>')
    return '<div class="museum-comparisons">' + "".join(items) + '</div>'


def page_html(title, description, heading, intro, facilities, base, canonical, related, today=None, verification_meta="", page_path=""):
    today = today or date.today()
    cards = []
    for f, event_date, event_rules in facilities:
        condition = "無料・要予約（開催日・空き枠は公式確認）" if f.get("reservation_required") else "常時無料" if any(r.get("type") == "always_free" for r in event_rules) else "・".join(dict.fromkeys(r.get("label", "無料日") for r in event_rules))
        audience = "条件付き" if any(eligible(r) == "conditional" for r in event_rules) else "大人・一般"
        facility_url = f'{base}facility/{quote(f["facility_id"])}/'
        target_conditions = list(dict.fromkeys(r.get("audience", "") for r in event_rules if r.get("audience")))
        target_html = f'<p>対象条件：{esc("・".join(target_conditions))}</p>' if target_conditions else '<p>対象者：大人・一般</p>'
        cards.append(f'''<article class="facility-card">{editorial_image(f, base)}<div class="card-top"><span class="tag">{esc(f["category"])}</span><span class="muted">{esc(f["prefecture"])}・{esc(f["municipality"])}</span></div><h2><a href="{facility_url}">{esc(f["name"])}</a></h2><p class="address">{esc(f["address"])}</p><p><strong>{esc(audience)}：無料</strong></p>{target_html}<p>無料になる範囲：{esc(f.get("free_conditions", "公式サイトで確認してください。"))}</p>{visit_info_html(f, compact=True)}<p>無料日：{esc(human_date(event_date)) if event_date else ("要予約・開催日未確定" if f.get("reservation_required") else "常時無料")}</p><p>無料条件：{esc(condition)}</p><p>通常料金：{esc(f.get("regular_fee"))}</p><p>営業時間：{esc(f.get("hours") or "公式サイトで確認してください。")}</p><p>休館・休園条件：{esc(f.get("closed") or "公式サイトで確認してください。")}</p><p>最終確認日：{esc(f.get("last_checked"))}</p><p><a href="{esc(f.get("official_url"))}" target="_blank" rel="noopener">公式サイト ↗</a></p></article>''')
    listing = "\n".join(card + (ad_placement("listing-inline") if i == 3 and len(cards) > 4 else "") for i, card in enumerate(cards)) if cards else '<p class="empty">この条件で大人・一般向けに確認済みの無料日がある施設はありません。無料日や条件が未確認の施設は、無料施設として掲載していません。<a href="' + base + '">検索条件を変える</a></p>'
    museum_guide = page_path in {"tokyo/museum/free", "kanagawa/museum/free"}
    if museum_guide and facilities:
        listing = museum_comparison_html(facilities, base)
    verified_dates = [f.get("last_checked") or f.get("last_verified_date") for f, _, _ in facilities if f.get("last_checked") or f.get("last_verified_date")]
    latest_checked = max(verified_dates) if verified_dates else "確認日未登録"
    related_html = "・".join(f'<a href="{esc(url)}">{esc(label)}</a>' for label, url in related)
    robots_meta = "" if facilities else '<meta name="robots" content="noindex,follow">'
    guide_intro = ""
    context_html = f'<section class="page-context"><h2>このページで分かること</h2><p>{esc(intro)}</p><p>{len(facilities)}施設を掲載。大人・一般が対象となる確認済みルールだけで無料日を計算し、対象者限定の条件は施設ごとに表示します。掲載情報の最新確認日：{esc(latest_checked)}。各施設の確認日は一覧にも記載しています。</p><p>最新の開館・無料情報は訪問前に公式サイトをご確認ください。</p></section>'
    if museum_guide:
        context_html = f'<section class="page-context"><p>{len(facilities)}施設の無料範囲・アクセス・休館日・予約を比較。企画展や体験は別料金の場合があります。通常無料と特定日・条件付き無料を区別しています。</p><p class="source-line">各施設の確認日と公式案内を掲載。訪問前に最新情報をご確認ください。</p></section>'
    if museum_guide:
        other_path, other_label = ("kanagawa/museum/free/", "神奈川・横浜の無料博物館") if page_path.startswith("tokyo/") else ("tokyo/museum/free/", "東京の無料博物館")
        guide_intro = f'<nav class="quick-links" aria-label="博物館の探し方"><a href="{esc(calendar_link(base, page_path))}">日付から探す</a><a href="{base}{other_path}">{other_label}</a></nav>'
    schema = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": description, "url": canonical, "inLanguage": "ja", "mainEntity": {"@type": "ItemList", "numberOfItems": len(facilities), "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": f["name"], "url": f'{base}facility/{quote(f["facility_id"])}/'} for i, (f, _, _) in enumerate(facilities)]}}
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{verification_meta}{robots_meta}<title>{esc(title)}</title><meta name="description" content="{esc(description)}"><link rel="canonical" href="{esc(canonical)}"><meta property="og:locale" content="ja_JP"><meta property="og:type" content="website"><meta property="og:site_name" content="無料デー検索"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{esc(canonical)}"><meta name="twitter:card" content="summary"><link rel="icon" href="{base}favicon.svg"><link rel="stylesheet" href="{base}styles.css"><script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script></head><body><header class="site-header"><a class="brand" href="{base}"><span class="brand-mark">￥</span> 無料デー検索</a><a class="header-link" href="{base}">無料日を検索</a></header><main class="container"><a class="back-link" href="{base}">← トップへ</a><div class="page-heading"><span class="eyebrow">大人・一般向けの無料情報</span><h1>{esc(heading)}</h1>{context_html}</div>{guide_intro}<section class="cards{' museum-guide-list' if museum_guide else ''}" aria-label="無料施設一覧">{listing}</section><section class="content-section"><h2>関連ページ</h2><p>{related_html}</p><p><a href="{esc(calendar_link(base, page_path))}">無料日カレンダーを見る</a></p></section></main><footer class="site-footer"><p><strong>無料デー検索</strong> — 施設の公式情報を確認して掲載しています。</p><p>無料条件や開館日は変更される場合があります。訪問前に公式案内をご確認ください。</p></footer></body></html>'''


def facility_page_html(f, base, today, region_page, category_page, verification_meta="", related_facilities=()):
    """Server-render a crawlable, unique page for one facility."""
    canonical = f'{base}facility/{quote(f["facility_id"])}/'
    title = f'{f["name"]}の無料日・料金・営業時間｜無料デー検索'
    description = f'{f["name"]}（{f["prefecture"]}{f["municipality"]}）の無料日と条件、通常料金、営業時間、公式情報を掲載。大人・一般を基本に確認状況も表示します。'
    status = f.get("audit", {}).get("status", f.get("audit_status", "unverified"))
    is_approved = approved(f)
    occurrence = next_occurrence(f, today) if is_approved else None
    if occurrence:
        next_text = human_date(occurrence[0]) if occurrence[1][0].get("type") != "always_free" else "常時無料（開館日に限る）"
        next_rules = list(dict.fromkeys(r.get("label", "無料日") for r in occurrence[1]))
    else:
        next_text = "日付要確認（情報確認中）" if status == "needs_review" else "公式情報を確認できていません"
        next_rules = []
    if reservation_free(f):
        next_text = "無料・要予約（開催日・空き枠は公式確認）"
    audience_rules = [r for r in f.get("free_rules", []) if r.get("audience") or r.get("type") == "eligibility"]
    audience_text = list(dict.fromkeys(r.get("audience", "対象者条件") for r in audience_rules))
    rules = [r.get("label", "") for r in f.get("free_rules", []) if r.get("type") not in {"eligibility", "always_free"} and r.get("label")]
    condition = f.get("free_conditions") or f.get("free_condition") or "公式情報で無料条件を確認できていません。"
    status_text = {"confirmed": "確認済み", "needs_review": "情報確認中", "unverified": "公式情報を確認できていません"}.get(status, "情報確認中")
    adult_rules = [r for r in f.get("free_rules", []) if r.get("type") == "always_free" or r.get("type") in {"annual_date", "holiday", "specific_date", "nth_weekday", "weekly_weekday", "nearest_weekday", "annual_period"}]
    adult_eligible = is_approved and any(eligible(r) in {"general", "conditional"} for r in adult_rules)
    adult_general = is_approved and any(eligible(r) == "general" for r in adult_rules)
    issues = f.get("audit", {}).get("issues", [])
    issue_html = f'<p class="audit-notice">{esc("。".join(issues))}</p>' if issues else ""
    rule_html = "・".join(dict.fromkeys(next_rules + rules)) or ("常時無料" if any(r.get("type") == "always_free" for r in f.get("free_rules", [])) else "確認できた無料日ルールはありません")
    audience_html = "・".join(audience_text) or "大人・一般"
    source = f.get("source_url") or f.get("source") or ""
    links = [(f["prefecture"] + "の無料日カレンダー", base + "?view=calendar&prefecture=" + quote(f["prefecture"]))]
    if region_page:
        links.append((f'{f["prefecture"]}の無料施設', base + region_page + "/"))
    if category_page:
        links.append((f'無料{f["category"]}一覧', base + category_page + "/"))
    related = "・".join(f'<a href="{esc(url)}">{esc(label)}</a>' for label, url in links)
    alternatives = '<section class="content-section"><h2>同じエリアの施設も見る</h2><p>無料になる日・対象者は施設ごとに異なります。詳細で確認してください。</p><div class="cards">' + ''.join(f'<article class="facility-card"><span class="tag">{esc(item["category"])}</span><h3><a href="{base}facility/{quote(item["facility_id"])}/">{esc(item["name"])}</a></h3><p>{esc(item["prefecture"])}・{esc(item["municipality"])}</p><p>{esc(item.get("free_conditions", ""))}</p></article>' for item in related_facilities) + '</div></section>' if related_facilities else ''
    schema = {"@context": "https://schema.org", "@type": "TouristAttraction", "name": f["name"], "description": description, "url": canonical, "sameAs": f.get("official_url"), "address": {"@type": "PostalAddress", "streetAddress": f.get("address"), "addressLocality": f.get("municipality"), "addressRegion": f.get("prefecture"), "addressCountry": "JP"}}
    photo = f.get("photo")
    image_meta = '<meta name="twitter:card" content="summary">'
    if photo:
        image_url = base + photo["path"]
        schema["mainEntityOfPage"] = canonical
        schema["image"] = {"@type": "ImageObject", "contentUrl": image_url, "url": image_url,
                           "caption": photo["alt"], "creditText": photo["author"],
                           "license": photo["license_url"], "width": photo["width"], "height": photo["height"]}
        image_meta = f'<meta property="og:image" content="{esc(image_url)}"><meta property="og:image:alt" content="{esc(photo["alt"])}"><meta name="twitter:card" content="summary_large_image">'
    if f.get("lat") is not None and f.get("lon") is not None:
        schema["geo"] = {"@type": "GeoCoordinates", "latitude": f["lat"], "longitude": f["lon"]}
    adult_text = "情報確認中のため判定できません" if not is_approved else "無料" if adult_general else "条件付きで無料" if adult_eligible else "対象外（大人・一般向け条件なし）"
    return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{verification_meta}<title>{esc(title)}</title><meta name="description" content="{esc(description)}"><link rel="canonical" href="{esc(canonical)}"><meta property="og:locale" content="ja_JP"><meta property="og:type" content="website"><meta property="og:site_name" content="無料デー検索"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(description)}"><meta property="og:url" content="{esc(canonical)}">{image_meta}<link rel="icon" href="{base}favicon.svg"><link rel="stylesheet" href="{base}styles.css"><script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script></head><body><header class="site-header"><a class="brand" href="{base}"><span class="brand-mark">￥</span> 無料デー検索</a><a class="header-link" href="{base}">無料日を検索</a></header><main class="container"><a class="back-link" href="{base}">← トップへ</a><div class="detail-head"><span class="tag">{esc(f["category"])}</span><div class="page-heading"><span class="eyebrow">{esc(f["prefecture"])}・{esc(f["municipality"])}</span><h1>{esc(f["name"])}</h1><p>{esc(f["category"])}の無料日・無料条件・通常料金・営業時間をまとめています。</p></div></div><div class="detail-layout"><section class="detail-main">{editorial_image(f, base)}{issue_html}<div class="visit-summary"><div><span>通常料金</span><strong>{esc(f.get("regular_fee") or "公式で確認")}</strong></div><div><span>開館時間</span><strong>{esc(f.get("hours") or "公式で確認")}</strong></div></div><p class="visit-address">{esc(f.get("address"))}</p><a class="text-link" href="https://www.google.com/maps/search/?api=1&amp;query={quote(f.get("name", "") + " " + f.get("address", ""))}" target="_blank" rel="noopener">地図・行き方を見る ↗</a><div class="next-free-banner"><span>次回無料日</span><strong>{esc(next_text)}</strong>{f'<p>該当する無料条件：{esc("・".join(next_rules))}</p>' if next_rules else ""}</div><details class="detail-highlight"><summary>無料の範囲・対象者を確認</summary><p>大人・一般：{esc(adult_text)}</p><p>対象者条件：{esc(audience_html)}</p><p>無料条件：{esc(condition)}</p><p>無料日ルール：{esc(rule_html)}</p></details>{visit_info_html(f)}<h2>施設情報</h2><dl class="info-list"><div><dt>住所</dt><dd>{esc(f.get("address"))}</dd></div><div><dt>カテゴリ</dt><dd>{esc(f.get("category"))}</dd></div><div><dt>通常料金</dt><dd>{esc(f.get("regular_fee"))}</dd></div><div><dt>営業時間</dt><dd>{esc(f.get("hours"))}</dd></div><div><dt>定休日</dt><dd>{esc(f.get("closed"))}</dd></div><div><dt>最終確認日</dt><dd>{esc(f.get("last_checked") or f.get("last_verified_date") or "未確認")}</dd></div><div><dt>情報確認状態</dt><dd>{esc(status_text)}</dd></div></dl><p class="source-line">情報ソース：<a href="{esc(source)}" target="_blank" rel="noopener">公式情報を確認する ↗</a></p><a class="button" href="{esc(f.get("official_url"))}" target="_blank" rel="noopener">施設の公式サイトへ ↗</a>{ad_placement("facility-after-info")}{alternatives}<section class="content-section"><h2>関連ページ</h2><p>{related}</p></section></section><aside class="detail-aside"><span>おでかけ前に</span><p>営業時間や無料公開日は変更される場合があります。訪問前に最新情報を公式サイトでご確認ください。</p><a href="{esc(f.get("official_url"))}" target="_blank" rel="noopener">公式サイト ↗</a></aside></div></main><footer class="site-footer"><p><strong>無料デー検索</strong> — 施設の公式情報を確認して掲載しています。</p></footer></body></html>'''


def editorial_image(f, base):
    fid = f.get("facility_id", "")
    p = f.get("photo")
    if p:
        year = p["photographed_at"][:4]
        return f'<figure class="editorial-image"><img src="{base}{esc(p["path"])}" alt="{esc(p["alt"])}（{year}年撮影）" loading="lazy" width="{p["width"]}" height="{p["height"]}"><figcaption>写真：<a href="{esc(p["source_url"])}">{esc(p["author"])} / Wikimedia Commons</a> / <a href="{esc(p["license_url"])}">{esc(p["license"])}</a>（{year}年撮影・{esc(p["changes"])}）</figcaption></figure>'
    if fid not in {"jica-yokohama-migration-museum", "banknote-postage-museum", "kawasaki-sora-midori-science-museum"}:
        return ""
    return f'<figure class="editorial-image"><img src="{base}assets/editorial/facilities/{fid}.webp" alt="" loading="lazy" width="800" height="533"><figcaption>施設テーマのイラスト・実物ではありません</figcaption></figure>'



def validate_unique_facility_art(directory):
    seen = {}
    for image in sorted(directory.glob("*.webp")):
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        if digest in seen:
            raise ValueError(f"Duplicate facility artwork: {seen[digest]} and {image.name}")
        seen[digest] = image.name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--site-url", required=True, help="Public base URL, ending with slash")
    parser.add_argument("--output", default="_site")
    parser.add_argument("--today", help="Override date for reproducible checks (YYYY-MM-DD)")
    parser.add_argument("--google-site-verification", default=os.environ.get("GOOGLE_SITE_VERIFICATION", ""), help="Optional Search Console HTML tag verification code")
    args = parser.parse_args()
    base = args.site_url.rstrip("/") + "/"
    verification_code = args.google_site_verification.strip()
    verification_meta = f'<meta name="google-site-verification" content="{html.escape(verification_code, quote=True)}">' if verification_code else ""
    today = date.fromisoformat(args.today) if args.today else datetime.now(ZoneInfo("Asia/Tokyo")).date()
    validate_unique_facility_art(ROOT / "assets/editorial/facilities")
    out = Path(args.output).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in SITE_FILES:
        shutil.copy2(ROOT / name, out / name)
    shutil.copytree(ROOT / "assets", out / "assets", dirs_exist_ok=True)
    root_html = out / "index.html"
    root_markup = root_html.read_text(encoding="utf-8")
    root_markup = root_markup.replace("<!-- GOOGLE_SITE_VERIFICATION -->", verification_meta)
    root_markup = root_markup.replace('<link rel="canonical" href="./">', f'<link rel="canonical" href="{html.escape(base, quote=True)}">')
    root_markup = root_markup.replace('<meta property="og:url" content="./">', f'<meta property="og:url" content="{html.escape(base, quote=True)}">')
    root_html.write_text(root_markup, encoding="utf-8")
    rows = facility_data()
    photo_owners = {}
    for facility in rows:
        photo = facility.get("photo")
        if not photo:
            continue
        image = ROOT / photo["path"]
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        if digest in photo_owners:
            raise ValueError(f"Photo reused across facilities: {photo_owners[digest]} and {facility['facility_id']}")
        photo_owners[digest] = facility["facility_id"]
        if not all(photo.get(field) for field in ["source_url", "author", "license", "license_url", "photographed_at", "changes"]):
            raise ValueError(f"Missing photo credit: {facility['facility_id']}")
    eligible_rows = eligible_facilities(rows)
    urls = [base]
    page_defs = []

    # Regional/category landing pages are emitted only where at least three confirmed,
    # adult-eligible_rows facilities give the page enough inventory to be useful.
    for area_slug, prefecture in AREAS:
        area_rows = [(f, *listing_occurrence(f, today)) for f in eligible_rows if f["prefecture"] == prefecture and listing_occurrence(f, today)]
        if len(area_rows) >= 2:
            category_counts = {category: sum(entry[0]["category"] == category for entry in area_rows) for category in CATEGORIES}
            covered = "・".join(category for category in CATEGORIES if category_counts[category])
            page_defs.append((f"{area_slug}/free", f"{prefecture}で無料の日がある施設一覧｜料金・条件｜無料デー検索", f"{prefecture}で無料の日がある施設", f"{prefecture}で大人・一般向けに無料となる日を確認できた施設を{len(area_rows)}件掲載。{covered}の無料範囲・日程・予約条件を、施設の公式情報をもとに確認できます。", area_rows))
        for category in CATEGORIES:
            chosen = [entry for entry in area_rows if entry[0]["category"] == category]
            if len(chosen) >= 3:
                municipalities = list(dict.fromkeys(x[0]["municipality"] for x in chosen))
                page_defs.append((f"{area_slug}/{CATEGORY_SLUGS[category]}/free", f"{prefecture}の無料{category}一覧｜無料日・条件｜無料デー検索", f"{prefecture}の無料{category}", f"{prefecture}で無料公開日や無料条件を確認できた{category}を、{len(chosen)}施設掲載しています。{'・'.join(municipalities[:4])}の施設を比べ、次回無料日・対象者・通常料金を確認できます。", chosen))

    museum_titles = {
        "tokyo/museum/free": ("東京の無料博物館｜大人の入館料・アクセス・予約を比較", "東京都で無料で楽しめる博物館"),
        "kanagawa/museum/free": ("神奈川・横浜の無料博物館｜入館料・アクセス・予約を比較", "神奈川・横浜で無料で楽しめる博物館"),
    }
    page_defs = [(path, museum_titles[path][0] + "｜無料デー検索", museum_titles[path][1], intro, facilities)
                 if path in museum_titles else (path, title, heading, intro, facilities)
                 for path, title, heading, intro, facilities in page_defs]

    # Rolling day/week/month pages are rebuilt daily; unknown schedules never enter.
    start_week = today - timedelta(days=today.weekday())
    start_weekend = start_week + timedelta(days=5)
    if start_weekend < today:
        start_weekend = today
    end_week = start_week + timedelta(days=6)
    end_month = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    ranges = [
        ("today", today, today, "今日無料", "今日無料の施設"),
        ("tomorrow", today + timedelta(days=1), today + timedelta(days=1), "明日無料", "明日無料の施設"),
        ("this-week", max(today, start_week), end_week, "今週無料", "今週無料の日がある施設"),
        ("this-weekend", start_weekend, start_week + timedelta(days=6), "今週末無料", "今週末無料の日がある施設"),
        ("this-month", today, end_month, "今月無料", "今月無料の日がある施設"),
    ]
    for slug, first, last, period, heading in ranges:
        matches_by_id = {}
        for f in eligible_rows:
            for offset in range((last - first).days + 1):
                day = first + timedelta(days=offset)
                rules = free_events(f, day)
                if rules:
                    matches_by_id[f["facility_id"]] = (f, day, rules)
                    break
        page_defs.append((f"free/{slug}", f"{human_date(first)}の{period}施設｜無料デー検索" if first == last else f"{heading}｜無料日を日付で探す｜無料デー検索", heading, f"{human_date(first)}{f'から{human_date(last)}まで' if first != last else ''}に、大人・一般が無料になることを確認できた施設です。対象者限定の条件は施設ごとに表示します。", sorted(matches_by_id.values(), key=lambda x: (x[1], x[0]["name"]))))

    # Topic pages only exist when there is sufficient confirmed inventory overall.
    for category in CATEGORIES:
        chosen = [(f, *listing_occurrence(f, today)) for f in eligible_rows if f["category"] == category and listing_occurrence(f, today)]
        if len(chosen) >= 3:
            slug = CATEGORY_SLUGS[category]
            page_defs.append((f"free/{slug}", f"無料{category}一覧｜無料の日・条件が分かる｜無料デー検索", f"無料{category}一覧", f"掲載エリアの{category}から、無料条件を公式確認した施設を紹介します。予約・抽選制や有料体験の範囲、開催日は各施設の公式案内で確認してください。", chosen))

    always = []
    for f in eligible_rows:
        rules = [r for r in f.get("free_rules", []) if r.get("type") == "always_free" and eligible(r) == "general"]
        if rules and not f.get("reservation_required"):
            always.append((f, None, rules))
    if len(always) >= 3:
        page_defs.append(("free/always", "常時無料の施設一覧｜無料日を待たずに探す｜無料デー検索", "常時無料で利用できる施設", "特定の無料日を待たず、大人・一般向けの常時無料ルールがある施設を探せます。入館無料でも展覧会・体験・一部エリアは有料の場合があります。休館日や予約条件は各施設の詳細・公式サイトで確認してください。", always))
        root_markup = root_html.read_text(encoding="utf-8")
        root_markup = root_markup.replace('</main>', f'</main><section class="container content-section"><h2>無料日を待たずに行ける施設</h2><p>日程に合わせやすい常時無料の施設を、無料になる範囲や対象条件とともに確認できます。</p><a href="{base}free/always/">常時無料の施設一覧を見る →</a></section>', 1)
        root_html.write_text(root_markup, encoding="utf-8")

    # Emit important discovery links in the initial HTML, before app rendering.
    generated_paths = {item[0] for item in page_defs}
    guide_links = [(f"{slug}/free", f"{prefecture}の無料施設") for slug, prefecture in AREAS]
    guide_links += [("free/factory-tour", "無料の工場見学"), ("free/this-weekend", "今週末の無料施設"), ("free/this-month", "今月の無料施設")]
    guide_html = '<nav aria-label="エリアと日程の無料施設一覧"><ul>' + ''.join(f'<li><a href="{base}{path}/">{esc(label)}</a></li>' for path, label in guide_links if path in generated_paths) + '</ul></nav>'
    root_markup = root_html.read_text(encoding="utf-8")
    root_markup = root_markup.replace('常時無料の施設一覧を見る →</a></section>', '常時無料の施設一覧を見る →</a>' + guide_html + '</section>', 1)
    root_html.write_text(root_markup, encoding="utf-8")

    by_path = {item[0]: item for item in page_defs}
    area_path = {slug: f"{slug}/free" for slug, _ in AREAS if f"{slug}/free" in by_path}
    related_base = [("常時無料の施設", base + "free/always/")] + [("今日無料", base + "free/today/"), ("明日無料", base + "free/tomorrow/"), ("今週無料", base + "free/this-week/"), ("今週末無料", base + "free/this-weekend/"), ("今月無料", base + "free/this-month/")]
    for item in page_defs:
        path, title, heading, intro, facilities = item
        if path.startswith(("free/today", "free/tomorrow", "free/this-")):
            links = list(related_base)
            links += [(f"{pref}の無料施設", base + area_path[area] + "/") for area, pref in AREAS if area in area_path]
            links += [(f"無料{category}一覧", base + "free/" + CATEGORY_SLUGS[category] + "/") for category in CATEGORIES if "free/" + CATEGORY_SLUGS[category] in by_path]
        elif path.startswith("free/"):
            links = list(related_base)
            links += [(f"{pref}の無料施設", base + area_path[area] + "/") for area, pref in AREAS if area in area_path]
            links += [(f"{pref}の無料{category}", base + area + "/" + CATEGORY_SLUGS[category] + "/free/") for area, pref in AREAS for category in CATEGORIES if area + "/" + CATEGORY_SLUGS[category] + "/free" in by_path]
        elif path.endswith("/free"):
            area = path.split("/")[0]
            links = list(related_base)
            links += [(f"{dict(AREAS)[area]}の無料{category}", base + area + "/" + CATEGORY_SLUGS[category] + "/free/") for category in CATEGORIES if area + "/" + CATEGORY_SLUGS[category] + "/free" in by_path]
            links += [(f"無料{category}一覧", base + "free/" + CATEGORY_SLUGS[category] + "/") for category in CATEGORIES if "free/" + CATEGORY_SLUGS[category] in by_path]
        else:
            area, cat_slug = path.split("/")[:2]
            category = next((c for c, slug in CATEGORY_SLUGS.items() if slug == cat_slug), None)
            links = list(related_base)
            if area in area_path:
                links.append((f"{dict(AREAS)[area]}の無料施設", base + area + "/free/"))
            if category and "free/" + cat_slug in by_path:
                links.append((f"地域を問わず無料{category}", base + "free/" + cat_slug + "/"))
        canonical = base + path + "/"
        (out / path).mkdir(parents=True, exist_ok=True)
        html_page = page_html(title, f"{intro}施設の無料条件・通常料金・確認日・公式情報を掲載。", heading, intro, facilities, base, canonical, links, today, verification_meta, page_path=path)
        (out / path / "index.html").write_text(html_page, encoding="utf-8")
        if facilities:
            urls.append(canonical)

    for f in rows:
        area_slug = next((slug for slug, prefecture in AREAS if prefecture == f["prefecture"]), None)
        region_path = f"{area_slug}/free" if area_slug and f"{area_slug}/free" in by_path else None
        category_path = f"{area_slug}/{CATEGORY_SLUGS[f['category']]}/free" if area_slug and f"{area_slug}/{CATEGORY_SLUGS[f['category']]}/free" in by_path else None
        if not category_path and f"free/{CATEGORY_SLUGS[f['category']]}" in by_path:
            category_path = f"free/{CATEGORY_SLUGS[f['category']]}"
        page_path = f"facility/{quote(f['facility_id'])}"
        (out / page_path).mkdir(parents=True, exist_ok=True)
        candidates = [item for item in rows if item['facility_id'] != f['facility_id'] and item['prefecture'] == f['prefecture'] and approved(item)]
        city_key = lambda item: item['municipality'].split('市', 1)[0] if '市' in item['municipality'] else item['municipality']
        candidates.sort(key=lambda item: (city_key(item) != city_key(f), item['category'] != f['category'], item['facility_id']))
        (out / page_path / "index.html").write_text(facility_page_html(f, base, today, region_path, category_path, verification_meta, candidates[:3]), encoding="utf-8")
        urls.append(base + page_path + "/")
    urls.extend(add_foundation(ROOT, out, base, verification_meta))
    urls.extend(add_guides(out, base, rows, verification_meta))
    add_breadcrumbs(out, base, rows, AREAS)
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sitemap += [f"  <url><loc>{html.escape(url)}</loc></url>" for url in urls]
    sitemap.append("</urlset>")
    (out / "sitemap.xml").write_text("\n".join(sitemap) + "\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    (out / ".nojekyll").touch()
    print(f"Prepared {len(rows)} facilities, {len(page_defs)} landing pages, and {len(rows)} static facility pages at {base} in {out}")


if __name__ == "__main__":
    main()
