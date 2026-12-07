import { post } from './api';

/* Ovozli yordamchi — brauzer tomoni (TZ 7.3, 4-qadam, qoʻngʻiroq imitatsiyasi).
   Sintez: «browser» — speechSynthesis (oʻzbek ovozi boʻlmasa — turkcha, keyin ruscha: oʻzbek lotin matnini turk ovozi tushunarliroq oʻqiydi),
   «http» — administrator ulagan xizmat (/api/care/voice/tts), «off» — faqat matn.
   Tanish: «browser» — SpeechRecognition (Chrome, Edge; ovoz Google serverlariga ketadi), «http» — yozib olib serverga yuborish. */

export type Mode = 'browser' | 'http' | 'off';
export type Heard = { text: string; conf: number | null };

const LOCALE: Record<string, string> = { uz: 'uz-UZ', ru: 'ru-RU' };
const FALLBACK: Record<string, string[]> = { uz: ['uz', 'tr', 'kk', 'ru'], ru: ['ru'] };
const SILENCE_MS = 1300;       // gap tugadi deb hisoblash uchun jimlik
const MAX_TALK_MS = 12000;     // bitta javob uchun eng uzoq yozuv
const NO_VOICE_MS = 900;       // ovoz yoʻq — matnni oʻqish uchun qisqa toʻxtam
const LEVEL = 0.02;            // jimlik chegarasi (RMS)
const GUARD_BASE_MS = 2500;    // onend kelmasa (Chrome uzun gapda «osilib» qoladi) — matn uzunligiga qarab kutish chegarasi
const GUARD_CHAR_MS = 110;

type Rec = { lang: string; interimResults: boolean; maxAlternatives: number; continuous: boolean; start(): void; stop(): void; abort(): void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string; confidence: number }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null; onend: (() => void) | null };
type RecCtor = new () => Rec;

function recCtor(): RecCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecCtor; webkitSpeechRecognition?: RecCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const canSpeak = () => typeof window !== 'undefined' && !!window.speechSynthesis;
export const canHear = () => recCtor() !== null;
export const canRecord = () => typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== 'undefined';

function voiceFor(lang: string): SpeechSynthesisVoice | null {
  const all = window.speechSynthesis.getVoices();
  for (const pre of FALLBACK[lang] ?? [lang]) {
    const v = all.find(x => x.lang.toLowerCase().startsWith(pre));
    if (v) return v;
  }
  return null;
}

/** Qaysi ovoz oʻqiydi — sozlamalar va qoʻngʻiroq oynasida koʻrsatish uchun. */
export function voiceName(lang: string): string | null {
  if (!canSpeak()) return null;
  const v = voiceFor(lang);
  return v ? `${v.name} (${v.lang})` : null;
}

let current: { stop: () => void } | null = null;

const audioOf = new Map<string, Promise<Blob | null>>();
const AUDIO_KEEP = 60;

/** Xizmat ovozini oldindan soʻraydi (keyingi gaplar oldingisi aytilayotganda tayyorlanadi). */
export function prefetch(text: string, lang: string): Promise<Blob | null> {
  const key = `${lang}:${text}`;
  let p = audioOf.get(key);
  if (!p) {
    p = fetch('/api/care/voice/tts', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'x-requested-with': 'dmd' }, body: JSON.stringify({ text, lang }) })
      .then(r => {
        if (r.status !== 200) return null;
        if (r.headers.get('x-fallback')) queueMicrotask(() => audioOf.delete(key));   // vaqtinchalik ovoz: neyroovoz hali tayyorlamoqda
        return r.blob();
      }).catch(() => null);
    p.then(b => { if (!b) audioOf.delete(key); }, () => audioOf.delete(key));
    audioOf.set(key, p);
    if (audioOf.size > AUDIO_KEEP) audioOf.delete(audioOf.keys().next().value as string);
  }
  return p;
}

/** Gapni aytadi; tugaganda resolve. stopSpeaking() — toʻxtatadi. */
export async function speak(text: string, lang: string, mode: Mode): Promise<void> {
  stopSpeaking();
  if (mode === 'http') {
    const blob = await prefetch(text, lang);
    if (blob) {
      await playBlob(blob);
      return;
    }
    mode = 'browser';            // xizmat javob bermadi — brauzer aytadi
  }
  if (mode === 'off' || !canSpeak()) {
    await new Promise<void>(res => { const id = window.setTimeout(res, NO_VOICE_MS); current = { stop: () => { window.clearTimeout(id); res(); } }; });
    return;
  }
  const synth = window.speechSynthesis;
  if (!synth.getVoices().length) await new Promise<void>(res => { synth.onvoiceschanged = () => res(); window.setTimeout(res, NO_VOICE_MS); });
  await new Promise<void>(res => {
    const u = new SpeechSynthesisUtterance(text);
    const v = voiceFor(lang);
    if (v) { u.voice = v; u.lang = v.lang; } else u.lang = LOCALE[lang] ?? lang;
    const guard = window.setTimeout(() => { synth.cancel(); res(); }, GUARD_BASE_MS + text.length * GUARD_CHAR_MS);
    const end = () => { window.clearTimeout(guard); res(); };
    u.onend = end;
    u.onerror = end;
    current = { stop: () => { synth.cancel(); end(); } };
    synth.speak(u);
  });
}

/** Tayyor ovozni ijro etadi; tugaganda resolve. */
export async function playBlob(blob: Blob): Promise<void> {
  stopSpeaking();
  const url = URL.createObjectURL(blob);
  const a = new Audio(url);
  await new Promise<void>(res => {
    current = { stop: () => { a.pause(); res(); } };
    a.onended = () => res();
    a.onerror = () => res();
    void a.play().catch(() => res());
  });
  URL.revokeObjectURL(url);
}

/** Faqat xizmat ovozi (sozlamalarni sinash uchun): xizmat javob bermasa — xato, brauzer ovoziga oʻtmaydi. */
export async function speakService(text: string, lang: string): Promise<void> {
  const r = await fetch('/api/care/voice/tts', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'x-requested-with': 'dmd' }, body: JSON.stringify({ text, lang }) });
  if (r.status !== 200) throw new Error(String(r.status));
  await playBlob(await r.blob());
}

export function stopSpeaking() {
  current?.stop();
  current = null;
}

/** Brauzerda tinglash: bitta javob (jimlikda tugaydi). Natija yoʻq — null. */
export function listenBrowser(lang: string, onPartial?: (t: string) => void): { done: Promise<Heard | null>; stop: () => void } {
  const C = recCtor();
  if (!C) return { done: Promise.resolve(null), stop: () => undefined };
  const r = new C();
  r.lang = LOCALE[lang] ?? lang;
  r.interimResults = true;
  r.maxAlternatives = 1;
  r.continuous = false;
  let best: Heard | null = null;
  const done = new Promise<Heard | null>(res => {
    r.onresult = e => {
      const parts = Array.from(e.results);
      const text = parts.map(p => p[0]?.transcript ?? '').join(' ').trim();
      const fin = parts.filter(p => p.isFinal);
      onPartial?.(text);
      if (text) best = { text, conf: fin.length ? Math.min(...fin.map(p => p[0]?.confidence ?? 0).filter(c => c > 0).concat([1])) : null };
    };
    r.onerror = () => undefined;
    r.onend = () => res(best);
  });
  try { r.start(); } catch { return { done: Promise.resolve(null), stop: () => undefined }; }
  return { done, stop: () => r.stop() };
}

/** Yozib olish (sintez xizmati uchun): gap boshlangach jimlikda yoki eng uzoq vaqtda toʻxtaydi. */
export function record(onLevel?: (v: number) => void): { done: Promise<Blob | null>; stop: () => void } {
  let stopper = () => undefined as void;
  const done = (async () => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => null);
    if (!stream) return null;
    const rec = new MediaRecorder(stream);
    const chunks: Blob[] = [];
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    const ctx = new AudioContext();
    const an = ctx.createAnalyser();
    ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize);
    let spoke = false, quietSince = performance.now();
    const started = performance.now();
    const ended = new Promise<void>(res => { rec.onstop = () => res(); });
    stopper = () => { if (rec.state === 'recording') rec.stop(); };
    rec.start();
    const tick = () => {
      if (rec.state !== 'recording') return;
      an.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((a, x) => a + x * x, 0) / buf.length);
      onLevel?.(rms);
      const now = performance.now();
      if (rms > LEVEL) { spoke = true; quietSince = now; }
      if ((spoke && now - quietSince > SILENCE_MS) || now - started > MAX_TALK_MS) rec.stop();
      else requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    await ended;
    stream.getTracks().forEach(t => t.stop());
    void ctx.close();
    return chunks.length && spoke ? new Blob(chunks, { type: rec.mimeType || 'audio/webm' }) : null;
  })();
  return { done, stop: () => stopper() };
}

/** Yozuvni serverga: tanish xizmati javobni tushunadi. */
export async function sendAudio<T>(url: string, blob: Blob): Promise<T> {
  const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': blob.type || 'audio/webm', 'x-requested-with': 'dmd' }, body: blob });
  if (!r.ok) throw new Error(String(r.status));
  return r.json() as Promise<T>;
}

export const sayText = <T,>(url: string, text: string, via: 'voice' | 'text', conf: number | null) => post<T>(url, { text, via, conf });
