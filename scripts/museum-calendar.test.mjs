import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFile} from 'node:fs/promises';
const context = {window:{}, document:{querySelector(){return null;}}, Date, URL, URLSearchParams, location:{href:'https://example.com/', search:''}};
vm.runInNewContext(await readFile(new URL('../data.js', import.meta.url), 'utf8'), context);
const source = await readFile(new URL('../app.js', import.meta.url), 'utf8');
// Run the actual browser calendar code without mounting the UI.
vm.runInNewContext(source.replace('  render();\n})();', '  window.calendarCheck = openOn;\n})();'), context);
const get = id => context.window.FACILITIES.find(f => f.facility_id === id);
test('browser calendar respects museum holiday closure rules', () => {
  for (const id of ['tokyo-fire-museum','banknote-postage-museum']) {
    for (const [day, expected] of [['2026-10-12',true],['2026-10-13',false],['2026-05-04',true],['2026-05-05',true],['2026-05-06',true],['2026-05-07',false],['2026-12-29',false]]) {
      assert.equal(context.window.calendarCheck(get(id), new Date(day+'T00:00:00Z')), expected, id+' '+day);
    }
  }
  assert.equal(context.window.calendarCheck(get('police-museum'), new Date('2026-05-05T00:00:00Z')),false);
  assert.equal(context.window.calendarCheck(get('police-museum'), new Date('2026-05-06T00:00:00Z')),true);
  assert.equal(context.window.calendarCheck(get('tokyo-fire-museum'), new Date('2029-10-01T00:00:00Z')),true);
});

test('Hasseiden browser calendar excludes the complete official year-end closure',()=>{
 const f=get('yokohama-hasseiden-museum');
 for(const [day,expected] of [['2026-12-27',true],['2026-12-28',false],['2027-01-04',false],['2027-01-05',true],['2026-10-21',false],['2026-10-24',true]]){
  assert.equal(context.window.calendarCheck(f,new Date(day+'T00:00:00Z')),expected,day);
 }
});

test('new facilities honor holidays and bounded schedule confirmation',()=>{
 for(const [id,d,ok] of [
 ['jma-weather-museum','2026-10-12',true],['jma-weather-museum','2026-10-13',false],['jma-weather-museum','2026-10-14',false],
 ['jma-weather-museum','2026-11-09',false],['jma-weather-museum','2026-11-10',false],['jma-weather-museum','2026-11-11',true],
 ['nikon-museum','2026-11-21',true],['nikon-museum','2026-11-22',false],['nikon-museum','2026-11-23',false],['nikon-museum','2026-12-01',true],['nikon-museum','2026-12-06',false],['nikon-museum','2026-12-07',false],['nikon-museum','2026-12-19',true],['nikon-museum','2026-12-22',false],
 ['kodaira-gas-museum','2026-11-23',true],['kodaira-gas-museum','2026-11-24',false],['kodaira-gas-museum','2026-12-01',true],['kodaira-gas-museum','2026-12-07',false],['kodaira-gas-museum','2026-12-20',true],['kodaira-gas-museum','2026-12-22',true],
 ['suginami-animation-museum','2026-11-23',true],['suginami-animation-museum','2026-11-24',false],['suginami-animation-museum','2026-12-28',false]])
 assert.equal(context.window.calendarCheck(get(id),new Date(d+'T00:00:00Z')),ok,id+' '+d);
 assert.equal(get('postal-museum-japan').free_rules.some(r=>r.type==='always_free'),false);
});

test('Higashiyamato December calendar excludes year-end closure but not planetarium-only maintenance',()=>{
 const f=get('higashiyamato-local-museum');
 for(let day=1;day<=31;day++){
  assert.equal(context.window.calendarCheck(f,new Date('2026-12-'+String(day).padStart(2,'0')+'T00:00:00Z')),!([7,14,21,28,29,30,31].includes(day)),String(day));
 }
});

test('December museum additions preserve special opening and year-end boundaries',()=>{
 for(const [id,day,expected] of [
  ['ad-museum-tokyo','2026-12-25',true],['ad-museum-tokyo','2026-12-26',false],
  ['seiko-museum-ginza','2026-12-27',true],['seiko-museum-ginza','2026-12-28',false],
  ['intermediatheque','2026-12-14',false],['intermediatheque','2026-12-21',true],['intermediatheque','2026-12-28',true],['intermediatheque','2026-12-30',false],
  ['yokosuka-natural-cultural-museum','2026-12-08',true],['yokosuka-natural-cultural-museum','2026-12-29',false],
  ['nodai-food-agriculture-museum','2026-12-20',true],['nodai-food-agriculture-museum','2026-12-21',false]
 ]) assert.equal(context.window.calendarCheck(get(id),new Date(day+'T00:00:00Z')),expected,id+' '+day);
});

 test('gas museum year-end closure and reopening remain bounded by confirmed scope',()=>{
 const f=get('kodaira-gas-museum');
 for(const [day,expected] of [['2026-12-25',true],['2026-12-26',false],['2026-12-31',false],['2027-01-01',false],['2027-01-04',false],['2027-01-05',true],['2027-01-06',false]])
 assert.equal(context.window.calendarCheck(f,new Date(day+'T00:00:00Z')),expected,day);
 });

test('January Seiko and Yokosuka closures differ from reservation system downtime',()=>{
 for(const [id,day,expected] of [["seiko-museum-ginza", "2027-01-04", false], ["seiko-museum-ginza", "2027-01-05", true], ["seiko-museum-ginza", "2027-01-11", false], ["seiko-museum-ginza", "2027-01-19", true], ["yokosuka-natural-cultural-museum", "2027-01-03", false], ["yokosuka-natural-cultural-museum", "2027-01-04", false], ["yokosuka-natural-cultural-museum", "2027-01-05", true], ["yokosuka-natural-cultural-museum", "2027-01-11", true], ["yokosuka-natural-cultural-museum", "2027-01-12", false], ["yokosuka-natural-cultural-museum", "2027-01-18", false], ["yokosuka-natural-cultural-museum", "2027-01-25", false]]) assert.equal(context.window.calendarCheck(get(id),new Date(day+'T00:00:00Z')),expected,id+' '+day);
 assert.equal(context.window.calendarCheck(get('yokosuka-natural-cultural-museum'),new Date('2027-02-02T00:00:00Z')),false);
});

test('January five additions preserve group conditions and closure boundaries',()=>{
 for(const [id,day,expected] of [["boj-currency-museum", "2027-01-04", false], ["boj-currency-museum", "2027-01-05", true], ["boj-currency-museum", "2027-01-11", true], ["boj-currency-museum", "2027-01-12", true], ["setagaya-local-history-museum", "2027-01-04", false], ["setagaya-local-history-museum", "2027-01-05", true], ["setagaya-local-history-museum", "2027-01-11", false], ["setagaya-local-history-museum", "2027-01-12", false], ["toshima-local-history-museum", "2027-01-22", false], ["toshima-local-history-museum", "2027-01-23", true], ["omori-nori-museum", "2027-01-03", false], ["omori-nori-museum", "2027-01-04", true], ["omori-nori-museum", "2027-01-18", false], ["omori-nori-museum", "2027-01-19", true], ["suzuki-shintaro-memorial-museum", "2027-01-04", false], ["suzuki-shintaro-memorial-museum", "2027-01-05", true], ["suzuki-shintaro-memorial-museum", "2027-01-11", true], ["suzuki-shintaro-memorial-museum", "2027-01-12", false]]) assert.equal(context.window.calendarCheck(get(id),new Date(day+'T00:00:00Z')),expected,id+' '+day);
});
