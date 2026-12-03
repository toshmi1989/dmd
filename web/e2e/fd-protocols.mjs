/* Diagnostika bayonnomalari konstruktorda: tavsif (dict.fd.proto.*) vositaga qoʻllanganda natija asl vosita bilan aynan bir xil boʻlishi kerak.
   Har bir bayonnoma vositaning oʻz misolida (loadExample) toʻldiriladi va bayonnoma matni + xulosa solishtiriladi. Server kerak emas. */
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const html = readFileSync(join(root, 'public', 'fd-tool', 'index.html'));
const PROTOS = ['abdomen', 'liver', 'thyroid', 'kidneys', 'echo', 'ecg', 'chest', 'bone', 'fluoro', 'mammo', 'sinus', 'abdx'];
const defs = Object.fromEntries(PROTOS.map(p => [p, JSON.parse(readFileSync(join(root, '..', 'descriptions', 'dict', `dict.fd.proto.${p}.json`), 'utf8'))]));
const srv = createServer((_, res) => { res.writeHead(200, { 'content-type': 'text/html; charset=utf-8' }); res.end(html); }).listen(0);
const { chromium } = createRequire(import.meta.url)('playwright');
const b = await chromium.launch();
let failed = 0;
try {
  for (const proto of PROTOS) {
    const page = await b.newPage();
    const errors = []; page.on('pageerror', e => errors.push(e.message));
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    const run = async apply => page.evaluate(([p, def, apply]) => {
      const MODS_OF = { abdomen: 'uzi', liver: 'uzi', thyroid: 'uzi', kidneys: 'uzi', echo: 'echo', ecg: 'ecg', chest: 'xray', bone: 'xray', fluoro: 'xray', mammo: 'xray', sinus: 'xray', abdx: 'xray' };
      window.fdLatUnits();
      if (apply) window.fdApplyDef(p, def);
      loadExample(); S.lang = 'uz'; S.mod = MODS_OF[p]; S.proto = p; S.view = 'table';
      renderAll();
      return { text: plainText(), concl: D().concl, rec: D().rec };
    }, [proto, defs[proto], apply]);
    const before = await run(false);
    const after = await run(true);
    const same = JSON.stringify(before) === JSON.stringify(after);
    if (!same || errors.length) {
      failed++;
      const a = before.text.split('\n'), c = after.text.split('\n');
      const i = a.findIndex((x, k) => x !== c[k]);
      console.error(`✗ ${proto}: farq ${i}-qatorda:\n  asl:    ${a[i]}\n  tavsif: ${c[i]}\n  xatolar: ${errors.join(' | ')}`);
    } else console.log(`✓ ${proto}: tavsif bilan natija asl vosita bilan bir xil (${before.text.split('\n').length} qator)`);
    await page.close();
  }
} finally { await b.close(); srv.close(); }
if (failed) { console.error(`E2E fd-protocols: ${failed} ta farq`); process.exit(1); }
console.log('E2E fd-protocols: OK');
