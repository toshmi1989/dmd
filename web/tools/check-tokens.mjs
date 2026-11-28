#!/usr/bin/env node
/* Dizayn-tizimga muvofiqlik tekshiruvi (TZ 8.3) — design/tools/check-tokens.js ning web/src uchun varianti.
   1. CSS: tokenlardan tashqari rang, px va vaqt yoʻq (px faqat @media shartida); harakat — faqat opacity/transform.
   2. TS/TSX: rang, px va vaqt literallari yoʻq; izohlardan tashqarida kirill harfi yoʻq (matn — lotin yozuvida, i18n da).
   3. Komponentlarda inline style yoʻq.
   Ishga tushirish: npm run check:tokens  (xato boʻlsa — chiqish kodi 1) */
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, extname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = join(root, 'src');
const walk = d => readdirSync(d, { withFileTypes: true }).flatMap(e => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
const errors = [];
const err = (f, n, msg, line) => errors.push(`${relative(root, f)}:${n}  ${msg}  →  ${line.trim().slice(0, 110)}`);
const blank = m => m.replace(/[^\n]/g, ' ');
const stripCss = s => s.replace(/\/\*[\s\S]*?\*\//g, blank);
// TS: blok izohlar, JSX izohlar va qator izohlari olib tashlanadi (satr ichidagi «//» — masalan, havola — saqlanadi).
const stripTs = s => s.replace(/\/\*[\s\S]*?\*\//g, blank).split('\n').map(line => {
  let quote = null;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (quote) { if (c === '\\') i++; else if (c === quote) quote = null; }
    else if (c === '"' || c === "'" || c === '`') quote = c;
    else if (c === '/' && line[i + 1] === '/') return line.slice(0, i);
  }
  return line;
}).join('\n');

const files = walk(src);
let css = 0, ts = 0;
for (const f of files) {
  const ext = extname(f);
  if (ext === '.css') {
    css++;
    const text = stripCss(readFileSync(f, 'utf8'));
    text.split('\n').forEach((line, i) => {
      const body = line.replace(/@media[^{]*\{/g, '').replace(/env\([\w-]+, 0px\)/g, 'env()');
      if (/#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/.test(body)) err(f, i + 1, 'rang tokensiz', line);
      if (/\b\d*\.?\d+px\b/.test(body)) err(f, i + 1, 'px tokensiz', line);
      if (/\b\d*\.?\d+m?s\b/.test(body)) err(f, i + 1, 'davomiylik tokensiz', line);
      if (/[\u0400-\u04FF]/.test(body)) err(f, i + 1, 'kirill harfi', line);
      const tr = body.match(/transition:\s*([^;]+);/);
      if (tr && tr[1].split(',').some(p => !/^\s*(opacity|transform)\b/.test(p))) err(f, i + 1, 'transition: faqat opacity/transform', line);
    });
    for (const m of text.matchAll(/@keyframes\s+([\w-]+)\s*\{((?:[^{}]*\{[^{}]*\})*)\s*\}/g)) {
      for (const p of m[2].matchAll(/([\w-]+)\s*:/g)) if (!['opacity', 'transform'].includes(p[1])) errors.push(`${relative(root, f)}  @keyframes ${m[1]}: «${p[1]}» — faqat opacity/transform`);
    }
  } else if (ext === '.ts' || ext === '.tsx') {
    ts++;
    const isText = /[\\/]i18n[\\/]uz\.ts$/.test(f);
    const isTest = /\.test\.ts$/.test(f);
    stripTs(readFileSync(f, 'utf8')).split('\n').forEach((line, i) => {
      if (/[\u0400-\u04FF]/.test(line)) err(f, i + 1, 'kirill harfi (interfeys — lotin yozuvida)', line);
      if (isText || isTest) return;
      if (/#[0-9a-fA-F]{3}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{8}\b|rgba?\(|hsla?\(/.test(line)) err(f, i + 1, 'rang tokensiz', line);
      if (/\b\d*\.?\d+px\b/.test(line)) err(f, i + 1, 'px tokensiz', line);
      if (/['"`]\s*\d*\.?\d+m?s\s*['"`]|duration:\s*\d|delay:\s*\d|set(Timeout|Interval)\([^)]*,\s*\d+\s*\)/.test(line)) err(f, i + 1, 'davomiylik tokensiz', line);
      if (/\bstyle=\{/.test(line)) err(f, i + 1, 'inline style (faqat sinflar va tokenlar)', line);
    });
  }
}
// index.html ham tekshiriladi: unda uslub ham, matn ham boʻlmasligi kerak.
const html = readFileSync(join(root, 'index.html'), 'utf8');
if (/<style|style=|[\u0400-\u04FF]/.test(html)) errors.push('index.html  uslub yoki kirill harfi');

if (errors.length) { console.error(errors.join('\n')); console.error(`\nXATO: ${errors.length} ta`); process.exit(1); }
console.log(`OK: ${css} ta CSS va ${ts} ta TS/TSX fayl — tokenlardan tashqari rang, px va davomiylik yoʻq; kirill harfi yoʻq; harakat faqat opacity/transform`);
