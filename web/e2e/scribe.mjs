/* E2E: qoʻngʻiroqda oqimli tanish (ElevenLabs Scribe realtime). Haqiqiy ElevenLabs oʻrniga — mahalliy WebSocket dubleri (fake_scribe.py),
   mikrofon — Chromium’ning soxta qurilmasi. Tekshiriladi: token manzili serverdan olinadi, ovoz PCM boʻlaklarda oqadi, oraliq matn ekranda,
   yakuniy matn javob boʻlib qabul qilinadi. Ishga tushirish: npm run build && node e2e/scribe.mjs (baza — faqat dmd_dev). */
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { resetDb, SERVER_DIR, serverEnv } from './reset-db.mjs';

const { chromium } = createRequire(import.meta.url)('playwright');
const PORT = Number(process.env.E2E_PORT ?? 8768), WS_PORT = PORT + 100;
const BASE = `http://127.0.0.1:${PORT}`;
const ADMIN = { login: 'admin', password: 'Admin-parol-2026' };
const HERE = dirname(fileURLToPath(import.meta.url));
const DIST = join(HERE, '..', 'dist', 'index.html');
const assert = (c, m) => { if (!c) throw new Error(`KUTILGAN: ${m}`); };
const ok = m => console.log(`  ✓ ${m}`);

async function main() {
  if (!existsSync(DIST)) throw new Error('web/dist yoʻq: avval npm run build');
  resetDb(ADMIN.login, ADMIN.password);
  const server = spawn('python3', ['-m', 'uvicorn', 'dmd.main:app', '--port', String(PORT), '--log-level', 'warning'], { cwd: SERVER_DIR, env: serverEnv(), stdio: ['ignore', 'inherit', 'inherit'] });
  const sessions = [];
  const fake = spawn('python3', ['-I', join(HERE, 'fake_scribe.py'), String(WS_PORT)], { stdio: ['ignore', 'pipe', 'inherit'] });
  fake.stdout.on('data', d => String(d).trim().split('\n').forEach(l => sessions.push(JSON.parse(l))));
  const browser = await chromium.launch({ args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] });
  try {
    for (let i = 0; i < 100; i++) { try { if ((await fetch(`${BASE}/healthz`)).ok) break; } catch { /* hali koʻtarilmagan */ } await new Promise(r => setTimeout(r, 200)); }
    const ctx = await browser.newContext({ locale: 'uz-UZ', viewport: { width: 1280, height: 900 }, permissions: ['microphone'] });
    await ctx.addInitScript(() => { for (const k of ['speechSynthesis', 'SpeechRecognition', 'webkitSpeechRecognition']) Object.defineProperty(window, k, { value: undefined, configurable: true }); });
    const page = await ctx.newPage();
    page.setDefaultTimeout(10_000);
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => { if (m.type() === 'error' && !/status of (401|409)/.test(m.text())) errors.push(m.text()); });
    // Sozlama: tanish — ElevenLabs, oqimli; sintez ham ElevenLabs. Token soʻrovi — dublerga (ElevenLabs’ga tarmoq yoʻq).
    await page.route('**/api/care/voice/status', r => r.fulfill({ json: { tts: 'elevenlabs', stt: 'elevenlabs', stt_live: true, lang: 'uz', pause: 1, tries: 2, telegram: false } }));
    // Sintez — ElevenLabs, lekin kalit rad etildi: robot brauzer ovoziga oʻtadi va sababini KOʻRSATADI (jim oʻtish emas).
    await page.route('**/api/care/voice/tts', r => r.fulfill({ status: 204, headers: { 'X-Voice-Error': encodeURIComponent('ElevenLabs: HTTP 401 invalid_api_key') }, body: '' }));
    let tokens = 0;
    await page.route('**/api/care/screening/calls/s/*/live', r => { tokens++; return r.fulfill({ json: { ok: true, url: `ws://127.0.0.1:${WS_PORT}/v1/speech-to-text/realtime?model_id=scribe_v2_realtime&audio_format=pcm_16000&commit_strategy=vad&language_code=uz&token=t${tokens}`, rate: 16000 } }); });

    console.log('1. Namuna maʼlumotlar va shifokor');
    await page.goto(BASE + '/#/login');
    await page.locator('#login').fill(ADMIN.login);
    await page.locator('#password').fill(ADMIN.password);
    await page.locator('#auth-primary').click();
    await page.locator('nav.side__nav a', { hasText: 'Kirish va sinov rejimlari' }).click();
    await page.locator('#demo-load').click();
    await page.locator('[data-switch=demo]').getByText(/Yuklandi/).waitFor({ timeout: 180_000 });
    await page.goto(BASE + '/#/roles');
    await page.locator('#role-list [data-district="Shimoliy tuman"] [data-place="1-son oilaviy poliklinika"]').getByRole('button', { name: /Oilaviy shifokor/ }).first().click();
    await page.locator('nav.side__nav a', { hasText: 'Mening uchastkam' }).click();
    await page.locator('#dtab-remote').click();
    ok('shifokor masofaviy skrining yorligʻida');

    console.log('2. Qoʻngʻiroq: bemor ovoz bilan javob beradi, ElevenLabs oqimda taniydi');
    const grp = page.locator('#call-plan [data-call-group]').first();
    await grp.waitFor({ timeout: 20_000 });
    assert(/ElevenLabs/.test(await page.locator('#call-plan [data-voice-modes]').innerText()), 'rejim belgisi: javobni tanish — ElevenLabs');
    await grp.getByRole('button', { name: /Ommaviy qoʻngʻiroq/ }).click();
    const dlg = page.locator('dialog[data-call-dialog]');
    await dlg.locator('[data-call-log] [data-who=me]').first().waitFor({ timeout: 30_000 });
    const fb = await dlg.locator('[data-voice-fallback]').innerText();
    assert(/brauzer ovozi/.test(fb) && /HTTP 401 invalid_api_key/.test(fb), `ovoz ishlamagani sababi bilan koʻrinadi: ${fb}`);
    const me = await dlg.locator('[data-call-log] [data-who=me]').first().innerText();
    assert(/ha, mayli/.test(me), `bemor javobi — ElevenLabs matni: ${me}`);
    assert(sessions.length >= 1 && /token=t1/.test(sessions[0].path) && /audio_format=pcm_16000/.test(sessions[0].path), `oqim ochildi: ${JSON.stringify(sessions)}`);
    await dlg.locator('[data-call-log] [data-who=bot]').nth(2).waitFor({ timeout: 20_000 });
    if (process.env.E2E_SHOTS) await dlg.screenshot({ path: join(process.env.E2E_SHOTS, '40-scribe-call.png') });
    ok(`ovozli javob oqimda tanildi va qabul qilindi (sessiyalar: ${sessions.length})`);
    await dlg.locator('[data-hangup]').click();
    await dlg.locator('[data-call-summary]').waitFor({ timeout: 20_000 });
    await dlg.getByRole('button', { name: 'Qoʻngʻiroqlarni toʻxtatish' }).click();
    assert(errors.length === 0, `konsolda xato yoʻq, lekin: ${errors.join(' | ')}`);
    console.log('\nOK: oqimli tanish — 2 qadam, konsolda xato yoʻq');
  } finally {
    await browser.close();
    server.kill();
    fake.kill();
  }
}

main().catch(e => { console.error('XATO:', e); process.exit(1); });
