#!/usr/bin/env node
/* Maketni bitta faylga yig‘adi (yuborish yoki nashr qilish uchun).  node tools/build-single.js <chiqish.html> [--fragment]
   --fragment: <html>/<head>/<body> siz — sahifani o‘zi o‘rab beradigan muhit uchun. */
'use strict';
const fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), out = process.argv[2], fragment = process.argv.includes('--fragment');
if (!out) { console.error('Chiqish fayli ko‘rsatilmagan'); process.exit(1); }
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const css = [...html.matchAll(/<link rel="stylesheet" href="((?!https)[^"]+)">/g)].map(m => fs.readFileSync(path.join(root, m[1]), 'utf8')).join('\n');
const js = [...html.matchAll(/<script src="([^"]+)"><\/script>/g)].map(m => fs.readFileSync(path.join(root, m[1]), 'utf8')).join('\n');
const font = html.match(/<link rel="stylesheet" href="https[^>]+>/)[0];
const body = `<title>Platforma maketi</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n${font}\n<style>\n${css}\n</style>\n<div id="root"></div>\n<script>\n${js}\nAPP.start();\n</script>\n`;
fs.writeFileSync(out, fragment ? body : `<!doctype html>\n<html lang="uz-Latn">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n</head>\n<body>\n${body}</body>\n</html>\n`);
console.log('Yozildi: ' + out + ' (' + Math.round(fs.statSync(out).size / 1024) + ' KB)');
