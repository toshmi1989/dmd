/* E2E: 1-bosqich qabul mezoni — 5.1 zanjiri brauzerda boshidan oxirigacha (server/tests/test_chain.py ning ekrandagi varianti).
   Administrator → viloyat, tuman, rahbar va kadrlar xizmati → rahbar poliklinika va shtatni yaratadi → kadrlar nomzod taklif qiladi →
   rahbar tasdiqlaydi → shifokor kiradi va oʻz ish joyini koʻradi. Konsolda xato boʻlmasligi kerak.
   Ishga tushirish: npm run e2e   (PostgreSQL ishlab turishi kerak; baza — faqat dmd_dev). Barcha ismlar toʻqima. */
import { spawn } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const PORT = Number(process.env.E2E_PORT ?? 8765);
const BASE = `http://127.0.0.1:${PORT}`;
const ADMIN = { login: 'admin', password: 'Admin-parol-2026' };
const NEW_PASSWORD = 'Yangi-parol-2026';
const DIST = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'index.html');

/* ── RFC 6238 (TOTP, HMAC-SHA1, 30 soniya, 6 raqam) ── */
function base32(s) {
  const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = '';
  for (const c of s.replace(/=+$/, '').toUpperCase()) { const v = abc.indexOf(c); if (v < 0) throw new Error('base32'); bits += v.toString(2).padStart(5, '0'); }
  return Buffer.from((bits.match(/.{8}/g) ?? []).map(b => parseInt(b, 2)));
}
function totp(secret, at = Date.now()) {
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(at / 1000 / 30)));
  const h = createHmac('sha1', base32(secret)).update(counter).digest();
  const o = h[h.length - 1] & 0x0f;
  const n = ((h[o] & 0x7f) << 24) | (h[o + 1] << 16) | (h[o + 2] << 8) | h[o + 3];
  return String(n % 1_000_000).padStart(6, '0');
}
// RFC 6238, B ilova: sinov vektori (SHA-1, T = 59 s → 94287082; 6 raqam — 287082).
if (totp('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ', 59_000) !== '287082') throw new Error('TOTP: RFC 6238 vektori oʻtmadi');

/* ── Server ── */
async function waitHealth(proc) {
  for (let i = 0; i < 100; i++) {
    if (proc.exitCode != null) throw new Error('server ishga tushmadi');
    try { if ((await fetch(`${BASE}/healthz`)).ok) return; } catch { /* hali koʻtarilmagan */ }
    await new Promise(r => setTimeout(r, 200));
  }
  throw new Error('server javob bermadi');
}

let steps = 0;
const ok = msg => { steps++; console.log(`  ✓ ${msg}`); };
function assert(cond, msg) { if (!cond) throw new Error(`KUTILGAN: ${msg}`); }

let failPage = null;
const lastApi = [];
async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  try { await fetch(`${BASE}/healthz`); throw new Error(`${PORT}-port band: boshqa server ishlab turibdi`); } catch (e) { if (String(e.message).includes('band')) throw e; }
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: serverEnv(), stdio: ['ignore', 'inherit', 'inherit'] });
  const browser = await chromium.launch();
  try {
    await waitHealth(server);
    const context = await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 } });
    const page = await context.newPage();
    failPage = page;
    page.on('response', r => { if (r.url().includes('/api/')) { lastApi.push(`${r.status()} ${r.request().method()} ${new URL(r.url()).pathname}`); if (lastApi.length > 8) lastApi.shift(); } });
    page.setDefaultTimeout(10_000);

    /* Konsol: xato boʻlmasligi kerak. Kutilgan 401 javoblari brauzer tomonidan «Failed to load resource» deb yoziladi —
       ular aniq sanab oʻtilgan: sessiyasiz /api/auth/me, kod soʻralgan /api/auth/login, va ataylab uzilgan sessiya. */
    const errors = [];
    let allow401 = false;
    page.on('pageerror', e => errors.push(`pageerror: ${e.message}`));
    page.on('console', m => {
      if (m.type() !== 'error') return;
      const url = m.location().url ?? '';
      const is401 = /status of 401/.test(m.text());
      if (is401 && (/\/api\/auth\/(me|login)$/.test(url) || allow401)) return;
      errors.push(`console: ${m.text()} (${url})`);
    });
    const noErrors = () => assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);

    // E2E_SHOTS=<papka> berilsa, asosiy ekranlarning rasmi saqlanadi (koʻz bilan tekshirish uchun).
    const shot = async name => { if (process.env.E2E_SHOTS) await page.screenshot({ path: join(process.env.E2E_SHOTS, `${name}.png`) }); };
    const text = sel => page.locator(sel).first().innerText();
    const onePrimary = async () => { const n = await page.locator('[data-primary]:visible').count(); assert(n === 1, `ekranda bitta asosiy tugma, topildi: ${n}`); };
    const nav = async name => { await page.locator('.side__nav').getByRole('link', { name, exact: true }).click(); await page.locator('.page h1').filter({ hasText: name }).waitFor(); };
    const workplace = async title => { await page.locator('#workplace-title').filter({ hasText: title }).waitFor(); };
    const logout = async () => { await page.locator('#logout').click(); await page.getByRole('heading', { name: 'Tizimga kirish' }).waitFor(); };
    async function login(user, password) {
      await page.goto(`${BASE}/#/login`);
      await page.locator('#login').fill(user);
      await page.locator('#password').fill(password);
      await onePrimary();
      await page.locator('#auth-primary').click();
    }
    async function changePassword(next) {
      await page.getByRole('heading', { name: 'Parolni almashtirish' }).waitFor();
      await page.locator('#new').fill(next);
      await page.locator('#again').fill(next);
      await onePrimary();
      await page.locator('#auth-primary').click();
    }
    /** Vaqtinchalik parol: tugma → joyida tasdiqlash → login va parol bir marta koʻrsatiladi. */
    async function issueTemp(scope) {
      await scope.getByRole('button', { name: 'Vaqtinchalik parol berish' }).click();
      await scope.getByRole('button', { name: 'Ha, parol berish' }).click();
      const card = scope.locator('.card--ok[data-temp-for]');
      await card.waitFor();
      return { login: await card.locator('[data-temp=login]').innerText(), password: await card.locator('[data-temp=password]').innerText() };
    }
    const createNode = async (name, fill) => {
      await page.locator('#node-name').fill(name);
      if (fill) await fill();
      await page.locator('#node-create').click();
      await page.locator('#node-title').filter({ hasText: name }).waitFor();
    };
    const staffRow = post => page.locator(`#staff-table tr[data-post=${post}]`);

    console.log('1. Administrator: kirish, tuzilma, rahbar va kadrlar xizmati');
    await login(ADMIN.login, ADMIN.password);   // ikkinchi omil talab qilinmaydi (buyurtmachi qarori, 30.11.2026)
    await workplace('Platforma administratori');
    await shot('01-login');
    ok('administrator login va parol bilan kirdi — kodlar soʻralmaydi');

    await page.locator('#admin-home').waitFor();                       // administrator bosh sahifasidan boshlaydi: qadamlar va vazifalar
    await page.locator('#home-steps [data-done=no]').first().waitFor();          // boʻsh platforma: qilinishi kerak qadamlar koʻrinadi
    await nav('Viloyat, tuman va muassasalar');
    await page.getByText('Tuzilma hali yaratilmagan').waitFor();
    await shot('02-tree-empty');
    await onePrimary();
    await createNode('Namuna viloyati');
    await page.locator('#add-child').click();
    await createNode('Namuna tumani');
    ok('viloyat → tuman yaratildi');

    await nav('Rahbarlar va kadrlar xizmati');
    const temps = {};
    for (const [kind, label, name, ident] of [['head', "Boʻlim boshligʻi", 'Ismoilov Rustam', '30101900000001'], ['hr', 'Kadrlar xizmati mutaxassisi', 'Qodirova Malika', '40101900000002']]) {
      await page.locator('.seg label').filter({ hasText: label }).click();
      await page.locator('#full-name').fill(name);
      await page.locator('#ident').fill(ident);
      await onePrimary();
      await page.locator('#primary').click();
      const card = page.locator(`[data-official="${name}"]`);
      await card.waitFor();
      temps[kind] = await issueTemp(card);
      assert(temps[kind].login && temps[kind].password.length >= 10, `${kind}: login va vaqtinchalik parol koʻrsatildi`);
    }
    await shot('03-officials');
    ok(`rahbar (${temps.head.login}) va kadrlar xizmati (${temps.hr.login}) tayinlandi, vaqtinchalik parollar berildi`);
    await logout();
    noErrors();

    console.log('2. Rahbar: parolni almashtiradi, 2-tur poliklinika va shtat');
    await login(temps.head.login, temps.head.password);
    await changePassword(NEW_PASSWORD);
    await workplace('Boʻlim boshligʻi');
    await page.locator('#node-title').filter({ hasText: 'Namuna tumani' }).waitFor();
    await page.locator('#add-child').click();
    await createNode('1-son oilaviy poliklinika', async () => {
      await page.locator('#node-type').selectOption({ label: '2-tur oilaviy poliklinika' });
      await page.locator('#node-pop').fill('24000');
    });
    await staffRow('family_doctor').waitFor();
    await shot('04-staff-proposal');
    assert((await text('#teams')).trim() === '8', 'brigadalar: 24 000 / 3 000 = 8');
    assert((await staffRow('family_doctor').locator('td').nth(2).innerText()).trim() === '8', 'oilaviy shifokor: meʼyor boʻyicha 8');
    assert((await staffRow('family_doctor').locator('td').nth(1).innerText()).replace(/\s/g, ' ').includes('3 000 kishiga 1'), 'meʼyor matni qoidadan tuzilgan');
    await onePrimary();
    assert((await text('#primary')).includes('taklifni qoʻllash'), 'asosiy tugma — taklifni qoʻllash');
    await page.locator('#primary').click();
    await staffRow('family_doctor').getByText('8 boʻsh').waitFor();
    await shot('05-staff-applied');
    assert((await text('#staff-version')).includes('1-versiya'), 'shtatning 1-versiyasi saqlandi');
    assert(await staffRow('family_doctor').locator('input').inputValue() === '8', 'tasdiqlangan stavkalar: 8');
    ok('2-tur oilaviy poliklinika (24 000 kishi) yaratildi, taklif qilingan shtat qoʻllandi');
    await logout();
    noErrors();

    console.log('3. Kadrlar xizmati: xodim kartasi va nomzod taklifi');
    await login(temps.hr.login, temps.hr.password);
    await changePassword(NEW_PASSWORD);
    await workplace('Kadrlar xizmati');
    await page.locator('#persons-table').getByText('Qodirova Malika').waitFor();
    await page.locator('#person-name').fill('Aliyev Bobur');
    await page.locator('#person-ident').fill('30505800000003');
    await page.locator('#person-specialty').fill('Oilaviy shifokor');

    // Sessiya ish paytida tugaydi: kirish oynasi ochiladi, tugallanmagan kiritish yoʻqolmaydi.
    const cookies = await context.cookies();
    await context.clearCookies();
    allow401 = true;
    await page.locator('#person-search').fill('Ali');
    await page.getByText('Sessiya tugadi').waitFor();
    await shot('06-expired');
    await page.locator('#login').fill(temps.hr.login);
    await page.locator('#password').fill(NEW_PASSWORD);
    await onePrimary();
    await page.locator('#auth-primary').click();
    await page.locator('#person-name').waitFor({ state: 'visible' });
    allow401 = false;
    assert(cookies.some(c => c.name === 'sid' && c.httpOnly), 'sessiya cookie — HttpOnly');
    assert(await page.locator('#person-name').inputValue() === 'Aliyev Bobur', 'sessiya tugagach kiritilgan narsa saqlangan');
    await page.locator('#person-search').fill('');
    ok('sessiya uzilganda kirish oynasi ochildi, qayta kirgach kiritilgan maʼlumot joyida');

    await onePrimary();
    await page.locator('#primary').click();
    await page.locator('#persons-table').getByText('Aliyev Bobur').waitFor();
    await nav('Boʻsh stavkalar va arizalar');
    await page.locator('#vacancies-table tr[data-post=family_doctor]').getByRole('button', { name: 'Nomzod taklif qilish' }).click();
    await page.locator('#vac-search').fill('Aliyev');
    await page.locator('.seg label').filter({ hasText: 'Aliyev Bobur' }).click();
    await shot('07-propose');
    await onePrimary();
    await page.locator('#primary').click();
    await page.locator('[data-request="Aliyev Bobur"]').getByText('Rahbar tasdigʻini kutmoqda').waitFor();
    await page.locator('#vacancies-table tr[data-post=family_doctor]').getByText('1 nomzod').waitFor();
    await shot('08-vacancies');
    // 2-bosqich uchun: registratura va hamshira ham shu zanjir bilan (karta → taklif → tasdiq).
    const STAFF = [['reg', 'Tosheva Nodira', '40505800000011', 'registry_nurse'], ['nurse', 'Sodiqova Nargiza', '40505800000012', 'practice_nurse']];
    for (const [, name, ident, post] of STAFF) {
      await nav('Xodimlar');
      await page.locator('#person-name').fill(name);
      await page.locator('#person-ident').fill(ident);
      await page.locator('#primary').click();
      await page.locator('#persons-table').getByText(name).waitFor();
      await nav('Boʻsh stavkalar va arizalar');
      await page.locator(`#vacancies-table tr[data-post=${post}]`).getByRole('button', { name: 'Nomzod taklif qilish' }).click();
      await page.locator('#vac-search').fill(name.split(' ')[0]);
      await page.locator('.seg label').filter({ hasText: name }).click();
      await page.locator('#primary').click();
      await page.locator(`[data-request="${name}"]`).getByText('Rahbar tasdigʻini kutmoqda').waitFor();
    }
    ok('xodim kartalari yaratildi; shifokor, registratura va hamshira lavozimlariga taklif qilindi');
    await logout();
    noErrors();

    console.log('4. Rahbar: tayinlashni tasdiqlaydi, vaqtinchalik parol beradi');
    await login(temps.head.login, NEW_PASSWORD);
    await workplace('Boʻlim boshligʻi');
    await nav('Tayinlashlar');
    await page.locator('[data-request="Aliyev Bobur"]').waitFor();
    await shot('09-appointments');
    await onePrimary();
    assert((await text('#primary')).trim() === 'Tayinlashni tasdiqlash', 'asosiy tugma amalni aytadi');
    await page.locator('[data-request="Aliyev Bobur"]').getByRole('button', { name: 'Tayinlashni tasdiqlash' }).click();
    const approved = page.locator('[data-approved="Aliyev Bobur"]');
    await approved.waitFor();
    const doctor = await issueTemp(approved);
    await shot('10-approved');
    const staff = {};
    for (const [key, name] of STAFF) {
      await page.locator(`[data-request="${name}"]`).getByRole('button', { name: 'Tayinlashni tasdiqlash' }).click();
      const done = page.locator(`[data-approved="${name}"]`);
      await done.waitFor();
      staff[key] = await issueTemp(done);
    }
    await page.getByText('Koʻrib chiqiladigan ariza yoʻq').waitFor();
    await nav('Viloyat, tuman va muassasalar');
    await page.locator('.tree').getByRole('button', { name: '1-son oilaviy poliklinika' }).click();
    await staffRow('family_doctor').getByText('1 band').waitFor();
    await staffRow('family_doctor').getByText('7 boʻsh').waitFor();
    ok(`tayinlash tasdiqlandi, hisob yozuvi yoqildi (${doctor.login}), stavka band`);
    await logout();
    noErrors();

    console.log('5. Shifokor: birinchi kirish va ish joyi');
    await login(doctor.login, doctor.password);
    await changePassword(NEW_PASSWORD);
    await workplace('Oilaviy shifokor');
    const links = await page.locator('.side__nav a').allInnerTexts();
    assert(links[0]?.trim() === 'Qabul', `birinchi boʻlim — «Qabul», topildi: ${links.join(', ')}`);
    await page.locator('.page h1').filter({ hasText: 'Navbat' }).waitFor();
    await page.getByText('Navbat boʻsh').waitFor();
    await page.locator('.side__nav').getByRole('link', { name: 'Hisobotlar', exact: true }).click();
    await page.getByText('Bu boʻlim keyingi bosqichda ishga tushadi').waitFor();
    await shot('11-doctor');
    assert(await page.locator('#user-name').innerText() === 'Aliyev Bobur', 'foydalanuvchi nomi koʻrinadi');
    ok('shifokor parolni almashtirdi va «Oilaviy shifokor» ish joyiga, «Qabul» boʻlimiga (navbat) tushdi');
    await logout();
    noErrors();

    console.log('6. Administrator: qayta kirish, jurnal va tavsiflar');
    await login(ADMIN.login, ADMIN.password);
    await workplace('Platforma administratori');
    await nav('Kim nima qildi (jurnal)');
    await page.locator('#audit-type').fill('staff.assignment');
    await page.locator('#audit-table').getByText('staff.assignment.approved').first().waitFor();
    await shot('12-audit');
    await page.locator('#audit-table').getByText('org.node.created').first().waitFor({ state: 'detached' });   // jurnal tur boshlanishi boʻyicha filtrlanadi
    await nav('Konstruktor: sahifalar va savolnomalar');
    await page.locator('#cn-tabs [data-group=more]').click();
    await page.locator('#cn-sub [data-tab=tech]').click();
    await page.locator('#descriptions-table').getByRole('button', { name: 'wp.family_doctor' }).click();
    await page.locator('#description-content').getByText('"visit"').first().waitFor();
    await shot('13-descriptions');
    ok('ikkinchi omil kodi bilan kirish, jurnal filtri va tavsif tarkibi ishlaydi');

    console.log('7. Administrator: shtat meʼyorlari — shifoxona toʻplami, sinov hisobi, nashr va qaytarish');
    await nav('Shtat meʼyorlari');
    const liveVersion = Number(await page.locator('#norms-history li[data-version]').first().getAttribute('data-version'));
    await page.locator('[data-set=hospital]').filter({ hasText: 'meʼyor kiritilmagan' }).click();
    await page.getByText('Markaziy shifoxona — meʼyor kiritilmagan').waitFor();
    assert(await page.locator('#draft-line').count() === 0, 'oʻzgarishsiz qoralama yoʻq');
    assert((await page.locator('#primary').getAttribute('aria-disabled')) === 'true', 'oʻzgarishsiz nashr tugmasi faol emas');
    await page.locator('#set-rounding').selectOption('hospital');
    await page.locator('#set-add').click();
    const addPost = async (code, uz, type, fill) => {
      await page.locator('#post-add').click();
      await page.locator('#post-code').fill(code);
      await page.locator('#post-title-uz').fill(uz);
      await page.locator('#post-title-ru').fill(uz);
      await page.locator('#rule-type').selectOption(type);
      await fill();
    };
    await addPost('chief', 'Bosh shifokor', 'per_institution', async () => { await page.locator('#rule-n').fill('1'); });
    await addPost('surgeon', 'Jarroh', 'per_beds', async () => {
      // Majburiy parametr hali yoʻq: server xatosi shu qator yonida koʻrinadi, nashr tugmasi sababini aytadi.
      await page.locator('#rule-profile').fill('surgery');
      await page.locator('#rule-per').fill('20');
    });
    await page.locator('#norms-table tr[data-post=surgeon]').getByText('20 oʻringa 1').waitFor();
    // Majburiy parametrsiz qator: server xatosi shu qator yonida, nashr tugmasi sababini aytadi; qatorni olib tashlash qaytariladi.
    await addPost('extra', 'Qoʻshimcha', 'per_population', async () => {});
    await page.locator('#norms-table [data-norm-error]').getByText('Texnik tafsilot:').waitFor();
    await page.locator('.btn-why').filter({ hasText: 'xato tuzatilmagan' }).waitFor();
    await page.locator('#norms-table tr[data-post=extra]').getByRole('button', { name: 'Olib tashlash' }).click();
    await page.locator('.toast').filter({ hasText: 'Qoʻshimcha olib tashlandi' }).getByRole('button', { name: 'Bekor qilish' }).click();
    await page.locator('#norms-table tr[data-post=extra]').waitFor();
    await page.locator('#norms-table tr[data-post=extra]').getByRole('button', { name: 'Olib tashlash' }).click();
    await page.locator('#norms-table tr[data-post=extra]').waitFor({ state: 'detached' });
    await page.locator('#draft-line').getByText('Qoralama: 2 ta oʻzgarish').waitFor();
    await page.locator('#norms-changes').getByText('Markaziy shifoxona: Jarroh').waitFor();
    await page.locator('#sample-beds-surgery').fill('45');
    await page.locator('#preview tr[data-post=surgeon] mark').filter({ hasText: '2,25' }).waitFor();
    assert((await page.locator('#preview tr[data-post=chief] td').nth(2).innerText()).trim() === '1', 'sinov hisobi: bosh shifokor — 1');
    await shot('14-norms-draft');
    // Qoralama brauzerda yashaydi: sahifa yangilansa ham joyida, serverda esa hali eski versiya.
    await page.reload();
    await page.locator('#draft-line').getByText('Qoralama: 2 ta oʻzgarish').waitFor();
    await page.locator('[data-set=hospital]').click();
    await page.locator('#norms-table tr[data-post=surgeon]').waitFor();
    await page.locator('.btn-why').filter({ hasText: 'asos yozilmagan' }).waitFor();
    await page.locator('#norms-basis').fill('SSV 186-son buyrugʻi, 2-ilova (sinov)');
    await page.locator('#primary').filter({ hasText: `${liveVersion + 1}-versiyani nashr qilish` }).and(page.locator(':not([aria-disabled])')).waitFor();
    await onePrimary();
    await page.locator('#primary').click();
    await page.locator('#norms-published').filter({ hasText: `${liveVersion + 1}-versiya nashr qilindi` }).waitFor();
    await page.locator(`#norms-history li[data-version="${liveVersion + 1}"]`).getByText('Amalda').waitFor();
    assert(await page.locator('#draft-line').count() === 0, 'nashrdan keyin qoralama yoʻq');
    await page.locator('[data-set=hospital]').filter({ hasText: '2 ta lavozim' }).waitFor();
    await shot('15-norms-published');
    const old = page.locator(`#norms-history li[data-version="${liveVersion}"]`);
    await old.getByRole('button', { name: 'Shu versiyaga qaytarish' }).click();
    assert((await page.locator('#rollback-yes').getAttribute('aria-disabled')) === 'true', 'sababsiz qaytarish tugmasi faol emas');
    await page.locator('#rollback-reason').fill('Sinov: kiritish xatosi');
    await page.locator('#rollback-yes').click();
    await page.locator(`#norms-history li[data-version="${liveVersion + 2}"]`).getByText('Amalda').waitFor();
    await page.locator(`#norms-history li[data-version="${liveVersion + 2}"]`).getByText(`${liveVersion}-versiyaga qaytarilgan`).waitFor();
    await page.locator('[data-set=hospital]').filter({ hasText: 'meʼyor kiritilmagan' }).waitFor();
    await shot('16-norms-rollback');
    ok(`shifoxona meʼyorlari kiritildi (sinov hisobi 2,25), ${liveVersion + 1}-versiya nashr qilindi, keyin ${liveVersion}-versiyaga qaytarildi`);
    await logout();
    noErrors();

    /* ───────── 2-bosqich: registratura → hamshira → shifokor → imzo; haqiqiy tavsiflarda ───────── */
    const PATIENT = 'Karimova Dilnoza';
    const openStep = () => page.locator('#steps .step[data-state=open]:visible');
    page.on('console', m => { if (/farq qildi/.test(m.text())) console.log('  KONSOL:', m.text()); });
    const mismatches = async () => Number(await page.locator('[data-visit-card]:visible').getAttribute('data-run-mismatch'));
    /** Ochiq qadamdagi toʻldirilmagan majburiy maydonlar: tanlovda birinchi variant (meʼyor), son, sana yoki matn. */
    async function answerMissing(scope) {
      for (let guard = 0; guard < 120; guard++) {
        const m = scope.locator('[data-missing]').first();
        if (!(await m.count())) return;
        const field = await m.getAttribute('data-field');
        const option = m.locator('.seg label').first();
        if (await option.count()) await option.click();
        else {
          const input = m.locator('input').first();
          await input.fill((await input.getAttribute('type')) === 'date' ? '2026-11-01' : (await input.getAttribute('inputmode')) === 'decimal' ? '5' : 'Sinov matni');
        }
        await scope.locator(`[data-field="${field}"]:not([data-missing])`).first().waitFor();
      }
      throw new Error('majburiy maydonlar tugamadi');
    }
    /** Kartani qadam-baqadam oʻtadi; special[qadam] berilsa — oʻsha qadam maxsus toʻldiriladi (true qaytarsa — toʻxtaydi). */
    async function passSteps(special = {}) {
      for (let guard = 0; guard < 30; guard++) {
        const step = openStep();
        if (!(await step.count())) return;
        const key = await step.getAttribute('data-key');
        const block = await step.getAttribute('data-step-block');
        const mine = page.locator(`#steps .step[data-key="${key}"]:visible`);
        if (special[key] && (await special[key](mine)) === true) return;
        if (!block) {
          // Shakl qadami: (maxsus toʻldirishdan keyin) qolgan majburiy maydonlar va asosiy tugma.
          await answerMissing(mine);
          await onePrimary();
          await mine.locator('#primary').click();
        } else if (!special[key]) {
          // Blok qadami (prognoz, oʻqitish): maxsus ssenariy boʻlmasa — asosiy tugma bilan yopiladi.
          await mine.locator('[data-block] #primary').click();
        }
        await page.locator(`#steps .step[data-key="${key}"][data-state=done]:visible`).waitFor();
        // Keyingi ochilgan qadam — boshidan koʻrinadi: sarlavhasi ekran tepasida (yoki qadam butunlay ekranda — sahifa oxiri)
        await page.waitForFunction(() => {
          const e = [...document.querySelectorAll('#steps .step[data-state=open]')].find(x => x.offsetParent);
          if (!e) return true;
          const r = e.getBoundingClientRect();
          return (r.top >= -2 && r.top < 160) || (r.top >= 0 && r.bottom <= window.innerHeight);
        }, null, { timeout: 3000 }).catch(async () => {
          const d = await page.evaluate(() => { const e = [...document.querySelectorAll('#steps .step[data-state=open]')].find(x => x.offsetParent); const r = e?.getBoundingClientRect();
            return { key: e?.dataset.key, top: r?.top, bottom: r?.bottom, h: window.innerHeight, sy: window.scrollY, sh: document.documentElement.scrollHeight, active: document.activeElement?.outerHTML.slice(0, 120) }; });
          throw new Error('ochilgan qadam ekran tepasida emas: ' + JSON.stringify(d));
        });
      }
      throw new Error('qadamlar tugamadi');
    }
    async function firstLogin(acc, title) { await login(acc.login, acc.password); await changePassword(NEW_PASSWORD); await workplace(title); }
    async function book(purpose) {
      await page.locator('#patient-search').fill('Karimova');
      await page.locator(`#patients [data-patient="${PATIENT}"]`).getByRole('button', { name: 'Qabulga yozish' }).click();
      await page.locator('#book-purpose').fill(purpose);
      await onePrimary();
      await page.locator('#primary').click();
      await page.locator('.toast').filter({ hasText: 'qabulga yozildi' }).waitFor();
    }
    async function nurseVisit(first) {
      await page.locator(`#waiting [data-patient="${PATIENT}"]`).waitFor();
      assert((await text('#c-wait')).trim() === '1', 'navbat hisoblagichi: 1 bemor kutmoqda');
      await onePrimary();
      assert((await text('#primary')).includes('Karimova Dilnoza'), 'navbatdagi asosiy tugma bemorni ataydi');
      await page.locator('#primary').click();
      await page.locator('[data-visit-card="card.nurse"]').waitFor();
      assert((await text('.phead')).includes('58 yosh') && (await text('.phead')).includes('Ayol'), 'bemor sarlavhasi: yosh va jins');
      const keys = await page.locator('#steps .step').evaluateAll(els => els.map(e => e.dataset.key));
      assert(keys.join() === 'purpose,vitals,anthropometry,triage,glucose,risk,screening,advice,education,route', `hamshira kartasi qadamlari: ${keys.join()}`);
      await passSteps({
        purpose: async step => {
          if (!first) return;
          // Murojaat turi: hamshira maqsad va shikoyatni belgilaydi — tizim turini taklif qiladi (qadam yopilgach).
          await step.locator('[data-field=purpose] label').filter({ hasText: 'Oʻtkir kasallik' }).click();
          await step.locator('[data-field=complaints] label').filter({ hasText: 'Harorat' }).click();
        },
        vitals: async step => {
          if (first) {
            await page.locator('[data-track-choice]').getByText('Taklif: Oʻtkir — tashrif maqsadi boʻyicha').waitFor();
            await page.locator('[data-track-choice] label').filter({ hasText: 'Oʻtkir' }).click();
            await page.locator('[data-track-choice][data-track=acute] input:checked').waitFor({ state: 'attached' });
            assert((await text('[data-track-choice]')).includes('hayot anamnezi soʻralmaydi'), 'tur nimani qisqartirishini aytadi');
            await shot('17a-nurse-track');
          }
          for (const [code, v] of [['sys', '162'], ['dia', '98'], ['hr', '80']]) await step.locator(`[data-field=${code}] input`).fill(v);
          assert(await step.locator('[data-field=sys] input').inputValue() === '162', 'son maydoni qiymatni qabul qildi');
          await step.locator('[data-field=sys] input').fill('999');     // eng katta qiymatdan ortigʻi kiritilmaydi
          assert(await step.locator('[data-field=sys] input').inputValue() !== '999', 'oraliqdan tashqari son kiritilmaydi');
          await step.locator('[data-field=sys] input').fill('162');
          if (first) {
            // Imkonsiz: yuqori bosim pastkisidan kichik — xato tushuntiriladi, saqlanmaydi; tuzatilgach yoʻqoladi.
            await step.locator('[data-field=dia] input').fill('180');
            await step.locator('[data-input-check=bp_order][data-check-level=block]').waitFor();
            await step.locator('[data-field=dia] input').fill('98');
            await step.locator('[data-input-check=bp_order]').waitFor({ state: 'detached' });
            // Gʻayrioddiy: t 34,2 °C — «Qayta oʻlchandi, toʻgʻri» bosilmaguncha qadam yopilmaydi; qiymat oʻzgarsa — yana soʻraladi.
            await step.locator('[data-field=temp] input').fill('34,2');
            await step.locator('[data-check-ok=temp_odd]').waitFor();
            if (process.env.E2E_SHOTS) await step.screenshot({ path: join(process.env.E2E_SHOTS, '17b-input-check.png') });
            await step.locator('[data-check-ok=temp_odd]').click();
            await step.locator('[data-input-check=temp_odd][data-check-level=confirmed]').waitFor();
            await step.locator('[data-field=temp] input').fill('34,1');
            await step.locator('[data-check-ok=temp_odd]').waitFor();
            await step.locator('[data-field=temp] input').fill('36,6');
            await step.locator('[data-input-check=temp_odd]').waitFor({ state: 'detached' });
          }
          // Qoralama oʻzi saqlanadi; server oʻlchovni yosh boʻyicha meʼyor bilan baholaydi — belgi maydon yonida.
          await page.locator('#autosave').getByText('Qoralama saqlandi').waitFor();
          await step.locator('[data-field=sys] [data-flag-level]').waitFor();
          if (first) await shot('17-nurse-vitals');
        },
        anthropometry: async step => {
          if (!first) return;
          // Boʻy metrda: bir bosishda santimetrga tuzatiladi.
          await step.locator('[data-field=height] input').fill('1,65');
          await step.locator('[data-check-fix=height_m]').getByText('165 cm deb tuzatish').click();
          assert(await step.locator('[data-field=height] input').inputValue() === '165', 'boʻy 165 sm ga tuzatildi');
          await step.locator('[data-field=height] input').fill('165');
          await step.locator('[data-field=weight] input').fill('92');
          assert(await step.locator('[data-field=bmi] input').inputValue() === '33,8', 'TVI darhol hisoblanadi: 92 / 1,65² = 33,8');
          await step.locator('[data-field=waist] input').fill('96');      // FINDRISC: ayolda bel > 88 sm — 4 ball
        },
        risk: async step => {
          if (!first) return;
          await step.locator('[data-field=smoke] .seg label').filter({ hasText: 'Hozir chekadi' }).click();
          await step.locator('[data-field=cpd] input').fill('20');
          await step.locator('[data-field=yrs] input').fill('12');
          // Pachka-yil: server hisoblagan qiymat (run.calc) saqlashdan keyin koʻrsatiladi; mijoz hisobi bilan bir xil.
          const saved = page.waitForResponse(r => r.url().includes('/forms/form.nurse.risk') && r.request().method() === 'PUT' && (r.request().postDataJSON()?.answers?.fdm === 'yes'));
          await step.locator('[data-field=fdm] .seg label').filter({ hasText: 'Ha' }).click();
          const body = await (await saved).json();
          assert(body.run.calc.pack_years === 12, `server pachka-yilni hisobladi: ${JSON.stringify(body.run.calc)}`);
          assert(await step.locator('[data-field=pack_years] input').inputValue() === '12', 'pachka-yil ekranda: 12');
          await shot('17b-nurse-risk');
        },
        advice: async step => {
          await step.locator('[data-advice]').first().waitFor();
          if (first) {
            await step.locator('[data-advice]').getByText('2-tur qandli diabet xavfi oshgan').waitFor();
            await step.locator('[data-advice]').getByText('Asos: FINDRISC').first().waitFor();
            // Validatsiyalangan shkalalar: FINDRISC — oraliq (baʼzi javoblar yoʻq), SCORE2 — lipid spektrisiz hisoblanmaydi va nima yetishmasligini aytadi.
            const fr = await text('[data-score=findrisc] [data-score-value]');
            assert(/^1[3-9]–\d+ ball$/.test(fr.trim()), `FINDRISC oraliq bilan: ${fr}`);
            await step.locator('[data-score=score2]').getByText('Hisoblanmadi').waitFor();
            await step.locator('[data-score=score2] [data-score-missing]').getByText('LPYuZ').waitFor();
            await step.locator('#risk-preview').getByText('Dastlabki xavf guruhi: 2-guruh — Past xavf guruhi').waitFor();
            await step.locator('#risk-preview').getByText('Ortiqcha vazn (TVI ≥ 25)').waitFor();
            await onePrimary();
            assert((await text('#primary')).trim() === 'Tanishdim', 'prognoz qadami: asosiy tugma «Tanishdim»');
            await shot('18b-nurse-advice');
          }
          await step.locator('#primary').click();
        },
        education: async step => {
          if (!first) { await step.locator('[data-block=education] #primary').click(); return; }
          const topics = step.locator('.suggest');
          await topics.first().waitFor();
          const n = await topics.count();
          assert(n >= 4 && await step.locator('.suggest [data-reason=rule]').count() >= n, `oʻqitish mavzulari sababi bilan taklif qilindi: ${n}`);
          assert(await step.locator('.suggest input:checked').count() === 0, 'mavzular oʻzi belgilanmaydi');
          await step.locator('#edu-all').click();
          assert(await step.locator('.suggest input:checked').count() === n, '«Hammasini belgilash» ishladi');
          await step.locator('#edu-more').click();     // taklif qilinmagan mavzu — «yana» ostida
          assert(await step.locator('.suggest').count() > n, 'katalogdagi qolgan mavzular «yana» ostida');
          await shot('18c-nurse-education');
          await step.locator('#primary').click();
          await page.locator('#steps .step[data-key=education][data-state=done]').getByText('Ovqatlanish').waitFor();
        },
        screening: async step => {
          const forms = await step.locator('[data-form-box]').evaluateAll(els => els.map(e => e.dataset.formBox));
          assert(forms.join() === 'scr.angina,scr.breast,scr.cvd,scr.findrisc,scr.gyn', `58 yoshli ayol uchun soʻrovnomalar: ${forms.join()}`);
          // FINDRISC: boʻy, vazn, bel aylanasi antropometriyadan olinadi — ikkinchi marta soʻralmaydi.
          const fr = step.locator('[data-form-box="scr.findrisc"]');
          if (first) for (const [code, v] of [['height', '165'], ['weight', '92'], ['waist_f', '96']])
            assert(await fr.locator(`[data-field=${code}] input`).inputValue() === v, `FINDRISC ${code} antropometriyadan: ${v}`);
          // Bogʻliq savol: «Ha» — aniqlashtiruvchi savollar darhol paydo boʻladi (mijozdagi ijrochi); «Yoʻq» — yoʻqoladi.
          const angina = step.locator('[data-form-box="scr.angina"]');
          await angina.locator('[data-field=a1] .seg label').filter({ hasText: 'Ha' }).click();
          await angina.locator('[data-field=a2]').waitFor();
          await angina.locator('[data-field=a1] .seg label').filter({ hasText: 'Yoʻq' }).click();
          await angina.locator('[data-field=a2]').waitFor({ state: 'detached' });
          await angina.locator('[data-field=a4] .seg label').filter({ hasText: 'Yoʻq' }).click();
          if (first) await shot('18-nurse-screening');
        },
      });
      assert(await mismatches() === 0, 'mijoz va server shakl hisobi bir xil (hamshira kartasi)');
      await onePrimary();
      assert((await text('#primary')).trim() === 'Shifokorga yuborish', 'hamma qadam tayyor — asosiy tugma «Shifokorga yuborish»');
      await page.locator('#primary').click();
      await page.locator('.toast').filter({ hasText: 'shifokorga yuborildi' }).waitFor();
      await page.getByText('Navbat boʻsh').waitFor();
    }

    console.log('8. Registratura: bemorni roʻyxatga olish va qabulga yozish');
    await firstLogin(staff.reg, 'Ish joyi');
    await page.locator('.page h1').filter({ hasText: 'Registratura' }).waitFor();
    await page.locator('#patient-name').fill(PATIENT);
    await page.locator('.seg label').filter({ hasText: 'Ayol' }).click();
    await page.locator('#patient-birth').fill('1968-05-10');
    await onePrimary();
    await page.locator('#primary').click();
    await page.locator('#book-purpose').fill('Profilaktik koʻrik');
    await onePrimary();
    await shot('16-registry');
    await page.locator('#primary').click();
    await page.locator('.toast').filter({ hasText: 'qabulga yozildi' }).waitFor();
    ok('bemor (ayol, 10.05.1968) roʻyxatga olindi va qabulga yozildi');
    await logout();
    noErrors();
    console.log('9. Hamshira: navbat, karta haqiqiy tavsiflarda, shifokorga yuborish');
    await firstLogin(staff.nurse, 'Shifokorgacha koʻrik');
    await nurseVisit(true);
    ok('hamshira kartani toʻldirdi (QB 162/98 — belgi maydon yonida), bemor shifokorga yuborildi');
    await logout();
    noErrors();

    console.log('10. Shifokor: tarixsiz bemor — karta darhol; shikoyatlar shakli, tashxis, reja, imzo');
    await login(doctor.login, NEW_PASSWORD);
    await workplace('Oilaviy shifokor');
    await page.locator(`#waiting [data-patient="${PATIENT}"]`).waitFor();
    assert((await text(`#waiting [data-patient="${PATIENT}"] [data-q-track=acute]`)).trim() === 'Oʻtkir', 'navbatda murojaat turi: hamshira tanlagan «Oʻtkir»');
    const t0 = Date.now();
    await page.locator('#primary').click();
    await page.locator('#win [data-visit-card="card.doctor"]').waitFor();
    await page.locator('#win [data-form="form.doctor.complaints"]').waitFor();
    await page.locator('[data-basis-info="form.doctor.complaints"] button').hover();
    await page.locator('[data-basis-info="form.doctor.complaints"] [role=tooltip]').waitFor();
    await page.mouse.move(0, 0);
    const openMs = Date.now() - t0;
    assert((await text('#attention')).replace(/\s+/g, ' ').includes('162'), 'eʼtibor bering: hamshira oʻlchovi (QB 162) roʻyxat boshida');
    await page.locator('#prognosis').getByText('2-tur qandli diabet xavfi oshgan').waitFor();     // prognoz — «Eʼtibor bering» ostida
    const dkeys = await page.locator('#steps .step').evaluateAll(els => els.map(e => e.dataset.key));
    // Oʻtkir murojaat — qisqa yoʻl: hayot anamnezi yoʻq; xavfli belgilar, skrining, koʻrik, tashxis, retsept — joyida.
    assert(dkeys.join() === 'triage,complaints,morbi,epid,measure,screening,objective,physical,dx,plan,rx,outcome,sign', `shifokor kartasi qadamlari: ${dkeys.join()}`);
    assert(await page.locator('[data-track-choice][data-track=acute] input:checked').count() === 1, 'shifokor hamshira tanlagan turni koʻradi');
    assert((await openStep().getAttribute('data-key')) === 'complaints', 'hamshira qadamlari tayyor holda keladi; birinchi ochiq qadam — shikoyatlar');
    assert((await text('[data-kind-choice]')).includes('Taklif: Birlamchi'), 'tizim faqat taklif qiladi: birinchi qabul — «Birlamchi»');
    await page.locator('[data-kind-choice] label', { hasText: 'Birlamchi' }).click();
    await page.locator('[data-kind-choice] input:checked').waitFor({ state: 'attached' });
    // «Eʼtibor bering» qatori hamshira qadamiga olib boradi; u yerda qiymatlar maydonsiz koʻrsatiladi.
    await page.locator('#attention a.list-row').first().click();
    await page.locator('#steps .step[data-key=measure][data-state=open] [data-form-read="form.nurse.vitals"]').waitFor();
    assert(await page.locator('#steps .step[data-key=measure] input').count() === 0, 'hamshira maʼlumoti shifokorda faqat koʻrish uchun');
    // Tezlik: 384 maydonli shakl. Qadamni qayta ochish, boʻlimni ochish va javobni bosish — brauzer ichida oʻlchanadi.
    const perf = await page.evaluate(async () => {
      const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      const q = sel => document.querySelector(sel);
      const out = {};
      let t = performance.now();
      [...document.querySelectorAll('#steps .step[data-key=measure] .step__body button')].find(b => b.textContent.includes('Qadamni yopish')).click();
      await frame();
      out.render = performance.now() - t;
      if (!q('#win [data-form="form.doctor.complaints"]')) throw new Error('shikoyatlar shakli chizilmadi');
      // Oʻtkir: hamshira belgilagan «Harorat» tizimlari ochiq va birinchi; qolganlari bitta yopiq qatorda.
      out.focus = [...document.querySelectorAll('#win [data-section]')].map(e => e.dataset.section + (e.querySelector('[aria-expanded=true]') ? '+' : '')).join();
      out.others = !!q('#win [data-form="form.doctor.complaints"] [data-others]');
      for (const c of ['sec_gen', 'sec_resp']) q(`#win [data-section=${c}] button.list-row`).click();
      await frame();
      out.fieldsCollapsed = document.querySelectorAll('#win [data-form="form.doctor.complaints"] [data-field]').length;
      t = performance.now();
      q('#win [data-section=sec_gen] button.list-row').click();
      await frame();
      out.section = performance.now() - t;
      const yes = [...document.querySelectorAll('#win [data-section=sec_gen] [data-field=weak] label')].find(l => l.textContent.includes('Ha'));
      t = performance.now();
      yes.click();
      await frame();
      out.click = performance.now() - t;
      if (!q('#win [data-field=weak_onset]')) throw new Error('aniqlashtiruvchi savollar paydo boʻlmadi');
      out.fieldsOpen = document.querySelectorAll('#win [data-form="form.doctor.complaints"] [data-field]').length;
      return out;
    });
    const ms = x => Math.round(x);
    console.log(`     shikoyatlar shakli (384 maydon): karta ochilishi (soʻrov bilan) ${openMs} ms; qadamni qayta chizish ${ms(perf.render)} ms; boʻlimni ochish ${ms(perf.section)} ms; javobni bosish ${ms(perf.click)} ms; chizilgan maydonlar: yopiq holda ${perf.fieldsCollapsed}, bitta boʻlim ochiq — ${perf.fieldsOpen}`);
    assert(perf.render < 300 && perf.section < 300 && perf.click < 300, `shikoyatlar shakli sekin: ${JSON.stringify(perf)}`);
    assert(perf.fieldsCollapsed < 20, 'yopiq boʻlimlarning maydonlari chizilmaydi');
    assert(perf.focus === 'sec_gen+,sec_resp+' && perf.others, `oʻtkir: faqat shikoyat tizimlari ochiq, qolganlari yigʻilgan: ${perf.focus}`);
    await page.locator('#win [data-section=sec_gen]').getByText('1 ta belgilangan').waitFor();
    const search = page.locator('#win [data-form="form.doctor.complaints"] input[type=search]');
    await search.fill('yoʻtal');
    await page.locator('#win [data-form="form.doctor.complaints"] [data-field]').first().waitFor();
    assert(await page.locator('#win [data-field=weak]').count() === 0, 'qidiruv savollarni filtrlaydi');
    await search.fill('');
    // «Qolgan N tasi — yoʻq»: shifokor faqat borini belgiladi, qolganini bir bosishda yopadi; belgilangani oʻzgarmaydi.
    const rest = page.locator('#win [data-section=sec_gen] [data-rest-normal]');
    assert(/^Qolgan \d+ tasi — yoʻq$/.test((await rest.innerText()).trim()), 'tugma nechta savol yopilishini aytadi');
    await rest.click();
    await rest.waitFor({ state: 'detached' });
    assert(await page.locator('#win [data-section=sec_gen] [data-field=weak] input:checked + label').innerText() === 'Ha', 'belgilangan javob saqlanadi');
    assert(await page.locator('#win [data-section=sec_gen] [data-field=fever] input:checked + label').innerText() === 'Yoʻq', 'qolganlari — yoʻq');
    await page.locator('#autosave').getByText('Qoralama saqlandi').waitFor();
    await shot('19-doctor-complaints');
    const others = page.locator('#win [data-form="form.doctor.complaints"] [data-others]');
    assert((await others.innerText()).includes('Boshqa tizimlar (11)'), `qolgan tizimlar soni: ${await others.innerText()}`);
    await others.click();
    await page.locator('#win [data-section=sec_cv]').waitFor();          // kerak boʻlsa — bir bosishda hammasi

    await passSteps({
      dx: async step => {
        await step.locator('#dx-search').fill('N40');
        await step.locator('#dx-found [data-dx=N40]').getByText('Faqat erkaklar uchun — bemor ayol').waitFor();
        assert(await step.locator('#dx-found [data-dx=N40] button').count() === 0, 'jinsga toʻgʻri kelmaydigan tashxisni qoʻshib boʻlmaydi');
        assert((await step.locator('#primary').getAttribute('aria-disabled')) === 'true', 'tashxissiz tasdiqlash tugmasi faol emas');
        // DMED reyestri: kod nuqtasiz, kirillcha matn; rubrika aniqlashtirilmagan — belgilanadi, roʻyxatda yoʻq kod — ogohlantirish.
        await step.locator('#dx-search').fill('j069');
        await step.locator('#dx-found [data-dx="J06.9"]').waitFor();
        await step.locator('#dx-search').fill('ўткир аппендицит');
        await step.locator('#dx-found [data-dx=K35]').getByText('Rubrika: aniqlashtirilgan kodni tanlang').waitFor();
        await step.locator('#dx-found [data-dx="K35.2"]').getByText('DMED roʻyxatida yoʻq').waitFor();
        assert(/^Oʻtkir appenditsit/.test(await step.locator('#dx-found [data-dx="K35.2"]').innerText()) === false && /K35 · Oʻtkir appenditsit/.test(await step.locator('#dx-found [data-dx="K35.2"]').innerText()), 'aniqlashtirilgan kod ostida rubrika koʻrinadi');
        if (process.env.E2E_SHOTS) await step.screenshot({ path: join(process.env.E2E_SHOTS, '23a-dx-registry.png') });
        // Yosh: perinatal kod (P) kattaga taqiqlanmaydi — sababi bilan belgilanadi (imzodan oldin soʻraladi).
        await step.locator('#dx-search').fill('P07.3');
        await step.locator('#dx-found [data-dx="P07.3"] [data-dx-age]').getByText('Perinatal davr holati (P)').waitFor();
        await step.locator('#dx-search').fill('I10');
        await step.locator('#dx-found [data-dx=I10]').getByRole('button', { name: 'Qoʻshish' }).click();
        await step.locator('#dx-chosen [data-dx=I10]').waitFor();
        // Klinik tashxis DMED reyestridan: asos → belgilar; mos kelmaydigan belgi yoʻqoladi; saqlanadigani — reyestr satri.
        const chosen = step.locator('#dx-chosen [data-dx=I10]');
        // Yoʻnaltirish maslahati: loyiha belgisi bilan; formulirovkasiz — kod boʻyicha, bir qismi «formulirovkaga bogʻliq».
        const route = chosen.locator('[data-dx-route]');
        await route.locator('summary').getByText('loyiha, SSV tasdiqlamagan').waitFor();
        assert((await route.getAttribute('data-dx-route')) === 'code', 'formulirovkasiz — kod boʻyicha maslahat');
        await route.locator('summary').click();
        await route.locator('[data-rt-maybe]').first().waitFor();
        await chosen.getByRole('button', { name: 'Klinik tashxisni aniqlashtirish' }).click();
        const cl = chosen.locator('[data-dx-clinical=I10]');
        await cl.locator('[data-cl-bases]').getByRole('button', { name: 'Gipertoniya kasalligi', exact: true }).click();
        await cl.locator('[data-cl-axis]').first().waitFor();
        const save = cl.locator('#cl-save-I10');
        for (let i = 0; i < 12 && (await save.getAttribute('aria-disabled')) === 'true'; i++) {
          await cl.locator('[data-cl-axis] button[aria-pressed=false]').first().click();
        }
        assert((await save.getAttribute('aria-disabled')) !== 'true', 'reyestrdagi formulirovkaga yetib kelindi');
        const preview = await cl.locator('[data-cl-preview] .strong').innerText();
        if (process.env.E2E_SHOTS) await cl.screenshot({ path: join(process.env.E2E_SHOTS, '23b-dx-clinical.png') });
        await save.click();
        await chosen.locator('[data-dx-clinical-text]').waitFor();
        assert((await chosen.locator('[data-dx-clinical-text]').innerText()).includes(preview), `saqlangan klinik tashxis: ${preview}`);
        await chosen.locator('[data-dx-route=formulation]').waitFor();
        await chosen.locator('[data-dx-route=formulation]').evaluate(el => { el.open = true; });
        assert(await chosen.locator('[data-dx-route] [data-rt-maybe]').count() === 0, 'formulirovka tanlangach yoʻnaltirish aniq');
        if (process.env.E2E_SHOTS) await chosen.screenshot({ path: join(process.env.E2E_SHOTS, '23c-dx-route.png') });
        // Gumon («?»): tanlangan tashxisda belgilanadi va qaytariladi.
        await step.locator('#dx-chosen [data-dx=I10]').getByText('Gumon (?)').click();
        await page.waitForResponse(r => r.url().endsWith('/dx/I10/suspected') && r.status() === 200);
        await step.locator('#dx-chosen [data-dx=I10]').getByText('Tasdiqlangan').click();
        await page.waitForResponse(r => r.url().endsWith('/dx/I10/suspected') && r.status() === 200);
        // Shifokor bemorni dispanser hisobiga oladi (AG) — imzo qadamida «Keyingi nazorat» chiqadi.
        const enrolled = await page.evaluate(async name => {
          const found = await (await fetch(`/api/patients?q=${encodeURIComponent(name)}`)).json();
          const r = await fetch(`/api/care/patient/${found.items[0].id}/dispensary`, { method: 'POST', headers: { 'content-type': 'application/json', 'x-requested-with': 'dmd' }, body: JSON.stringify({ nosology: 'fd1', basis: 'AG 2 daraja, shifokor qarori' }) });
          return r.status;
        }, PATIENT);
        assert(enrolled === 201, `dispanser hisobiga olindi: ${enrolled}`);
        await onePrimary();
        await step.locator('#primary').click();
      },
      plan: async step => {
        await step.locator('[data-reason=screening]').filter({ hasText: 'Skrining: ayol, 58 yosh' }).first().waitFor();
        await step.locator('.suggest[data-order=elec]').waitFor();     // AG: yillik majburiy tekshiruv (rule.tv.ag.workup) — tavsiyalar toʻliq kelgan
        const n = await step.locator('.suggest').count();
        assert(n > 0 && await step.locator('.suggest input:checked').count() === 0, 'tavsiyalar oʻzi belgilanmaydi — har biri alohida qabul qilinadi');
        assert(await step.locator('.suggest [data-reason]').count() >= n, 'har bir tavsiya sababi bilan');
        await step.locator('#plan-accept').click();
        // Yaqinda topshirilgan yoki allaqachon tayinlangan tahlil («fresh») hammasini belgilashga kirmaydi.
        const fresh = await step.locator('.suggest:has([data-fresh])').count();
        const checked = await step.locator('.suggest input:checked').count();
        assert(checked === n - fresh, `«Tavsiya etilganlarni belgilash» yangilarini belgiladi (jami ${n}, fresh ${fresh}, belgilangan ${checked})`);
        // Taklifda yoʻq tekshiruv — katalogdan; sababi «shifokor qarori». Oʻqitish mavzulari bu yerda taklif qilinmaydi.
        await step.locator('#plan-search').fill('Ovqatlanish');
        await step.getByText('Maʼlumotnomada bunday tekshiruv yoki mutaxassis topilmadi').waitFor();
        // Kreatinin endi AG qoidasi bilan taklif qilinadi (rule.tv.ag.workup) — taklifda yoʻq tekshiruv sifatida TTG olinadi.
        await step.locator('#plan-search').fill('TTG');
        await step.locator('#plan-found [data-order=tsh]').getByRole('button', { name: 'Qoʻshish' }).click();
        await step.locator('.suggest[data-order=tsh] [data-reason=doctor]').getByText('shifokor qarori').waitFor();
        assert(await step.locator('.suggest[data-order=tsh] input:checked').count() === 1, 'qoʻshilgan tekshiruv belgilangan');
        await shot('20-doctor-plan');
        await onePrimary();
        await step.locator('#primary').click();
      },
      rx: async step => {
        assert((await text('#primary')).trim() === 'Retseptsiz davom etish', 'retsept ixtiyoriy: dorisiz davom etish mumkin');
        // Tavsiya: AB 162/98, gipertenziya, davolash yoʻq → ikki dori bilan boshlash; sababi va protokol sahifasi bilan.
        const offer = step.locator('[data-rx-offer=enal]');
        await offer.waitFor();
        assert((await offer.locator('[data-ref=ag_pr]').getAttribute('href')).endsWith('#page=45'), 'tavsiya: protokolning 45-sahifasiga havola');
        assert((await offer.innerText()).includes('162/98'), 'tavsiya sababi bemorning qiymatlari bilan');
        assert(await step.locator('[data-rx-offer=amlo]').count() === 1, 'ikkinchi dori ham taklif qilingan');
        await step.locator('[data-rx-combo="enal+amlo"] #rx-take-all').waitFor();     // kombinatsiya — bitta tugma bilan ikkalasi
        await shot('20a-doctor-rx-offers');
        await offer.getByRole('button', { name: 'Retseptga qoʻshish' }).click();
        const drug = step.locator('section[data-rx=enal]');
        await drug.waitFor();
        assert((await drug.locator('[data-rx-why]').innerText()).includes('162/98'), 'qoʻshilgan dorida asos saqlangan');
        assert(await drug.locator('[data-rx-part=freq] input:checked + label').innerText() === '2 marta', 'katalogdagi odatiy qabul soni belgilangan');
        await drug.locator('[data-rx-part=dose] label').filter({ hasText: '10 mg' }).click();
        await drug.locator('[data-rx-part=days] label').filter({ hasText: '30 kun' }).click();
        await drug.locator('[data-rx-line] [lang=la]').filter({ hasText: 'Rp.: Tab. Enalaprili 0,01 N. 60 D.S.' }).waitFor();
        await drug.getByText('1 tabl.dan kuniga 2 marta, 30 kun').waitFor();
        await shot('20b-doctor-rx');
        // Qidiruv savdo nomi boʻyicha (reyestrda kirillda, lotincha yozilsa ham topiladi) → XPN; reyestrda bor, maʼlumotnomada yoʻq — qoʻshib boʻlmaydi.
        const search = step.locator('#rx-search');
        await search.fill('Diroton');
        await step.locator('#rx-found [data-rx=lisin] [data-rx-trade]').filter({ hasText: 'ДИРОТОН' }).waitFor();
        await search.fill('мельдон');
        const outside = step.locator('#rx-found [data-rx-unlisted=C01EB22]');
        await outside.waitFor();
        assert(await outside.getByRole('button').count() === 0, 'reyestrdagi, lekin maʼlumotnomada yoʻq dori retseptga qoʻshilmaydi');
        assert((await step.locator('[data-rx-registry]').innerText()).includes('2026-12-07'), 'reyestr sanasi koʻrsatilgan');
        await shot('20c-doctor-rx-registry');
        // Xavfli tayinlov (iAPF + sartan) bilan keyingi bosqichga oʻtilmaydi: kartochka belgilanadi, sabab yoziladi; olib tashlansa — oʻtadi.
        await search.fill('Losartan');
        await step.locator('#rx-found [data-rx=losar]').getByRole('button', { name: 'Retseptga qoʻshish' }).click();
        const losar = step.locator('section[data-rx=losar][data-rx-blocked]');
        await losar.waitFor();
        await step.locator('#primary').click();
        await step.locator('section[data-rx=losar].card--blocked').waitFor();
        assert((await step.locator('.note, [role=alert], [role=status]').filter({ hasText: 'keyingi bosqichga oʻtib boʻlmaydi' }).count()) > 0, 'xavfli dori sababi aytilgan');
        assert(await step.locator('section[data-rx=enal]').count() === 1, 'bosqich almashmadi');
        await shot('20d-doctor-rx-blocked');
        await losar.getByRole('button', { name: 'Olib tashlash' }).click();
        await step.locator('section[data-rx=losar]').waitFor({ state: 'detached' });
        await search.fill('');
        // Kombinatsiyaning yarmi: amlodipin qoʻshilmagan — sababi belgilanmaguncha oʻtilmaydi, karta «ikki dori» deb yozib bitta dori qoldirmaydi.
        await step.locator('[data-rx-half=enal]').waitFor();
        await onePrimary();
        assert((await text('#primary')).trim() === 'Retseptlarni saqlash: 1 ta', 'asosiy tugma retseptlar sonini aytadi');
        await step.locator('#primary').click();
        await step.getByText('Kombinatsiya tugallanmagan').waitFor();
        assert(await step.locator('section[data-rx=enal]').count() === 1, 'sababsiz bosqich almashmadi');
        await step.locator('[data-rx-half=enal] [data-skip=step]').click();
        await step.locator('section[data-rx=enal] [data-rx-skipped=step]').getByText('Amlodipinum tayinlanmadi: Bosqichma-bosqich').waitFor();
        await step.locator('#primary').click();
      },
      outcome: async step => {
        // Takroriy qabul — 10 kundan keyin deb yozildi; nazoratga yozuv esa (imzo qadamida) bir oydan keyin: imzodan oldin soʻraladi.
        // Sana tizimdan: bemor dispanser hisobida, davolash boshlandi — 1 oydan keyin; qayerdan olingani maydon ostida.
        await step.locator('[data-derived-note=next]').getByText('Davolash oʻzgardi').waitFor();
        if (process.env.E2E_SHOTS) await step.locator('[data-field=next]').screenshot({ path: join(process.env.E2E_SHOTS, '20e-next-from-plan.png') });
        const d = new Date(Date.now() + 10 * 864e5).toISOString().slice(0, 10);
        await step.locator('[data-field=next] input').fill(d);
        await step.locator('[data-derived-note=next]').waitFor({ state: 'detached' });       // shifokor oʻzgartirdi — sana endi uniki
      },
      sign: async step => {
        assert(await mismatches() === 0, 'mijoz va server shakl hisobi bir xil (shifokor kartasi)');
        await step.locator('.confirm').getByText('I10').waitFor();
        // Xavf guruhi: buyruq boʻyicha taklif (ortiqcha vazn — 2-guruh) sababi bilan; shifokor qoldiradi yoki oʻzgartiradi.
        await step.locator('#risk').getByText('Taklif: 2-guruh').waitFor();
        await step.locator('#risk').getByText('Ortiqcha vazn (TVI ≥ 25)').waitFor();
        assert(await step.locator('#risk input:checked + label').innerText() === '2-guruh', 'taklif qilingan guruh belgilangan');
        // Keyingi nazorat: davolash boshlandi (enalapril) — tizim 1 oyni taklif qiladi; shifokor vaqtni bosadi.
        const next = step.locator('[data-next-control][data-next-why=changed]');
        await next.getByText('Davolash boshlandi yoki oʻzgardi').waitFor();
        assert(await next.locator('input[name=next-days]:checked + label').innerText() === '1 oy', 'taklif: 1 oydan keyin');
        await next.locator('[data-next-time]').first().click();
        await next.getByText(/^Yozildi: /).waitFor();
        // Kartani tekshirish: band tasdiqlanmaguncha imzo tugmasi faol emas va sababini aytadi; tasdiq yozuvga tushadi.
        const review = step.locator('#review');
        await review.waitFor();
        const items = await review.locator('[data-review-item]').evaluateAll(els => els.map(e => e.dataset.reviewItem));
        console.log(`     kartani tekshirish: ${items.join(', ')}`);
        assert(items.length > 0 && (await step.locator('#primary').getAttribute('aria-disabled')) === 'true', 'tasdiqlanmagan band bor — imzo tugmasi faol emas');
        assert((await text('[data-block=sign] .btn-why')).includes('tasdiqlang yoki tuzating'), 'tugma nimani kutayotganini aytadi');
        await shot('21c-card-review');
        for (const code of items) {
          await review.locator(`[data-review-item="${code}"]`).getByRole('button', { name: 'Tasdiqlayman' }).click();
          await review.locator(`[data-review-item="${code}"][data-review-ok=true]`).waitFor();
        }
        await review.getByText('Hammasi tekshirildi').waitFor();
        await onePrimary();
        await shot('21-doctor-sign');
        await step.locator('#primary').click();
        await step.getByText('Tasdiqlaysizmi?').waitFor();
        await step.locator('#primary-yes').click();
        return true;
      },
    });
    await page.locator('#signed').getByText('Koʻrik imzolandi').waitFor();
    await page.locator('#signed').getByText('Sinov imzosi — yuridik kuchga ega emas').waitFor();
    // Bemorga eslatma: dorilar, keyingi nazorat sanasi, qachon 103 — kabineti yoʻq bemorga shifokor oʻzi aytadi.
    const memo = await text('#signed [data-memo=none]');
    assert(memo.includes('Enalaprilum') && memo.includes('Keyingi nazorat:') && memo.includes('103'), `eslatma toʻliq: ${memo}`);
    if (process.env.E2E_SHOTS) await page.locator('#signed [data-memo]').screenshot({ path: join(process.env.E2E_SHOTS, '21a-memo.png') });
    await page.locator('#transfer-text').waitFor();
    assert((await text('#transfer-text')).length > 50, 'koʻchirish uchun tayyor matn bor');
    assert(!(await text('#transfer-text')).includes('SAB: '), 'yozuv shifokor uslubida: «AB 140/90», «SAB: 140» emas');
    if (process.env.E2E_SHOTS) await page.locator('#transfer').screenshot({ path: join(process.env.E2E_SHOTS, '21b-transfer-text.png') });
    await page.locator('#transfer-copy').click();
    await page.locator('#transfer-done').click();
    await page.locator('#transfer').getByText(/Koʻchirish vaqti qayd etildi/).waitFor();
    await page.locator('#prints').getByRole('button', { name: /Ambulatoriya kartasi/ }).click();
    await page.locator('[data-sheet="doc.visit_record"] .print-sheet').getByText(/Imzolagan:/).waitFor();
    assert((await text('.print-sheet')).includes('Ambulatoriya kartasi'), 'chop etiladigan karta sarlavhasi');
    await onePrimary();
    await page.locator('#signed #primary').click();
    await page.getByText('Navbat boʻsh').waitFor();
    ok('shifokor: karta darhol ochildi, I10 tashxisi, «Skrining: ayol, 58 yosh» sababli tavsiyalar qabul qilindi, koʻrik sinov imzosi bilan imzolandi');
    await logout();
    noErrors();

    console.log('11. Ikkinchi tashrif: tarix darvozasi, oynani yigʻish va qaytarish');
    await login(staff.reg.login, NEW_PASSWORD);
    await workplace('Ish joyi');
    await book('Nazorat koʻrigi');
    await logout();
    await login(staff.nurse.login, NEW_PASSWORD);
    await workplace('Shifokorgacha koʻrik');
    await nurseVisit(false);
    await logout();
    await login(doctor.login, NEW_PASSWORD);
    await workplace('Oilaviy shifokor');
    await page.setViewportSize({ width: 1280, height: 420 });      // past ekran: tarix oxiri koʻrinmaydi, varaqlash kerak
    await page.waitForFunction(() => window.innerHeight === 420);    // oʻlcham sahifaga yetib borguncha kutamiz: aks holda tarix baland oynada «koʻrilgan» boʻlib qoladi
    await page.locator(`#waiting [data-patient="${PATIENT}"]`).getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('#hist-full [data-history]').waitFor();
    assert(await page.locator('#hist-full [data-history]').count() === 1, 'tarixda bitta karta');
    assert((await text('#history .phead')).includes('2-guruh'), 'imzodan keyin bemor sarlavhasida xavf guruhi: 2-guruh');
    assert((await text('#hist-full')).includes('I10') && (await text('#hist-full')).includes('Sinov imzosi'), 'tarix kartasi: tashxis va sinov imzosi belgisi');
    assert((await text('#hist-full [data-hist=education]')).includes('Ovqatlanish'), 'tarix kartasi: oʻqitish mavzulari alohida');
    assert((await text('#hist-full [data-hist=orders]')).includes('TTG') && !(await text('#hist-full [data-hist=orders]')).includes('Ovqatlanish'), 'tarix kartasi: qoʻshimcha tekshiruv nomi bilan');
    assert(await page.locator('#win').count() === 0, 'tarix koʻrilmaguncha yangi karta ochilmaydi');
    await page.locator('#dock .btn-why').filter({ hasText: 'yana 1 ta karta' }).waitFor();
    assert((await page.locator('#dock #primary').getAttribute('aria-disabled')) === 'true', 'karta ochish tugmasi faol emas');
    await shot('22-history-gate');
    await page.locator('#hist-full .hist__end').last().scrollIntoViewIfNeeded();
    await page.locator('#dock #primary:not([aria-disabled])').waitFor();
    await page.setViewportSize({ width: 1280, height: 900 });
    // Karta varaq koʻrinishida (Prototipdagidek): sarlavha, raqamlangan boʻlimlar, tashxis alohida qatorda, retsept lotincha, imzo qatori.
    const record = page.locator('#hist-full [data-hist=text]');
    assert((await record.locator('.hsheet__title').innerText()) === 'AMBULATOR BEMORNING TIBBIY KARTASI', 'tarix kartasi — varaq sarlavhasi bilan');
    assert(/^\d+\. Tashxis$/.test(await record.locator('[data-record=Tashxis] h4').innerText()), 'varaq boʻlimlari raqamlangan');
    assert((await record.locator('[data-record=Tashxis] p').first().innerText()).startsWith('Asosiy tashxis: I10'), 'toʻliq yozuv: tashxis alohida qatorda, asosiy yoki hamroh');
    assert((await text('#hist-full .hsum')).toLowerCase().includes('kim koʻrgan'), 'chapda karta boʻyicha qisqacha: kim koʻrgan');
    await record.locator('[data-record=Retseptlar] [lang=la]').filter({ hasText: 'Rp.: Tab. Enalaprili 0,01 N. 60 D.S.' }).waitFor();
    await record.locator('[data-record=Retseptlar]').getByText('Amlodipinum tayinlanmadi: bosqichma-bosqich boshlash').waitFor();     // asos oʻziga zid emas
    await record.locator('[data-record=Tashxis]').getByText('I10 Essensial (birlamchi) gipertenziya').waitFor();     // tashxis nomi oʻzbekcha
    await record.locator('[data-record="Murojaat turi"]').getByText('oʻtkir kasallik').waitFor();          // murojaat turi yozuvda
    await shot('22b-history-full');
    await onePrimary();
    await page.locator('#dock #primary').click();
    await page.locator('#win [data-visit-card="card.doctor"]').waitFor();
    // Keng ekranda karta oʻng panelda: tarix chapda koʻrinib turadi va varaqlanadi (TZ 7.1 A.5).
    assert(await page.evaluate(() => { const w = document.querySelector('#win').getBoundingClientRect(), h = document.querySelector('#hist-full').getBoundingClientRect();
      return !document.querySelector('#history').hasAttribute('inert') && w.left > 0 && h.right <= w.left + 1; }), 'karta oʻngda, tarix chapda ochiq qoladi');
    assert(await page.locator('#hist-full .hsheet').first().isHidden() && await page.locator('#hist-full .hsum').first().isVisible(), 'karta ochiq: chapda faqat qisqacha, varaqlar yashirin');
    await page.waitForFunction(() => document.querySelector('#win').getAnimations().length === 0);
    await shot('22c-history-drawer');
    // Bemor pasporti: hisob (birinchi tashrifda olingan), QB dinamikasi ikki tashrif boʻyicha, muddati oʻtgan skrining.
    const pass = page.locator('#win [data-passport]');
    await pass.waitFor();
    assert((await pass.locator('[data-passport-disp]').first().innerText()).includes('I10'), 'pasport: dispanser hisobi');
    assert((await pass.locator('[data-passport-measure=bp]').innerText()).includes('←'), 'pasport: QB oldingi tashrif bilan');
    assert(await pass.locator('[data-passport-over=screening]').count() >= 1, 'pasport: muddati oʻtgan skrining');
    if (process.env.E2E_SHOTS) await pass.screenshot({ path: join(process.env.E2E_SHOTS, '22c1-passport.png') });
    // Profilaktika: jinsi va yoshiga koʻra roʻyxat (ayol, 58): oʻlchovlar bajarilgan, mammografiya — kerak.
    await page.locator('#win [data-track-choice] label').filter({ hasText: 'Profilaktika' }).click();
    await page.locator('#win [data-checklist]').waitFor();
    assert(await page.locator('#win [data-check="form.nurse.vitals"][data-check-state=done]').count() === 1, 'roʻyxat: QB oʻlchangan');
    assert(await page.locator('#win [data-check=mammo]').count() === 1 && await page.locator('#win [data-check-group=screen] [data-check]').count() >= 3, 'roʻyxat: skrining soʻrovnomalari va mammografiya');
    assert(await page.locator('#win [data-check="scr.prostate"]').count() === 0, 'roʻyxat jinsga qarab');
    await shot('22c2-prevent-checklist');
    // Nazorat koʻrigi: shifokor turni «Surunkali» qiladi — epidemiologik anamnez soʻralmaydi, shikoyatlar «oʻtgan safardagidek».
    await page.locator('#win [data-track-choice] label').filter({ hasText: 'Surunkali' }).click();
    await page.locator('#win [data-track-choice][data-track=chronic] input:checked').waitFor({ state: 'attached' });
    await page.locator('#win #steps .step[data-key=epid]').waitFor({ state: 'detached' });
    await page.locator('#win [data-checklist]').waitFor({ state: 'detached' });
    await page.locator('#win [data-repeat-offer="form.doctor.complaints"] button').click();
    await page.locator('#win [data-repeated="form.doctor.complaints"]').waitFor();
    await page.locator('#win [data-section=sec_gen]').getByText('1 ta belgilangan').waitFor();       // oʻtgan safar: holsizlik — Ha
    assert(await page.locator('#win [data-repeat-offer="form.doctor.objective"]').count() === 0, 'koʻrik oʻtgan safardan olinmaydi');
    await shot('22d-chronic-repeat');
    await page.locator('#win [data-section=sec_gen] button.list-row').click();
    await page.locator('#win [data-field=weak] .seg label').filter({ hasText: 'Ha' }).click();
    await page.locator('#win [data-field=weak_onset] .seg label').first().click();
    await page.locator('#win-min').click();
    await page.locator('#dock-step').filter({ hasText: 'Toʻxtalgan joy: Shikoyatlar' }).waitFor();
    assert(await page.locator('#win').isHidden(), 'oyna yigʻildi — tarix koʻrinadi');
    await onePrimary();
    await shot('23-history-dock');
    await page.locator('#dock #primary').click();
    await page.locator('#win [data-field=weak_onset]').waitFor();
    assert(await page.locator('#win [data-field=weak] input:checked').count() === 1 && await page.locator('#win [data-field=weak_onset] input:checked').count() === 1, 'oyna qaytarilgach kiritilgan javoblar joyida');
    // Qisqachaga bosish: karta yigʻiladi, varaq ochiladi, oʻng chetda karta qirrasi qoladi; qirra bosilsa karta qaytadi.
    await page.locator('#hist-full .hsum').first().click();
    await page.locator('#win-edge').waitFor();
    assert(await page.locator('#win').isHidden() && await page.locator('#hist-full .hsheet').first().isVisible(), 'qisqachaga bosildi: karta yigʻildi, tarix varagʻi ochildi');
    await page.waitForFunction(() => document.querySelector('#win-edge').getAnimations().length === 0);
    await shot('23b-history-edge');
    await page.locator('#win-edge').click();
    await page.locator('#win [data-field=weak_onset] input:checked').waitFor();
    assert(await page.locator('#win-edge').count() === 0, 'qirra bosilgach karta qaytdi, qirra yoʻqoldi');
    assert(await page.locator('.shell > .side').isVisible(), 'yangi karta ochiq paytda chap menyu joyida');
    // Tutqichni oʻngga tortish: ozgina — joyiga qaytadi, choragidan koʻp — karta yigʻiladi.
    await page.waitForFunction(() => document.querySelector('#win').getAnimations().length === 0);   // panel chiqib boʻlguncha kutamiz
    const g = await page.locator('#win-grip').boundingBox();
    await page.mouse.move(g.x + g.width / 2, g.y + g.height / 2); await page.mouse.down(); await page.mouse.move(g.x + 60, g.y + g.height / 2, { steps: 4 }); await page.mouse.up();
    assert(await page.locator('#win').isVisible() && await page.locator('#win-edge').count() === 0, 'ozgina tortildi — karta joyida qoldi');
    await page.waitForFunction(() => document.querySelector('#win').getAnimations().length === 0);
    await page.mouse.move(g.x + g.width / 2, g.y + g.height / 2); await page.mouse.down(); await page.mouse.move(g.x + 500, g.y + g.height / 2, { steps: 8 }); await page.mouse.up();
    await page.locator('#win-edge').waitFor();
    assert(await page.locator('#win').isHidden(), 'oʻngga tortildi — karta yigʻildi');
    ok('ikkinchi tashrif: tarixda bitta karta, oxirigacha varaqlanmaguncha karta ochilmadi; oyna yigʻildi va kiritilgani bilan qaytdi');
    await logout();
    noErrors();

    console.log('12. Xavfli belgi: shoshilinch yoʻl');
    const URGENT = 'Yusupov Sardor';
    await login(staff.reg.login, NEW_PASSWORD);
    await workplace('Ish joyi');
    await page.locator('#patient-name').fill(URGENT);
    await page.locator('.seg label').filter({ hasText: 'Erkak' }).click();
    await page.locator('#patient-birth').fill('1981-05-10');
    await page.locator('#patient-allergies').fill('Penitsillin');
    await page.locator('#primary').click();
    await page.locator('#book-purpose').fill('Koʻkrakda ogʻriq');
    await page.locator('#primary').click();
    await page.locator('.toast').filter({ hasText: 'qabulga yozildi' }).waitFor();
    await logout();
    await login(staff.nurse.login, NEW_PASSWORD);
    await workplace('Shifokorgacha koʻrik');
    await page.locator(`#waiting [data-patient="${URGENT}"]`).getByRole('button', { name: 'Koʻrikni ochish' }).click();
    await page.locator('[data-visit-card="card.nurse"]').waitFor();
    assert((await text('.phead')).includes('Penitsillin'), 'allergiya bemor sarlavhasida');
    await passSteps({
      vitals: async step => { for (const [code, v] of [['sys', '120'], ['dia', '80'], ['hr', '70']]) await step.locator(`[data-field=${code}] input`).fill(v); },
      triage: async step => {
        await step.locator('[data-field=rf_chest] .seg label').filter({ hasText: 'Bor' }).click();
        await page.locator('[role=alert]').filter({ hasText: 'Xavfli belgi: Koʻkrak qafasida ogʻriq' }).waitFor();     // xavfli belgi darhol koʻrinadi
        assert(await step.locator('[data-field=rf_preg]').count() === 0, 'erkak bemorda homiladorlik savoli yoʻq');
      },
      screening: async step => {
        const forms = await step.locator('[data-form-box]').evaluateAll(els => els.map(e => e.dataset.formBox));
        assert(forms.join() === 'scr.angina,scr.cvd,scr.findrisc,scr.prostate', `45 yoshli erkak uchun soʻrovnomalar: ${forms.join()}`);
        // Bemor bitta soʻrovnomadan bosh tortdi — u toʻldirilgan hisoblanadi.
        await step.locator('[data-form-box="scr.prostate"]').getByRole('button', { name: 'Bemor javob berishdan bosh tortdi' }).click();
        await step.locator('[data-form-box="scr.prostate"][data-form-state=refused]').waitFor();
        await step.locator('[data-form-box="scr.findrisc"]').getByRole('button', { name: 'Bemor javob berishdan bosh tortdi' }).click();
        await step.locator('[data-form-box="scr.findrisc"][data-form-state=refused]').waitFor();
      },
    });
    await page.locator('#primary').click();
    // Qaror (30.11.2026): 103 ni hamshira chaqiradi, tashrif unda yopiladi; bemor shifokorga tushmaydi.
    await page.locator('[data-visit-card="card.emergency"]').waitFor();
    await page.locator('[role=alert]').filter({ hasText: 'Xavfli belgi' }).waitFor();
    await shot('24-branched');
    await passSteps({
      call: async step => {
        await step.locator('[data-field=called] .seg label').filter({ hasText: '103 chaqirildi' }).click();
        await step.locator('[data-field=called_at] input').fill('10:42');
      },
      sign: async step => {
        assert((await page.locator('[role=alert]').filter({ hasText: 'shifokorga yuborilmaydi' }).count()) === 1, 'shoshilinch kartada: bemor shifokorga yuborilmaydi');
        assert(await page.locator('#risk').count() === 0, 'shoshilinch kartada xavf guruhi yoʻq');
        await shot('25-emergency');
        await step.locator('#primary').click(); await step.locator('#primary-yes').click(); return true;
      },
    });
    await page.locator('#signed').getByText('Koʻrik imzolandi').waitFor();
    await page.locator('#signed #primary').click();
    await page.locator('#waiting').waitFor();
    await page.locator(`#waiting [data-patient="${URGENT}"]`).waitFor({ state: 'detached' });
    await logout();
    await login(doctor.login, NEW_PASSWORD);
    await workplace('Oilaviy shifokor');
    await page.locator('#waiting').waitFor();
    assert(await page.locator(`#waiting [data-patient="${URGENT}"]`).count() === 0, 'shifokor navbatida shoshilinch bemor yoʻq');
    assert((await text('#c-urgent')).trim() === '0', 'shifokor navbati: shoshilinch bemor yoʻq');
    ok('xavfli belgi: hamshira shoshilinch yoʻlni ochdi, 103 chaqiruvini qayd qildi va tashrifni oʻzida yopdi; shifokorga bemor tushmadi');
    await logout();
    noErrors();

    console.log(`\nOK: zanjir toʻliq oʻtdi — ${steps} qadam, konsolda xato yoʻq`);
  } catch (e) {
    // Xato boʻlsa — ekranda nima turgani (birinchi qatorlar) va oxirgi API javoblari chiqariladi.
    if (failPage) console.error(`\nEKRAN: ${(await failPage.locator('body').innerText().catch(() => '')).replace(/\s+/g, ' ').slice(0, 600)}\nAPI: ${lastApi.join(' | ')}`);
    throw e;
  } finally {
    await browser.close();
    server.kill('SIGTERM');
  }
}

main().catch(e => { console.error(`\nXATO: ${e.stack ?? e}`); process.exit(1); });
