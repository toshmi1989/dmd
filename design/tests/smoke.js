/* Maketning o‘tish sinovi: yetti ekranning asosiy ssenariysi boshidan oxirigacha bosib o‘tiladi.
   Ishga tushirish: node tests/smoke.js   (Playwright kerak). Konsolda xato yoki yo‘q i18n kaliti — sinov yiqiladi. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');
const url = 'file://' + path.join(__dirname, '..', 'index.html');
let pass = 0, fail = 0;
const ok = (name, cond) => { if (cond) { pass++; console.log('PASS', name); } else { fail++; console.log('FAIL', name); } };

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error' && !/fonts\.g|ERR_|Failed to load resource/.test(m.text())) errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  const txt = sel => page.locator(sel).first().innerText();
  const disabled = async sel => (await page.locator(sel).first().getAttribute('aria-disabled')) === 'true';
  const pick = id => page.locator(`label[for="${id}"]`).click();

  // 1. Navbat
  await page.goto(url + '#navbat');
  ok('navbat: 4 kishi kutmoqda', (await txt('#c-wait')) === '4');
  await page.click('[data-act="demo-urgent"]');
  ok('navbat: shoshilinch bemor birinchi', (await txt('#waiting li')).includes('Rahimov'));
  ok('navbat: hisoblagich 5', (await txt('#c-wait')) === '5');
  await page.click('#primary');
  ok('navbat: chaqirilgan bemor qabulda', (await txt('#room')).includes('Rahimov'));
  ok('navbat: band bo‘lsa tugma sababini aytadi', await disabled('#primary') && (await txt('#primary-why')).includes('Rahimov'));
  await page.click('.toast button');
  ok('navbat: «Bekor qilish» qaytaradi', (await txt('#c-wait')) === '5');
  await page.click('#primary'); await page.click('.toast button'); await page.click('[data-act="refresh"]');
  ok('navbat: yuklanishda skelet', await page.locator('.skel').count() > 0);
  await page.waitForTimeout(400);
  // qidiruv
  await page.keyboard.press('/'); await page.keyboard.type('Karimova'); await page.keyboard.press('Enter');
  ok('qidiruv: bemor ko‘rigini ochadi', page.url().endsWith('#hamshira') && (await txt('.phead__name')).includes('Karimova'));

  // 2. Hamshira
  await page.click('#primary');
  ok('hamshira: 1-qadam tayyor, 2-qadam ochiq', (await page.getAttribute('#step-purpose', 'data-state')) === 'done' && (await page.getAttribute('#step-vitals', 'data-state')) === 'open');
  ok('hamshira: to‘ldirilmagan — tugma sababi bilan', await disabled('#primary'));
  await page.click('#step-triage .step__head');
  ok('hamshira: kutayotgan qadam ochilmaydi', (await page.getAttribute('#step-triage', 'data-state')) === 'wait');
  await page.fill('#v-sys', ''); await page.type('#v-sys', '16x2');
  ok('hamshira: harf kiritib bo‘lmaydi', (await page.inputValue('#v-sys')) === '162');
  await page.type('#v-dia', '98'); await page.type('#v-hr', '86'); await page.type('#v-temp', '36,6'); await page.type('#v-spo2', '98');
  ok('hamshira: yuqori bosim belgilanadi', (await txt('#v-dia-flag')).includes('Yuqori'));
  await page.click('#primary');
  await page.click('[data-act="rf-all-no"]'); await pick('g-state-0'); await pick('g-cons-0');
  await pick('rf-chest-1');
  ok('hamshira: xavfli belgi ogohlantirishi', (await txt('#rf-alert')).includes('103'));
  await pick('rf-chest-0'); await page.click('#primary');
  await pick('glu-1'); await page.click('#primary');
  await page.click('#primary'); // xavf omillari
  await pick('scr-a1-0');
  ok('hamshira: bog‘liq savollar yashirin', await page.locator('[name="scr-a2"]').count() === 0);
  await pick('scr-a1-1');
  ok('hamshira: bog‘liq savollar paydo bo‘ladi', await page.locator('[name="scr-a2"]').count() === 2);
  await pick('scr-a4-0'); await pick('scr-a2-1'); await pick('scr-a3-1');
  ok('hamshira: so‘rovnoma natijasi', (await txt('#scr-result')).includes('stenokardiya'));
  await page.click('#primary');
  ok('hamshira: yakunda e’tibor ro‘yxati', (await txt('#step-final')).includes('162/98'));
  await page.click('#primary');
  ok('hamshira: yuborildi belgisi', (await txt('#final-action')).includes('Yuborildi'));

  // 3. Shifokor
  await page.setViewportSize({ width: 1280, height: 420 });   // past ekran: tarix sig‘maydi, varaqlash kerak
  await page.goto(url + '#shifokor');
  ok('tarix: oxirgi 3 ta karta to‘liq, oldingilari guruhlangan', await page.locator('#hist-full .hist').count() === 3 && await page.locator('[data-act="hist-group"]').count() === 1);
  ok('tarix: eskidan yangiga', (await txt('#hist-full .hist h3')) === '2025-02-10');
  ok('tarix: ko‘rilmaguncha yangi karta ochilmaydi', await disabled('#primary') && (await txt('#primary-why')).includes('karta qoldi'));
  await page.locator('#hist-full .hist').last().scrollIntoViewIfNeeded(); await page.mouse.wheel(0, 4000); await page.waitForTimeout(300);
  ok('tarix: oxirigacha ko‘rilgach tugma ochiladi', !(await disabled('#primary')));
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.click('#primary');
  ok('tarix: yangi karta tarix ustidagi oynada', await page.locator('#win [role="dialog"]').count() === 1 && await page.locator('#hist-full .hist').count() === 3);
  await page.fill('#compl-own', 'Uyqu buzilgan'); await page.click('[data-act="win-min"]');
  ok('tarix: oyna yig‘iladi, to‘xtalgan qadam ko‘rinadi', await page.locator('#win').count() === 0 && (await txt('#dock')).includes('Shikoyatlar'));
  await page.click('[data-act="hist-group"]');
  ok('tarix: eski kartalar guruhi ochiladi', await page.locator('#hist-old .hist').count() === 2);
  await page.click('#primary');
  ok('tarix: qaytganda kiritilgan ma’lumot joyida', (await page.inputValue('#compl-own')) === 'Uyqu buzilgan');
  ok('shifokor: hamshira ma’lumotlari bloki', (await txt('#win .card--list')).includes('160/100'));
  ok('shifokor: tashxisga o‘tish hali yopiq', await disabled('#next'));
  await page.click('#primary'); await page.fill('#morbi', 'Birinchi marta'); await page.click('#primary');
  await pick('sys-heart-0'); await pick('sys-lungs-1');
  ok('shifokor: o‘zgarish bo‘lsa izoh so‘raladi', await page.locator('#sysd-lungs').count() === 1 );
  await pick('sys-lungs-0'); await pick('sys-abdomen-0'); await page.click('#primary');
  ok('shifokor: hammasi tayyor — bitta asosiy tugma', !(await disabled('#primary')) && (await txt('#primary')).includes('Tashxis'));
  await page.click('#primary');

  // 4. Tashxis va reja
  ok('tashxis: ekran ochildi', page.url().endsWith('#tashxis'));
  ok('tashxis: jinsga mos emas — sababi bilan', (await txt('#dx-list')).includes('Faqat erkaklar'));
  await page.click('[data-arg="I10"]'); await page.click('#primary');
  await page.click('[data-act="accept-suggested"]');
  ok('tashxis: tavsiya etilganlar belgilandi', await page.locator('#orders input:checked').count() === 4);
  ok('tashxis: jins va yosh bo‘yicha skrining tekshiruvi', (await txt('#orders')).includes('Skrining: ayol, 58'));
  await page.click('#primary'); await pick('ref-1'); await pick('slot-0'); await page.click('#primary');
  await page.click('#primary');
  ok('tashxis: qaytarib bo‘lmaydigan amal — tasdiq bilan', (await txt('#sign')).includes('Tasdiqlaysizmi'));
  await page.click('#primary');
  ok('tashxis: imzolandi', (await txt('#sign')).includes('imzolandi'));

  // 5. Bemor kabineti
  await page.goto(url + '#bemor');
  await page.click('#primary');
  ok('bemor: vaqt tanlanmaguncha tugma sababini aytadi', await disabled('#primary'));
  await pick('pt-slot-1'); await page.click('#primary');
  ok('bemor: yozildi', (await txt('#pt-body')).includes('09:20'));
  await page.click('[data-arg="results"]');
  ok('bemor: ko‘rilmagan natija yopiq, sababi bilan', (await txt('#pt-body')).includes('keyin ochiladi'));
  await page.click('[data-act="open-result"]'); await page.waitForTimeout(400);
  ok('bemor: natija ochildi', await page.locator('.card--result').count() === 1);

  // 6. Savollar banki
  await page.goto(url + '#savollar');
  ok('bank: adresatsiz savol — nashr yopiq', await disabled('#primary') && (await txt('#primary-why')).includes('adresat'));
  await page.click('[data-arg="a3:nurse"]');
  ok('bank: katak «so‘raydi»', (await page.getAttribute('[data-arg="a3:nurse"]', 'data-v')) === 'ask');
  ok('bank: asossiz — baribir yopiq', await disabled('#primary') && !(await txt('#primary-why')).includes('adresat'));
  await page.click('[data-act="select"][data-arg="a1"]'); await page.fill('#q-edit', 'Yangi matn'); await page.click('[data-act="save-q"]');
  ok('bank: savol bir joyda o‘zgardi, versiya oshdi', (await txt('#qt-a1')) === 'Yangi matn' && (await txt('#qv-a1')).startsWith('4'));
  await page.selectOption('#bank-set', 'brs');
  ok('bank: matn kutilmoqda — bo‘sh holat va asos', (await txt('#bank-table')).includes('olinmagan') && (await txt('#bank-side')).includes('175'));

  // 7. Tuzilma va shtat
  await page.goto(url + '#shtat');
  ok('shtat: 24 000 kishiga 8 oilaviy shifokor', (await txt('#n-famdoc')) === '8');
  await page.fill('#pop', ''); await page.type('#pop', '31000');
  ok('shtat: 31 000 → 11 (0,33 qoidasi)', (await txt('#n-famdoc')) === '11' && (await txt('#n-ped')) === '4');
  await page.fill('#pop', ''); await page.type('#pop', '9000');
  ok('shtat: tur chegarasi ogohlantirishi', (await txt('#type-note')).includes('1-tur'));
  await page.click('[data-act="reject"]');
  ok('shtat: rad etish sababsiz yopiq', await disabled('#rej-go'));
  await page.click('[data-act="reject-back"]'); await page.click('#primary');
  ok('shtat: tayinlash tasdiqlandi', (await txt('#req')).includes('Ergashev'));
  await page.click('[data-arg="h"]');
  ok('shtat: bo‘sh holat nima qilishni aytadi', await page.locator('.empty .btn').count() === 1);

  // Komponentlar; uslubni almashtirish — bitta o‘zgarish bilan
  await page.goto(url + '#komponentlar');
  const accent = () => page.evaluate(() => getComputedStyle(document.querySelector('.btn--primary')).backgroundColor);
  const a = await accent(); await page.evaluate(() => document.documentElement.style.setProperty('--color-accent', 'rgb(120, 20, 90)'));
  ok('uslub: aksent bitta o‘zgarish bilan almashadi', a !== await accent());
  await page.selectOption('#maket-motion', 'reduce');
  ok('harakat: kamaytirilganda davomiylik 0', await page.evaluate(() => UI.dur('--dur-base')) === 0);
  // tor ekran: gorizontal aylantirish yo‘q
  await page.setViewportSize({ width: 400, height: 800 });
  for (const s of ['navbat', 'hamshira', 'shifokor', 'tashxis', 'bemor', 'savollar', 'shtat', 'komponentlar']) {
    await page.goto(url + '#' + s);
    ok('400 px: ' + s + ' yon tomonga chiqmaydi', await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  }
  ok('konsolda xato yo‘q' + (errors.length ? ': ' + errors.slice(0, 3).join(' | ') : ''), errors.length === 0);
  await browser.close();
  console.log(`\n${pass} pass, ${fail} fail`);
  process.exit(fail ? 1 : 0);
})();
