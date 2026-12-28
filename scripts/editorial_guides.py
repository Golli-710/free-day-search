"""Evidence-linked editorial guides backed by the facility database."""
import html
import json

PATH = 'guides/tokyo-ginza-free-museums/'
IDS = ('intermediatheque', 'seiko-museum-ginza', 'ad-museum-tokyo')
TITLE = '東京駅・銀座・汐留の無料博物館3館｜曜日・予約・アクセスで選ぶ'
CHECKED = '2026-12-27'
SOURCES = [
 ('IMTの利用案内', 'https://www.intermediatheque.jp/ja/info/guide'),
 ('IMTの展示の特徴', 'https://www.intermediatheque.jp/ja/info/about'),
 ('セイコーの利用案内', 'https://museum.seiko.co.jp/use/'),
 ('セイコーの展示の特徴', 'https://museum.seiko.co.jp/about/'),
 ('アドミュージアムの開館案内', 'https://www.admt.jp/guide/'),
 ('アドミュージアムの見学・予約案内', 'https://www.admt.jp/guide/visit/'),
 ('アドミュージアムのアクセス', 'https://www.admt.jp/access/'),
]

def add_guides(out, base, rows, verification_meta=''):
    by_id = {f['facility_id']: f for f in rows}
    facilities = [by_id[key] for key in IDS]
    esc = lambda value: html.escape(str(value), quote=True)
    link = lambda f: base + 'facility/' + f['facility_id'] + '/'
    description = '東京駅・銀座・汐留で無料の博物館を探す方へ。学術標本・時計・広告の3館を、無料範囲、開館曜日、予約、駅からのアクセスで比較します。'
    interests = ['学術標本や展示空間に関心があるなら', '時と時計の歴史に関心があるなら', '広告の表現に関心があるなら']
    reasons = [
      '東京大学が蓄積してきた学術標本を展示するミュージアムです。丸の内のKITTE内にあり、東京駅周辺で候補を探すときに選びやすい施設です。',
      'セイコー製品だけでなく、日時計や和時計など、時計の歴史を扱います。銀座での買い物や街歩きと組み合わせる候補です。',
      '広告をテーマにした展示を探すときの候補です。開館は通常火〜土曜日の12時からなので、午前の予定や日曜日の行き先とは分けて考えましょう。',
    ]
    table = ''.join(f'<tr><th scope="row"><a href="{link(f)}">{esc(f["name"])}</a></th><td>{esc(f["regular_fee"])}</td><td>{esc(f["hours"])}</td><td>{esc(f["visit_info"]["reservation"])}</td></tr>' for f in facilities)
    sections = ''.join(f'''<section class="content-section"><h2>{esc(interests[i])}：{esc(f['name'])}</h2><p>{esc(reasons[i])}</p><dl class="info-list"><div><dt>無料の範囲</dt><dd>{esc(f['visit_info']['free_scope'])}</dd></div><div><dt>アクセス</dt><dd>{esc(f['visit_info']['access'])}</dd></div><div><dt>休館条件</dt><dd>{esc(f['closed'])}</dd></div><div><dt>予約</dt><dd>{esc(f['visit_info']['reservation'])}</dd></div></dl><p class="source-line">施設DBの確認日：{esc(f['last_checked'])}。開館判定の確認期限：{esc(f.get('schedule_confirmed_until', '期限未登録'))}。期限後の開館は断定せず公式カレンダーで確認してください。</p><p><a class="text-link" href="{link(f)}">料金・アクセス・最新の登録条件を見る →</a> ／ <a href="{esc(f['official_url'])}">公式の開館案内</a></p></section>''' for i,f in enumerate(facilities))
    sources = ''.join(f'<li><a href="{esc(url)}">{esc(label)}</a></li>' for label,url in SOURCES)
    schema = {'@context':'https://schema.org','@type':'Article','headline':TITLE,'description':description,'datePublished':'2026-12-28','dateModified':'2026-12-28','mainEntityOfPage':base+PATH,'inLanguage':'ja','author':{'@type':'Organization','name':'無料デー検索','url':base+'about/'},'about':[{'@type':'TouristAttraction','name':f['name'],'url':link(f)} for f in facilities]}
    markup = f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{verification_meta}<title>{TITLE}｜無料デー検索</title><meta name="description" content="{description}"><link rel="canonical" href="{base}{PATH}"><meta property="og:title" content="{TITLE}"><meta property="og:description" content="{description}"><meta property="og:type" content="article"><meta property="og:url" content="{base}{PATH}"><meta name="twitter:card" content="summary"><link rel="stylesheet" href="{base}styles.css"><link rel="icon" href="{base}favicon.svg"><script type="application/ld+json">{json.dumps(schema,ensure_ascii=False)}</script></head><body class="editorial-guide"><header class="site-header"><a class="brand" href="{base}">無料デー検索</a><a href="{base}tokyo/museum/free/">東京の無料博物館一覧</a></header><main class="container"><article><div class="page-heading"><span class="eyebrow">行き先の選び方</span><h1>{TITLE}</h1><p>{description}</p><p class="source-line">編集：無料デー検索 ／ 記事確認日：{CHECKED}</p></div>
    <section class="content-section"><h2>まず、興味と行く曜日で選ぶ</h2><p>学術標本ならインターメディアテク、時計ならセイコーミュージアム 銀座、広告ならアドミュージアム東京が候補です。いずれも入館無料ですが、同じ日に必ず開いているわけではありません。この記事は3館を比較するための案内で、3館すべてを一日で巡ることを前提にはしていません。</p><p>交通費・飲食・ショップでの購入は無料入館とは別です。年末年始や展示替えの臨時休館は、通常の曜日より優先して確認してください。</p></section>
    <section class="content-section"><h2>無料範囲・時間・予約を比較</h2><div style="overflow-x:auto"><table><caption>入館無料の3館（個別の最新条件は詳細・公式案内へ）</caption><thead><tr><th scope="col">施設</th><th scope="col">入館料</th><th scope="col">開館時間</th><th scope="col">予約</th></tr></thead><tbody>{table}</tbody></table></div></section>
    {sections}
    <section class="content-section"><h2>予定に合わせた組み合わせ方</h2><ul><li>東京駅周辺の予定がある：まずIMTの開館を確認。駅からの移動を短くしたいときの候補です。</li><li>銀座で予定がある：セイコーの予約枠を先に確認し、前後の街歩きを決めると予定を立てやすくなります。</li><li>火〜土曜日の午後：アドミュージアムも候補。日曜日は通常休館なので、ほかの2館の開館状況を確認してください。</li><li>雨の日：展示は屋内ですが、駅からの経路や館同士の移動がすべて屋内でつながるとは限りません。1館だけ選ぶ方法もあります。</li></ul><p>見学所要時間と館同士の移動時間は、混雑・鑑賞の仕方・経路で変わるため一律に設定していません。</p></section>
    <section class="content-section"><h2>出かける前の確認順</h2><ol><li>公式カレンダーで、訪問日の開館・臨時休館を確認する。</li><li>予約優先・団体見学など、自分の利用条件に合う手続きを確認する。</li><li>最寄駅と入口、入館締切を確認して移動を決める。</li></ol><p><a href="{base}?view=calendar&amp;prefecture=%E6%9D%B1%E4%BA%AC%E9%83%BD&amp;category=%E5%8D%9A%E7%89%A9%E9%A4%A8">東京都の博物館を日付から探す →</a></p></section>
    <section class="content-section"><h2>公式出典と編集方針</h2><p>無料範囲・通常の開館時間・予約条件と展示の特徴を公式情報で確認し、施設DBと照合して編集しました。実地訪問に基づくレビューや人気順のランキングではありません。掲載後の変更は訪問前に公式案内でご確認ください。</p><ul>{sources}</ul><p><a href="{base}about/">運営・掲載情報について</a></p></section></article></main><footer class="site-footer"><a href="{base}">無料デー検索</a></footer></body></html>'''
    target = out / PATH
    target.mkdir(parents=True, exist_ok=True)
    (target/'index.html').write_text(markup,encoding='utf-8')
    for relative in ('tokyo/museum/free/index.html', *(f'facility/{key}/index.html' for key in IDS)):
        p=out/relative
        text=p.read_text(encoding='utf-8')
        text=text.replace('</main>',f'<section class="content-section"><h2>行き先選びのガイド</h2><p><a href="{base}{PATH}">{TITLE}</a></p></section></main>',1)
        p.write_text(text,encoding='utf-8')
    return [base+PATH]
