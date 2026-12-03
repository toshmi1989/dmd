/* Bir martalik koʻchirish: vositadagi bayonnomalar (PROTO) → descriptions/dict/dict.fd.proto.<bayonnoma>.json.
   Matnlar ruscha va oʻzbekcha (lotin yozuvida). Referenslar: kattalar uchun bitta yoki jinsga qarab — maʼlumot boʻlib;
   yoshga qarab murakkab meʼyor (masalan, bolalarda jigar oʻlchami) — «builtin», vositaning kodida qoladi.
   code_uses — vosita kodida (hisob-kitob, xulosa, tavsiya, ziddiyat) ishlatiladigan maydonlar: ularni yashirish yoki turini oʻzgartirish ogohlantiriladi.
   Ishga tushirish: node tools/extract-fd-protocols.mjs (avval node tools/build-fd-tool.mjs). Mavjud tavsiflar ustidan yoziladi — faqat birinchi koʻchirishda. */
import { createServer } from 'node:http';
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const html = readFileSync(join(root, 'public', 'fd-tool', 'index.html'));
const srv = createServer((_, res) => { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(html); }).listen(0);
const port = srv.address().port;
const { chromium } = createRequire(import.meta.url)('playwright');
const b = await chromium.launch();
const page = await b.newPage();
await page.goto(`http://127.0.0.1:${port}/`);
const out = await page.evaluate(() => {
  const L = x => (Array.isArray(x) ? { ru: x[0], uz: window.fdLat(x[1]) } : { ru: x, uz: window.fdLat(x) });
  const U = u => (u == null || u === '' ? undefined : Array.isArray(u) ? { ru: u[0], uz: window.fdLat(u[1]) } : { ru: u, uz: window.fdUnitLat(u) });
  const same = (a, c) => JSON.stringify(a) === JSON.stringify(c);
  const norm = n => {
    if (!n) return null;
    if (typeof n !== 'function') return { adult: n };
    const m = n({ age: 40, months: 480, sex: 'm' }), f = n({ age: 40, months: 480, sex: 'f' }), x = n({ age: 40, months: 480, sex: '' });
    const kid = n({ age: 10, months: 120, sex: 'm' }), kidf = n({ age: 10, months: 120, sex: 'f' });
    if (kid || kidf) return 'builtin';
    if (!m && !f) return null;
    if (same(m, f) && same(m, x)) return { adult: m };
    if (!x) return { m, f };
    return 'builtin';
  };
  const res = {};
  for (const [code, P] of Object.entries(PROTO)) {
    const src = [P.lead, P.findings, P.recs, P.conf, ...P.blocks.flatMap(b => (b.calcs || []).map(k => k.fn))].filter(Boolean).map(fn => String(fn)).join('\n');
    const uses = [...new Set([...src.matchAll(/\bv\.([a-z_][a-z0-9_]*)/g)].map(m => m[1]))].sort();
    res[code] = {
      name: L(P.name), code_uses: uses,
      blocks: P.blocks.map(b => ({
        title: L(b.title),
        fields: (b.fields || []).map(f => {
          const d = { id: f.id, type: f.type, label: L(f.label) };
          const u = U(f.unit); if (u) d.unit = u;
          if (f.range) d.range = f.range;
          for (const k of ['req', 'neutral', 'manual', 'lim', 'wide']) if (f[k]) d[k] = true;
          if (f.adultOnly) d.adult_only = true;
          if (f.showIf) d.show_if = f.showIf;
          const n = norm(f.norm); if (n) d.norm = n;
          if (f.opts) d.opts = f.opts.map(o => ({ v: o.v, label: L(o.label), ...(o.normal ? { normal: true } : {}), ...(o.concl ? { concl: L(o.concl) } : {}) }));
          if (f.items) d.items = f.items.map(it => ({ id: it[0], label: L(it[1]) }));
          return d;
        }),
        ...(b.calcs ? { calcs: b.calcs.map(k => ({ id: k.id, label: L(k.label), unit: window.fdUnitLat(k.unit || ''), ...(norm(k.norm) ? { norm: norm(k.norm) } : {}) })) } : {}),
      })),
    };
  }
  return res;
});
await b.close(); srv.close();
const MOD = { abdomen: 'uzi', liver: 'uzi', thyroid: 'uzi', kidneys: 'uzi', echo: 'echo', ecg: 'ecg', chest: 'xray', bone: 'xray', fluoro: 'xray', mammo: 'xray', sinus: 'xray', abdx: 'xray' };
// Faqat koʻrsatilgan bayonnomalar (masalan: node tools/extract-fd-protocols.mjs fluoro mammo) — konstruktordagi oʻzgarishlar ustidan yozilmasin.
const ONLY = process.argv.slice(2);
for (const [code, p] of Object.entries(out)) {
  if (ONLY.length && !ONLY.includes(code)) continue;
  const d = {
    code: `dict.fd.proto.${code}`, version: 1, title: p.name, module: MOD[code], proto: code,
    basis: { state: 'institution_decision', note: (['fluoro', 'mammo', 'sinus', 'abdx'].includes(code) ? 'Протокол рентгенолога, дописан к инструменту в его формате (web/fd-tool/extra-protocols.js, 03.12.2026): флюорография — приказ МЗ № 175; маммография — ACR BI-RADS, 5-е изд. (2013); пазухи и обзорная брюшной полости — общепринятый порядок описания, национального шаблона не найдено.' : 'Перенесено из инструмента диагностики заказчика (web/fd-tool/source.html, 03.12.2026).') + ' Числовые ориентиры — рабочие, до экспертной верификации. Расчёты, сборка заключения, рекомендации и противоречия — в коде инструмента; поля из code_uses ими используются.' },
    code_uses: p.code_uses, blocks: p.blocks,
  };
  writeFileSync(join(root, '..', 'descriptions', 'dict', `dict.fd.proto.${code}.json`), JSON.stringify(d, null, 2) + '\n');
  console.log(code, p.blocks.reduce((n, b) => n + b.fields.length, 0), 'maydon,', p.code_uses.length, 'kodda');
}
