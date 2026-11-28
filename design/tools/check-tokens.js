#!/usr/bin/env node
/* Dizayn-tizimga muvofiqlik tekshiruvi (TZ 8.3): ekran va komponent kodida tokenlardan tashqari
   rang, o‘lcham va davomiylik bo‘lmasligi kerak; harakatda faqat shaffoflik va transformatsiya (8.2v);
   interfeys matni koddan alohida (8.2).  Ishga tushirish: node tools/check-tokens.js   (xato bo‘lsa — chiqish kodi 1) */
'use strict';
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..');
const walk = d => fs.readdirSync(d, { withFileTypes: true }).flatMap(e => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]));
const errors = [];
const err = (f, n, msg, line) => errors.push(`${path.relative(root, f)}:${n}  ${msg}  →  ${line.trim().slice(0, 110)}`);
const strip = s => s.replace(/\/\*[\s\S]*?\*\//g, m => m.replace(/[^\n]/g, ' '));

// 1. CSS: tokens/ dan tashqarida — rang, px, vaqt literallari taqiqlangan (px faqat @media shartida).
for (const f of walk(path.join(root, 'css'))) {
  strip(fs.readFileSync(f, 'utf8')).split('\n').forEach((line, i) => {
    const body = line.replace(/@media[^{]*\{/g, '').replace(/env\([\w-]+, 0px\)/g, 'env()');
    if (/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/.test(body)) err(f, i + 1, 'rang tokensiz', line);
    if (/\b\d*\.?\d+px\b/.test(body)) err(f, i + 1, 'px tokensiz', line);
    if (/\b\d*\.?\d+m?s\b/.test(body)) err(f, i + 1, 'davomiylik tokensiz', line);
    const tr = body.match(/transition:\s*([^;]+);/);
    if (tr && tr[1].split(',').some(p => !/^\s*(opacity|transform)\b/.test(p))) err(f, i + 1, 'transition: faqat opacity/transform', line);
  });
  // @keyframes ichida faqat opacity va transform
  const css = strip(fs.readFileSync(f, 'utf8'));
  for (const m of css.matchAll(/@keyframes\s+([\w-]+)\s*\{((?:[^{}]*\{[^{}]*\})*)\s*\}/g)) {
    for (const p of m[2].matchAll(/([\w-]+)\s*:/g)) if (!['opacity', 'transform'].includes(p[1])) errors.push(`${path.relative(root, f)}  @keyframes ${m[1]}: «${p[1]}» — faqat opacity/transform`);
  }
}
// 2. JS: rang va vaqt literallari yo‘q; kirill harfi yo‘q (matnlar i18n da, lotin yozuvida).
for (const f of walk(path.join(root, 'js'))) {
  const isText = /i18n|data\.js$/.test(f);
  strip(fs.readFileSync(f, 'utf8')).split('\n').forEach((line, i) => {
    const code = line.replace(/\/\/.*$/, '');
    if (/[Ѐ-ӿ]/.test(code)) err(f, i + 1, 'kirill harfi (interfeys — lotin yozuvida)', line);
    if (isText) return;
    if (/#[0-9a-fA-F]{6}\b|rgba?\(/.test(code)) err(f, i + 1, 'rang tokensiz', line);
    if (/duration:\s*\d|setTimeout\([^)]*,\s*\d+\)/.test(code)) err(f, i + 1, 'davomiylik tokensiz', line);
    if (/style="[^"]*\d+px/.test(code)) err(f, i + 1, 'px tokensiz', line);
  });
}
// 3. Har bir t('kalit') lug‘atda bor.
global.window = {}; require(path.join(root, 'js/i18n/uz.js')); const UZ = global.window.UZ;
for (const f of walk(path.join(root, 'js'))) {
  const src = strip(fs.readFileSync(f, 'utf8'));
  for (const m of src.matchAll(/\bt\('([\w.₂]+)'[,)]/g)) if (!(m[1] in UZ)) errors.push(`${path.relative(root, f)}  i18n kaliti yo‘q: ${m[1]}`);
}
// 4. Tokenlar: harakat 300 ms dan oshmaydi; yo‘qolish paydo bo‘lishdan kamida uchdan birga qisqa.
const tok = fs.readFileSync(path.join(root, 'tokens/tokens.css'), 'utf8').split('/* ── Zichlik')[0];
const ms = n => { const m = tok.match(new RegExp(n + ':\\s*(\\d+)ms')); return m ? +m[1] : NaN; };
['--dur-instant', '--dur-fast', '--dur-base', '--dur-screen'].forEach(n => { if (!(ms(n) <= 300)) errors.push(`tokens.css  ${n} 300 ms dan katta`); });
[['--dur-fast', '--dur-fast-out'], ['--dur-base', '--dur-base-out'], ['--dur-screen', '--dur-screen-out']].forEach(([a, b]) => { if (!(ms(b) <= ms(a) * 2 / 3 + 1)) errors.push(`tokens.css  ${b} ${a} dan uchdan birga qisqa emas`); });
const sp = [...tok.matchAll(/--sp-\d+:\s*(\d+)px/g)].map(m => +m[1]);
if (sp.some(v => v % 4)) errors.push('tokens.css  oraliq 4 ga karrali emas');
const hit = tok.match(/--hit-min:\s*(\d+)px/); if (!hit || +hit[1] < 40) errors.push('tokens.css  --hit-min 40 px dan kichik');

if (errors.length) { console.error(errors.join('\n')); console.error(`\nXATO: ${errors.length} ta`); process.exit(1); }
console.log('OK: tokenlardan tashqari qiymat yo‘q; harakat qoidalari va i18n kalitlari joyida');
