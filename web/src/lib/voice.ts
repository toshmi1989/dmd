import { post } from './api';

/* Ovozli yordamchi — brauzer tomoni (TZ 7.3, 4-qadam, qoʻngʻiroq imitatsiyasi).
   Sintez: «browser» — speechSynthesis (oʻzbek ovozi boʻlmasa — turkcha, keyin ruscha: oʻzbek lotin matnini turk ovozi tushunarliroq oʻqiydi),
   «http» — administrator ulagan xizmat, «elevenlabs» — ElevenLabs bulut xizmati (ikkalasi ham /api/care/voice/tts orqali), «off» — faqat matn.
   Tanish: «browser» — SpeechRecognition (Chrome, Edge; ovoz Google serverlariga ketadi), «http» — yozib olib serverga yuborish. */

export type Mode = 'browser' | 'http' | 'elevenlabs' | 'off';
/** Sintez yoki tanish platforma serveri orqali: oʻz xizmatimiz (http) yoki ElevenLabs bulut xizmati. */
export const viaServer = (m: Mode | undefined): boolean => m === 'http' || m === 'elevenlabs';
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

let turn = 0;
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
  const my = ++turn;
  if (viaServer(mode)) {
    let cancel = () => undefined as void;
    const stopped = new Promise<null>(res => { cancel = () => res(null); });
    current = { stop: cancel };                  // ovoz hali yuklanmoqda — gapni boʻlish shu payt ham ishlaydi
    const blob = await Promise.race([prefetch(text, lang), stopped]);
    if (my !== turn) return;                     // toʻxtatildi: kechikkan ovoz endi yangramaydi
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
  turn++;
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

/* ── Gapni boʻlish (barge-in): robot gapirayotganda ham mikrofon eshitadi ──
   Robot ovozi karnaydan mikrofonga qaytadi (aks-sado). Shuning uchun robot gapirayotganda chegara balandroq: aks-sado darajasining
   oʻrtachasidan 3 baravar va kamida 3×LEVEL, ovoz esa kamida 250 ms davom etishi kerak. Brauzerning aks-sadoni oʻchirishi (echoCancellation)
   karnaydan chiqqan <audio> uchun har doim ishlamaydi — quloqchin bilan ishonchliroq. Yozuv — toza PCM (WAV 16 kHz): gap boshlanishidan
   400 ms oldingi qism ham qoʻshiladi (soʻz boshi kesilmaydi), robot ovozi esa faylga tushmaydi. */
const PREROLL_MS = 400;
const BARGE_MIN_MS = 180;      // robot gapirayotganda — shuncha uzun ovoz boʻlsagina «gapni boʻldi»
const SPEECH_MIN_MS = 120;
const NO_ANSWER_MS = 12000;    // robot tugatgach shuncha kutadi

/* Qoʻngʻiroq davomida bitta mikrofon oqimi: har javobda qayta ochish 0,2–0,5 s yeydi — shu payt gapni boʻlish eshitilmasdi. */
let mic: Promise<MediaStream | null> | null = null;
function openMic(): Promise<MediaStream | null> {
  if (mic) {
    const m = mic;
    return m.then(st => (st && st.getAudioTracks().some(t => t.readyState === 'live') ? st : (mic = null, openMic())));
  }
  mic = navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).catch(() => null);
  return mic;
}
export function warmMic(): void { void openMic(); }
export function releaseMic(): void {
  const m = mic;
  mic = null;
  void m?.then(st => st?.getTracks().forEach(t => t.stop()));
}

export type Live = { done: Promise<Blob | null>; stop: () => void };

export function listenLive(o: { robotTalking: () => boolean; onSpeech: () => void; keep?: boolean; onLevel?: (v: number) => void }): Live {
  let stopper = () => undefined as void;
  const done = (async () => {
    const stream = await openMic();
    if (!stream) return null;
    const ctx = new AudioContext();
    const src = ctx.createMediaStreamSource(stream);
    const node = ctx.createScriptProcessor(2048, 1, 1);
    const rate = ctx.sampleRate, frameMs = 2048 / rate * 1000;
    const pre: Float32Array[] = [], body: Float32Array[] = [];
    let spoke = false, loudMs = 0, quietMs = 0, talkMs = 0, echo = 0, idleSince = performance.now(), finished = false;
    const ended = new Promise<void>(res => {
      stopper = () => { if (!finished) { finished = true; res(); } };
    });
    node.onaudioprocess = e => {
      if (finished) return;
      const x = new Float32Array(e.inputBuffer.getChannelData(0));
      let sum = 0;
      for (let i = 0; i < x.length; i++) sum += x[i]! * x[i]!;
      const rms = Math.sqrt(sum / x.length);
      o.onLevel?.(rms);
      const robot = o.robotTalking();
      if (robot && !spoke) echo = echo * 0.95 + rms * 0.05;
      if (robot) idleSince = performance.now();
      if (!spoke) {
        pre.push(x);
        while (pre.length * frameMs > PREROLL_MS) pre.shift();
        const level = robot ? Math.max(LEVEL * 2, echo * 2.2) : LEVEL;
        loudMs = rms > level ? loudMs + frameMs : Math.max(0, loudMs - frameMs);
        if (loudMs >= (robot ? BARGE_MIN_MS : SPEECH_MIN_MS)) {
          spoke = true;
          body.push(...pre);
          o.onSpeech();
        } else if (!robot && performance.now() - idleSince > NO_ANSWER_MS) stopper();
        return;
      }
      body.push(x);
      talkMs += frameMs;
      quietMs = rms > LEVEL ? 0 : quietMs + frameMs;
      if (quietMs > SILENCE_MS || talkMs > MAX_TALK_MS) stopper();
    };
    src.connect(node);
    node.connect(ctx.destination);           // ScriptProcessor faqat ulanganda ishlaydi; chiqishi jim (nol)
    await ended;
    node.disconnect(); src.disconnect();
    void ctx.close();                         // mikrofon ochiq qoladi — keyingi javobni kechikmasdan eshitadi (releaseMic — qoʻngʻiroq tugaganda)
    return spoke && o.keep !== false ? wav(body, rate) : null;
  })();
  return { done, stop: () => stopper() };
}

/** Float32 kadrlar → WAV, 16 kHz, mono, 16 bit (Ovoz xizmati ffmpeg’siz oʻqiydi). */
export function wav(frames: Float32Array[], rate: number, out = 16000): Blob {
  const n = frames.reduce((a, f) => a + f.length, 0);
  const all = new Float32Array(n);
  let k = 0;
  for (const f of frames) { all.set(f, k); k += f.length; }
  const m = Math.floor(n * out / rate);
  const pcm = new Int16Array(m);
  const r = rate / out;
  for (let i = 0; i < m; i++) {               // oʻrtacha qiymat oynasi — oddiy past chastotali filtr (qayta namunalashda shovqin kam)
    const a = Math.floor(i * r), b = Math.max(a + 1, Math.floor((i + 1) * r));
    let v = 0;
    for (let j = a; j < b && j < n; j++) v += all[j]!;
    pcm[i] = Math.max(-1, Math.min(1, v / (b - a))) * 0x7fff;
  }
  const buf = new ArrayBuffer(44 + pcm.byteLength), d = new DataView(buf);
  const str = (o: number, s: string) => { for (let i = 0; i < s.length; i++) d.setUint8(o + i, s.charCodeAt(i)); };
  str(0, 'RIFF'); d.setUint32(4, 36 + pcm.byteLength, true); str(8, 'WAVE'); str(12, 'fmt ');
  d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, out, true); d.setUint32(28, out * 2, true);
  d.setUint16(32, 2, true); d.setUint16(34, 16, true); str(36, 'data'); d.setUint32(40, pcm.byteLength, true);
  new Int16Array(buf, 44).set(pcm);
  return new Blob([buf], { type: 'audio/wav' });
}

/** Yozuvni serverga: tanish xizmati javobni tushunadi. */
export async function sendAudio<T>(url: string, blob: Blob): Promise<T> {
  const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': blob.type || 'audio/webm', 'x-requested-with': 'dmd' }, body: blob });
  if (!r.ok) throw new Error(String(r.status));
  return r.json() as Promise<T>;
}

export const sayText = <T,>(url: string, text: string, via: 'voice' | 'text', conf: number | null) => post<T>(url, { text, via, conf });

/** Ovozlarni yozib olish ekrani: mikrofondan toʻliq yozuv (toʻxtatguncha), boshi va oxiridagi jimlik kesiladi (150 ms zaxira bilan). */
export type Take = { stop: () => Promise<Blob | null>; level: () => number };
export async function recordTake(maxMs = 30000): Promise<Take> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);
  const node = ctx.createScriptProcessor(4096, 1, 1);
  const frames: Float32Array[] = [];
  let lvl = 0, total = 0, finished = false;
  node.onaudioprocess = e => {
    if (finished) return;
    const x = new Float32Array(e.inputBuffer.getChannelData(0));
    let s = 0;
    for (let i = 0; i < x.length; i++) s += x[i]! * x[i]!;
    lvl = Math.sqrt(s / x.length);
    if (total < maxMs * ctx.sampleRate / 1000) { frames.push(x); total += x.length; }
  };
  src.connect(node); node.connect(ctx.destination);
  return {
    level: () => lvl,
    stop: async () => {
      finished = true;
      node.disconnect(); src.disconnect(); stream.getTracks().forEach(t => t.stop());
      const rate = ctx.sampleRate;
      await ctx.close();
      const n = frames.reduce((a, f) => a + f.length, 0);
      const all = new Float32Array(n);
      let k = 0;
      for (const f of frames) { all.set(f, k); k += f.length; }
      const win = Math.round(rate * 0.02), pad = Math.round(rate * 0.15);
      const loud = (i: number) => { let s = 0; for (let j = i; j < i + win && j < n; j++) s += all[j]! * all[j]!; return Math.sqrt(s / win) > LEVEL; };
      let a = 0, b = n - win;
      while (a < n - win && !loud(a)) a += win;
      while (b > a && !loud(b)) b -= win;
      if (b <= a) return null;
      return wav([all.subarray(Math.max(0, a - pad), Math.min(n, b + win + pad))], rate);
    },
  };
}

export async function blobBase64(b: Blob): Promise<string> {
  const bytes = new Uint8Array(await b.arrayBuffer());
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
