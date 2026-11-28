#!/usr/bin/env node
/* Kontrast tekshiruvi (TZ 8.2: WCAG AA dan past emas). Matn juftliklari — 4,5:1; yorug‘ va qorong‘i mavzu.
   Ishga tushirish: node tools/check-contrast.js */
'use strict';
const fs = require('fs'), path = require('path');
const read = f => fs.readFileSync(path.join(__dirname, '..', 'tokens', f), 'utf8');
const vars = block => Object.fromEntries([...block.matchAll(/(--color-[\w-]+):\s*(#[0-9A-Fa-f]{6})/g)].map(m => [m[1], m[2]]));
const tok = read('tokens.css');
const light = vars(tok.split('/* ── Zichlik')[0]);
const dark = Object.assign({}, light, vars(tok.split(':root[data-theme="dark"]')[1].split('}')[0]));
const themes = { 'yorug‘': light, 'qorong‘i': dark };
const lum = h => { const c = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255).map(v => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
const PAIRS = [['text', 'bg'], ['text', 'surface'], ['text', 'surface-2'], ['text-muted', 'bg'], ['text-muted', 'surface'], ['text-muted', 'surface-2'],
  ['on-accent', 'accent'], ['accent', 'surface'], ['accent', 'accent-soft'], ['accent', 'bg'],
  ['ok', 'ok-soft'], ['warn', 'warn-soft'], ['danger', 'danger-soft'], ['info', 'info-soft'], ['danger', 'surface'], ['warn', 'surface'], ['ok', 'surface'], ['bg', 'text'], ['info', 'surface']];
let bad = 0;
for (const [name, v] of Object.entries(themes)) for (const [f, b] of PAIRS) {
  const r = ratio(v['--color-' + f], v['--color-' + b]);
  if (r < 4.5) { bad++; console.log(`PAST  ${name}: ${f} / ${b} = ${r.toFixed(2)}`); }
}
console.log(bad ? `\nXATO: ${bad} ta juftlik 4,5:1 dan past` : `OK: ${Object.keys(themes).length} mavzu × ${PAIRS.length} juftlik — hammasi 4,5:1 dan yuqori`);
process.exit(bad ? 1 : 0);
