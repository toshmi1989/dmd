import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Text } from '../../lib/forms';
import { talkLabel } from './RemoteSurvey';
import { canHear, canRecord, listenBrowser, listenLive, releaseMic, sayText, sendAudio, speak, stopSpeaking, voiceName, warmMic, type Mode, prefetch, viaServer, listenScribe, whenFallback } from '../../lib/voice';
import { Icon } from '../../ui/Icon';
import { Btn, Note, Status, Tag } from '../../ui/kit';

/* Masofaviy skrining, 4-qadam — ovozli yordamchi qoʻngʻirogʻi imitatsiyasi (TZ 7.3).
   Telegram boti qoʻngʻiroq qila olmaydi, shuning uchun sinov — shu sahifada: robot gapiradi (brauzer yoki ulangan xizmat),
   siz bemor oʻrnida ovoz bilan (yoki yozib) javob berasiz. Ommaviy qoʻngʻiroq — kontingent guruhi boʻyicha: guruhda savollar bir xil. */

type Member = { id: string; full_name: string; age: number | null; channel: string; questions: number; phone: boolean };
type Group = { key: string; sex: 'f' | 'm'; title: Text; age_min: number | null; age_max: number | null; count: number; no_phone: number; questions: number;
  forms: { code: string; title: Text; questions: number }[]; programs: { code: string; title: Text }[]; members: Member[] };
type Plan = { date: string; groups: Group[]; no_phone: number };
type VoiceStatus = { tts: Mode; stt: Mode; stt_live?: boolean; lang: string; pause: number; tries: number; telegram: boolean };
type Said = { kind: 'hello' | 'ask' | 'again' | 'done' | 'say'; text: string; lang: string; rec?: boolean };   // rec — jonli ovozda yozilgan ibora
type Result = { level: 'ok' | 'warn' | 'bad' | null; text: Text | null; calc: Record<string, number>; preliminary: boolean };
type LogRow = { kind: string; ai?: boolean; intent?: string; via?: string; heard?: string | null; value?: unknown; label?: string | null; conf?: number };
type Survey = { id: string; state: string; lang: string; forms: string[]; answered: number; skipped: unknown[]; alarm: boolean; result: Record<string, Result>; log: LogRow[] };
type Call = { survey: Survey; said: Said[]; open: boolean; voice_prep?: { pending: number; eta_s: number | null } | null };
type Line = { who: 'bot' | 'me'; text: string; note?: string; bad?: boolean };
type Answer = { kind: 'voice'; text: string; conf: number | null } | { kind: 'text'; text: string } | { kind: 'audio'; blob: Blob } | { kind: 'hangup' };
type Phase = 'ringing' | 'speaking' | 'listening' | 'thinking' | 'ended' | 'idle';
type Done = { member: Member; survey: Survey | null; error?: string };

const RING_MS = 2600;          // chaqiruv ovozi: odam goʻshakni koʻtarguncha
const TONE_ON_MS = 1000;
const TICK_MS = 1000;
const TONE_HZ = 425;           // qoʻngʻiroq signali chastotasi (MDH va Yevropa standarti)
const LEVEL_K = { ok: 'ok', warn: 'warn', bad: 'danger' } as const;

/** Qoʻngʻiroqlar rejasi: guruhlar va har biriga — ommaviy qoʻngʻiroq tugmasi. */
export function CallPlan({ who }: { who: string }) {
  const plan = useQuery({ queryKey: ['calls', who], queryFn: () => get<Plan>(`/api/care/screening/calls?who=${who}`) });
  const st = useQuery({ queryKey: ['voice-status'], queryFn: () => get<VoiceStatus>('/api/care/voice/status') });
  const [open, setOpen] = useState<Group | null>(null);
  return (
    <section className="dash-card" id="call-plan" aria-label={t('call.title')}>
      <div className="dash-card__head"><h2 className="dash-h2">{t('call.title')}</h2>{plan.data && <span className="muted small">{t('call.people', { n: plan.data.groups.reduce((a, g) => a + g.count, 0) })}</span>}</div>
      <p className="muted small">{t('call.lead')}</p>
      {st.data && <p className="small row" data-voice-modes>
        <Tag kind={st.data.tts === 'off' ? 'warn' : 'info'} icon="message">{t(st.data.tts === 'http' ? 'call.tts.http' : st.data.tts === 'elevenlabs' ? 'call.tts.elevenlabs' : st.data.tts === 'browser' ? 'call.tts.browser' : 'call.tts.off')}</Tag>
        <Tag kind={st.data.stt === 'off' ? 'warn' : 'info'} icon="mic">{t(st.data.stt === 'http' ? 'call.stt.http' : st.data.stt === 'elevenlabs' ? 'call.stt.elevenlabs' : st.data.stt === 'browser' ? 'call.stt.browser' : 'call.stt.off')}</Tag>
      </p>}
      {plan.isError && <Note kind="danger" title={errorText(plan.error)} />}
      {plan.data && !plan.data.groups.length && <p className="muted small">{t('call.none')}</p>}
      <ul className="plain-list stack stack--tight">
        {plan.data?.groups.map(g => (
          <li key={g.key} className="call-group" data-call-group={g.key}>
            <div className="stack stack--tight">
              <span className="strong">{loc(g.title)}</span>
              <span className="muted small">{g.programs.map(p => loc(p.title)).join(', ')}</span>
              <span className="small">{t('call.groupInfo', { n: g.count, q: g.questions })}</span>
              {g.no_phone > 0 && <span className="muted small" data-no-phone>{t('call.groupNoPhone', { n: g.no_phone })}</span>}
            </div>
            <Btn level="primary" icon="phone" onClick={() => setOpen(g)}>{t('call.mass', { n: g.count })}</Btn>
          </li>))}
      </ul>
      {plan.data && plan.data.no_phone > 0 && <p className="muted small">{t('call.noPhone', { n: plan.data.no_phone })}</p>}
      {open && st.data && <CallDialog group={open} who={who} st={st.data} close={() => setOpen(null)} />}
    </section>
  );
}

function initials(name: string) {
  return name.split(/\s+/).slice(0, 2).map(x => x[0] ?? '').join('').toUpperCase();
}

/** Qoʻngʻiroq signali (WebAudio): ovoz chiqmasa ham imitatsiya ishlayveradi. */
function ringTone(): () => void {
  try {
    const ctx = new AudioContext();
    const g = ctx.createGain();
    g.gain.value = 0;
    g.connect(ctx.destination);
    const o = ctx.createOscillator();
    o.frequency.value = TONE_HZ;
    o.connect(g);
    o.start();
    const now = ctx.currentTime;
    g.gain.setValueAtTime(0.08, now);
    g.gain.setValueAtTime(0, now + TONE_ON_MS / TICK_MS);
    return () => { try { o.stop(); void ctx.close(); } catch { /* yopilgan */ } };
  } catch { return () => undefined; }
}

const wait = (ms: number, abort: { stop: boolean }) => new Promise<void>(res => {
  const id = window.setInterval(() => { if (abort.stop) { window.clearInterval(id); res(); } }, TICK_MS / 10);
  window.setTimeout(() => { window.clearInterval(id); res(); }, ms);
});

/** Qoʻngʻiroq oynasi: guruhdagilarga navbatma-navbat qoʻngʻiroq; har birida — jonli suhbat. */
function CallDialog({ group, who, st, close }: { group: Group; who: string; st: VoiceStatus; close: () => void }) {
  const qc = useQueryClient();
  const ref = useRef<HTMLDialogElement>(null);
  const [idx, setIdx] = useState(0);
  const [phase, setPhase] = useState<Phase>('idle');
  const [lines, setLines] = useState<Line[]>([]);
  const [partial, setPartial] = useState('');
  const [typed, setTyped] = useState('');
  const [secs, setSecs] = useState(0);
  const [done, setDone] = useState<Done[]>([]);
  const [current, setCurrent] = useState<Survey | null>(null);
  const [prep, setPrep] = useState<{ pending: number; eta_s: number | null } | null>(null);
  const [voiceErr, setVoiceErr] = useState<string | null>(null);
  useEffect(() => { whenFallback(why => setVoiceErr(why)); return () => whenFallback(null); }, []);
  const [left, setLeft] = useState<number | null>(null);
  const [micErr, setMicErr] = useState(false);
  const abort = useRef({ stop: false });
  const resolver = useRef<((a: Answer) => void) | null>(null);
  const micStop = useRef<() => void>(() => undefined);
  const lang = useRef(st.lang);
  const sid = useRef('');
  const live = useRef(!!st.stt_live);         // oqimli tanish ishlamasa — shu qoʻngʻiroqda yozib yuborishga oʻtiladi
  const member = group.members[idx];
  const micOk = st.stt === 'browser' ? canHear() : viaServer(st.stt) ? canRecord() : false;

  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => { abort.current.stop = true; stopSpeaking(); micStop.current(); releaseMic(); };
  }, []);

  const talking = phase === 'speaking' || phase === 'listening' || phase === 'thinking';
  const since = useRef(0);
  useEffect(() => {
    if (!talking) return undefined;
    if (!since.current) since.current = Date.now();
    const id = window.setInterval(() => setSecs(Math.floor((Date.now() - since.current) / TICK_MS)), TICK_MS / 4);
    return () => window.clearInterval(id);
  }, [talking]);
  const logRef = useRef<HTMLOListElement>(null);
  useEffect(() => { const el = logRef.current; if (el) el.scrollTop = el.scrollHeight; }, [lines.length]);

  const push = (l: Line) => setLines(x => [...x, l]);

  /* Robot gapiradi; javob kutilayotgan boʻlsa, mikrofon shu payt ham eshitadi: bemor gapni boʻlsa — robot jim boʻladi (barge-in). */
  const robot = useRef(false);
  const barged = useRef(false);

  async function play(said: Said[]) {
    said.forEach(s => { if (viaServer(st.tts) || s.rec) void prefetch(s.text, s.lang); });      // hammasi birdan soʻraladi — gaplar orasida pauza yoʻq
    for (const s of said) {
      if (abort.current.stop || barged.current) break;
      lang.current = s.lang;
      push({ who: 'bot', text: s.text });
      setPhase('speaking');
      robot.current = true;
      await speak(s.text, s.lang, s.rec ? 'http' : st.tts);
      robot.current = false;
    }
    robot.current = false;
    if (resolver.current && !abort.current.stop) {
      setPhase('listening');
      if (!barged.current && live.current && canRecord()) startLive();      // oqimli tanish — robot tugagach (yoki gapni boʻlganda)
      else if (st.stt === 'browser' && !barged.current) startBrowser();      // brauzer tanishi — robot tugagach (yoki gapni boʻlganda)
    }
  }

  function barge() {
    if (barged.current) return;
    barged.current = true;
    if (robot.current) { stopSpeaking(); push({ who: 'bot', text: t('call.interrupted') }); }
    setPhase('listening');
  }

  function startBrowser() {
    micStop.current();
    const l = listenBrowser(lang.current, setPartial);
    micStop.current = l.stop;
    void l.done.then(h => { if (h?.text) resolver.current?.({ kind: 'voice', text: h.text, conf: h.conf }); else setMicErr(true); });
  }

  /** Oqimli tanish (ElevenLabs realtime): token serverdan, ovoz — toʻgʻridan-toʻgʻri ElevenLabs’ga. Ulanmasa — yozib yuborish. */
  function startLive() {
    micStop.current();
    let off = false, stopScribe = () => undefined as void;
    micStop.current = () => { off = true; stopScribe(); };
    void post<{ ok: boolean; url?: string; rate?: number }>(`/api/care/screening/calls/s/${sid.current}/live`).catch(() => ({ ok: false } as { ok: boolean; url?: string; rate?: number }))
      .then(g => {
        if (off || !resolver.current) return;
        if (!g.ok || !g.url) { live.current = false; startMic(); return; }
        const l = listenScribe(g.url, g.rate ?? 16000, setPartial);
        stopScribe = l.stop;
        void l.done.then(h => {
          if (h === 'failed') { if (!off && resolver.current) { live.current = false; startMic(); } return; }
          if (h?.text) resolver.current?.({ kind: 'voice', text: h.text, conf: h.conf }); else if (resolver.current && !off) setMicErr(true);
        });
      });
  }

  function startMic() {
    micStop.current();
    setPartial('');
    setMicErr(false);
    if (live.current && canRecord()) {
      // Robot hali gapirmoqda (yoki endi gapiradi): faqat gapni boʻlishni kutamiz; oqim robot tugagach ochiladi (play) — aks holda robotning
      // oʻz ovozi javob boʻlib tanilishi mumkin.
      const v = listenLive({ robotTalking: () => robot.current, keep: false, onSpeech: () => { barge(); v.stop(); startLive(); } });
      micStop.current = v.stop;
    } else if (st.stt === 'browser' && canHear()) {
      if (!robot.current) { startBrowser(); return; }
      const v = listenLive({ robotTalking: () => robot.current, keep: false, onSpeech: () => { barge(); v.stop(); startBrowser(); } });
      micStop.current = v.stop;
    } else if (viaServer(st.stt) && canRecord()) {
      const r = listenLive({ robotTalking: () => robot.current, onSpeech: barge });
      micStop.current = r.stop;
      void r.done.then(b => { if (b) resolver.current?.({ kind: 'audio', blob: b }); else if (resolver.current) setMicErr(true); });
    }
  }

  /** Javobni kutish robot gapira boshlashidan oldin boshlanadi — shuning uchun gapni boʻlish mumkin. */
  const nextAnswer = () => new Promise<Answer>(res => {
    barged.current = false;
    resolver.current = a => { resolver.current = null; micStop.current(); if (robot.current) { barged.current = true; stopSpeaking(); } res(a); };
    startMic();
  });

  function logNote(s: Survey): Pick<Line, 'note' | 'bad'> {
    const a = [...s.log].reverse().find(x => x.kind === 'answer' || x.kind === 'consent' || x.kind === 'talk');
    if (!a) return {};
    if (a.kind === 'talk') return { note: talkLabel(a.intent) + (a.ai ? ` · ${t('survey.byAi')}` : '') };
    if (a.kind === 'consent') return { note: t('call.understood', { v: t(a.value === 'yes' ? 'call.c.yes' : a.value === 'no' ? 'call.c.no' : 'call.c.later') }) };
    if (a.value == null) return { note: t('survey.notUnderstood'), bad: true };
    if (a.value === '__unknown__') return { note: t('survey.dontKnow') };
    return { note: t('call.understood', { v: a.label ?? String(a.value) }) + (a.conf != null && a.via !== 'button' ? ` · ${Math.round(a.conf * 100)} %` : '') + (a.ai ? ` · ${t('survey.byAi')}` : '') };
  }

  async function callOne(m: Member): Promise<Done> {
    setLines([]); setSecs(0); since.current = 0; setCurrent(null); setPhase('ringing');
    if (st.stt !== 'off' && canRecord()) warmMic();          // mikrofon gudok paytida ochiladi — salomlashuvni ham boʻlish mumkin
    const stopTone = ringTone();
    await wait(RING_MS, abort.current);
    stopTone();
    if (abort.current.stop) return { member: m, survey: null };
    let c: Call;
    try {
      c = await post<Call>(`/api/care/screening/calls/${m.id}`, { lang: st.lang });
    } catch (e) { return { member: m, survey: null, error: errorText(e) }; }
    setCurrent(c.survey);
    sid.current = c.survey.id;
    setPrep(c.voice_prep ?? null);
    let pending = c.open ? nextAnswer() : null;
    await play(c.said);
    while (pending && c.open && !abort.current.stop) {
      const a = await pending;
      pending = null;
      const url = `/api/care/screening/calls/s/${c.survey.id}`;
      setPhase('thinking');
      try {
        if (a.kind === 'hangup') {
          c = await post<Call>(`${url}/hangup`);
          push({ who: 'bot', text: t('call.hungUp') });
          break;
        }
        if (a.kind === 'audio') {
          c = await sendAudio<Call>(`${url}/audio`, a.blob);
          const h = [...c.survey.log].reverse().find(x => x.kind === 'answer' || x.kind === 'talk' || x.kind === 'consent');
          push({ who: 'me', text: h?.heard ?? '…', ...logNote(c.survey) });
        } else {
          c = await sayText<Call>(`${url}/answer`, a.text, a.kind, a.kind === 'voice' ? a.conf : null);
          push({ who: 'me', text: a.text, ...logNote(c.survey) });
        }
      } catch (e) { push({ who: 'bot', text: errorText(e), bad: true }); break; }
      setCurrent(c.survey);
      pending = c.open ? nextAnswer() : null;
      await play(c.said);
    }
    if (pending) micStop.current();
    releaseMic();
    setPhase('ended');
    void qc.invalidateQueries({ queryKey: ['surveys', who] });
    return { member: m, survey: c.survey };
  }

  async function run(from: number) {
    abort.current = { stop: false };
    for (let i = from; i < group.members.length; i++) {
      setIdx(i);
      const d = await callOne(group.members[i]!);
      setDone(x => [...x.filter(y => y.member.id !== d.member.id), d]);
      if (abort.current.stop || i === group.members.length - 1) break;
      for (let k = st.pause; k > 0 && !abort.current.stop; k--) { setLeft(k); await wait(TICK_MS, abort.current); }
      setLeft(null);
      if (abort.current.stop) break;
    }
    setPhase('idle');
    setIdx(i => i);
  }

  useEffect(() => { void run(0); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function hangup() {
    stopSpeaking();
    if (resolver.current) resolver.current({ kind: 'hangup' });
  }
  function stopAll() {
    abort.current.stop = true;
    hangup();
  }
  function quit() {
    stopAll();
    ref.current?.close();
    close();
  }
  function sendTyped() {
    if (!typed.trim() || !resolver.current) return;
    resolver.current({ kind: 'text', text: typed.trim() });
    setTyped('');
  }

  const mm = `${String(Math.floor(secs / 60)).padStart(2, '0')}:${String(secs % 60).padStart(2, '0')}`;
  const finished = phase === 'idle' && done.length > 0;
  const status = phase === 'ringing' ? t('call.ringing') : phase === 'speaking' ? t('call.speaking') : phase === 'listening' ? t('call.listening')
    : phase === 'thinking' ? t('call.thinking') : phase === 'ended' ? t('call.ended') : t('call.finished');
  const tail = [...lines].reverse().find(l => l.who === 'bot');
  const v = st.tts === 'browser' ? voiceName(lang.current) : null;

  return (
    <dialog ref={ref} className="call-dlg" aria-label={t('call.dialog', { g: loc(group.title) })} onCancel={e => { e.preventDefault(); quit(); }} data-call-dialog={group.key} data-phase={phase}>
      <div className="call-dlg__head">
        <div className="stack stack--tight">
          <h2 className="dash-h2">{t('call.dialog', { g: loc(group.title) })}</h2>
          <span className="muted small">{t('call.progress', { i: Math.min(idx + 1, group.count), n: group.count })}{v ? ` · ${t('call.voice', { v })}` : ''}</span>
        </div>
        <Btn level="text" icon="close" onClick={quit}>{t('call.close')}</Btn>
      </div>
      <div className="call-dlg__body">
        <div className="phone" data-phase={phase}>
          <div className="phone__notch" aria-hidden="true" />
          <div className="phone__screen">
            <span className="muted small">{t('call.robot')}</span>
            <div className="phone__avatar-wrap">
              {(phase === 'ringing' || phase === 'speaking' || phase === 'listening') && <span className="phone__pulse" aria-hidden="true" />}
              <span className="phone__avatar" aria-hidden="true">{member ? initials(member.full_name) : ''}</span>
            </div>
            <span className="phone__name">{member?.full_name}</span>
            <span className="muted small">{member?.age != null ? t('call.age', { n: member.age }) : ''}</span>
            <span className="phone__status" role="status" data-call-status>{status}{phase !== 'ringing' && phase !== 'idle' ? ` · ${mm}` : ''}</span>
            {tail && phase !== 'ringing' && <p className="phone__line small">{tail.text}</p>}
            {phase === 'listening' && <p className="phone__heard small">{partial || (micOk ? t('call.speakNow') : t('call.typeNow'))}</p>}
            <div className="phone__keys">
              <button type="button" className="phone__key phone__key--mic" aria-label={t('call.micAgain')} disabled={phase !== 'listening' || !micOk} onClick={startMic}><Icon name="mic" /></button>
              <button type="button" className="phone__key phone__key--end" aria-label={t('call.hangup')} disabled={phase === 'idle' || phase === 'ended'} onClick={hangup} data-hangup><Icon name="hangup" /></button>
            </div>
          </div>
        </div>
        <div className="stack call-dlg__side">
          {voiceErr !== null && st.tts !== 'browser' && <div data-voice-fallback><Note kind="danger" title={t('call.voiceFallback')} text={voiceErr || t('call.voiceFallbackNoReason')} /></div>}
          {prep && <Note kind="warn" title={t('call.prepPending', { n: prep.pending })}
            text={prep.eta_s ? t('voice.prep.eta', { min: Math.max(1, Math.round(prep.eta_s / 60)) }) : undefined} />}
          <ol ref={logRef} className="plain-list stack stack--tight call-log" aria-live="polite" data-call-log>
            {lines.map((l, i) => (
              <li key={i} className={`call-log__line call-log__line--${l.who}`} data-who={l.who}>
                <span className="small muted">{l.who === 'bot' ? t('call.robot') : t('call.me')}</span>
                <span>{l.text}</span>
                {l.note && <span className={l.bad ? 'small call-log__note--bad' : 'small muted'} data-note>{l.note}</span>}
              </li>))}
          </ol>
          {micErr && phase === 'listening' && <p className="small muted">{t('call.notHeard')}</p>}
          <form className="row" onSubmit={e => { e.preventDefault(); sendTyped(); }}>
            <input className="input" aria-label={t('call.typeLabel')} placeholder={t('call.typeLabel')} value={typed} onChange={e => setTyped(e.target.value)} disabled={phase !== 'listening' && phase !== 'speaking'} data-call-input />
            <Btn submit level="secondary" icon="right">{t('call.send')}</Btn>
          </form>
          {!micOk && <p className="small muted">{t(st.stt === 'off' ? 'call.noStt' : 'call.noMic')}</p>}
          {current && phase === 'ended' && <CallResult s={current} />}
          {left != null && <p className="small" role="status">{t('call.nextIn', { n: left })}</p>}
          <div className="row">
            {!finished && <Btn level="secondary" icon="close" onClick={stopAll}>{t('call.stopAll')}</Btn>}
            {finished && done.length < group.count && <Btn level="primary" icon="phone" onClick={() => void run(done.length)}>{t('call.resume')}</Btn>}
          </div>
          {done.length > 0 && <Summary done={done} />}
        </div>
      </div>
    </dialog>
  );
}

function CallResult({ s }: { s: Survey }) {
  const rs = Object.entries(s.result).filter(([, r]) => r.level);
  return (
    <div className="stack stack--tight" data-call-result>
      {s.alarm && <Note kind="danger" title={t('survey.alarm')} />}
      {rs.map(([code, r]) => (
        <p key={code} className="small"><Status kind={LEVEL_K[r.level!]}>{r.calc['score'] != null ? t('survey.score', { n: r.calc['score'] }) : t('survey.result')}</Status>{' '}
          {r.text && loc(r.text)}{r.preliminary && <span className="muted"> — {t('survey.preliminary')}</span>}</p>))}
      {!rs.length && <p className="small muted">{t('call.noResult')}</p>}
    </div>
  );
}

function Summary({ done }: { done: Done[] }) {
  return (
    <div className="stack stack--tight" data-call-summary>
      <h3>{t('call.summary')}</h3>
      <ul className="plain-list stack stack--tight small">
        {done.map(d => (
          <li key={d.member.id} className="row row--between">
            <span>{d.member.full_name}</span>
            <span className="row">
              {d.survey?.alarm && <Status kind="danger">{t('survey.alarm')}</Status>}
              {d.error ? <Status kind="danger">{d.error}</Status>
                : <Status kind={d.survey?.state === 'done' ? 'ok' : 'warn'}>{d.survey ? t(d.survey.state === 'done' ? 'survey.state.done' : d.survey.state === 'declined' ? 'survey.state.declined' : 'survey.state.abandoned') : t('call.notCalled')}</Status>}
              {d.survey && <span className="muted">{t('survey.answered', { n: d.survey.answered })}</span>}
            </span>
          </li>))}
      </ul>
    </div>
  );
}
