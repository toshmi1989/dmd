import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { t } from '../i18n';
import { errorText, get, post, put } from '../lib/api';
import { speak, speakService, viaServer, voiceName, type Mode } from '../lib/voice';
import { Btn, ErrorNote, Field, Note, Seg, Select, Skeleton, Status } from '../ui/kit';
import { useToast } from '../ui/toast';
import { VoiceRecordings } from './VoiceRecordings';

/* Administrator: ovozli yordamchi va Telegram boti sozlamalari (TZ 7.3, 4-qadam). Ilgari — server muhitida (DMD_TG_*, DMD_STT_*, DMD_TTS_*);
   endi — bazada, shu ekrandan. Kalitlar (bot tokeni, webhook kaliti, nutq xizmati kaliti) qayta koʻrsatilmaydi: faqat oxirgi 4 belgisi. */

type Tg = { token: string; token_set: boolean; token_mask: string; bot_name: string; polling: boolean; webhook_secret: string; webhook_secret_set: boolean; webhook_secret_mask: string; voice: boolean; cabinet_url: string };
type Speech = { tts: Mode; stt: Mode; stt_url: string; stt_field: string; stt_lang_field: string; stt_text_key: string; stt_conf_key: string;
  tts_url: string; tts_text_field: string; tts_lang_field: string; tts_audio_key: string; auth: string; auth_set: boolean; auth_mask: string;
  tts_engine: string; stt_engine: string; hints: boolean;
  el_key: string; el_key_set: boolean; el_key_mask: string; el_voice: string; el_tts_model: string; el_stt_model: string; el_base: string;
  el_live: boolean; el_live_model: string; el_live_silence: number };
type Engine = { id: string; kind: 'tts' | 'stt' | 'both'; title: string; gpu: 'no' | 'preferred' | 'required'; usable: boolean; langs: string[]; prepare?: boolean };
type PrepStatus = { ok: boolean; error?: string; pending?: number; done?: number; failed?: number; eta_s?: number | null; current?: string };
type PrepOut = PrepStatus & { phrases?: number; total?: number; ready?: number; queued?: number };
type Engines = { ok: boolean; error?: string; device?: string; cuda?: boolean; default?: { tts?: Record<string, string>; stt?: Record<string, string> }; engines: Engine[] };
type Assistant = { lang: 'uz' | 'ru'; threshold: number; tries: number; pause: number; idle_hours: number };
type Ai = { enabled: boolean; api_key: string; api_key_set: boolean; api_key_mask: string; model: string };
type Settings = { telegram: Tg; speech: Speech; assistant: Assistant; ai: Ai; source: 'db' | 'env'; status: { telegram: boolean; telegram_link: boolean; polling: boolean; tts: Mode; stt: Mode } };

const MODES = (): { v: Mode; l: string }[] => [{ v: 'browser', l: t('voice.mode.browser') }, { v: 'http', l: t('voice.mode.http') }, { v: 'elevenlabs', l: t('voice.mode.elevenlabs') }, { v: 'off', l: t('voice.mode.off') }];
const modeName = (m: Mode): string => t(m === 'http' ? 'voice.mode.http' : m === 'elevenlabs' ? 'voice.mode.elevenlabs' : m === 'browser' ? 'voice.mode.browser' : 'voice.mode.off');
const num = /^\d*[.,]?\d*$/;

/* Ovoz xizmati modellari: nomi va izohi — shu yerda (xizmat matnlari ruscha), mavjudligi — xizmatdan. */
const engName = (e: Engine): string => ({ mms: t('voice.eng.mms'), mms_female: t('voice.eng.mmsFemale'), chatterbox: t('voice.eng.chatterbox'), vosk: t('voice.eng.vosk'), nemo: t('voice.eng.nemo'), cosyvoice: t('voice.eng.cosyvoice'), dummy: t('voice.eng.dummy') } as Record<string, string>)[e.id] ?? e.title;
const tgProblem = (p: string, bot: string): string => ({
  no_token: t('voice.tgCheck.no_token'), bad_token: t('voice.tgCheck.bad_token'), unreachable: t('voice.tgCheck.unreachable'),
  name_mismatch: t('voice.tgCheck.name_mismatch', { bot }), nothing_receives: t('voice.tgCheck.nothing_receives'),
  webhook_error: t('voice.tgCheck.webhook_error'), no_cabinet: t('voice.tgCheck.no_cabinet'), poll_failing: t('voice.tgCheck.poll_failing'), poll_starting: t('voice.tgCheck.poll_starting'),
} as Record<string, string>)[p] ?? p;
const aiProblem = (e: string): string => ({ no_key: t('voice.ai.err.no_key'), bad_key: t('voice.ai.err.bad_key'), bad_model: t('voice.ai.err.bad_model'),
  unreachable: t('voice.ai.err.unreachable'), no_answer: t('voice.ai.err.no_answer') } as Record<string, string>)[e] ?? (e ? t('voice.ai.err.other', { e }) : t('voice.ai.err.wrong'));
const engWhy = (e: Engine, cuda: boolean): string => (e.gpu === 'required' && !cuda ? t('voice.eng.needGpu') : t('voice.eng.notInstalled'));

function EnginePick({ kind, value, onChange, cat, id }: { kind: 'tts' | 'stt'; value: string; onChange: (v: string) => void; cat: Engines; id: string }) {
  const list = cat.engines.filter(e => e.kind === kind || e.kind === 'both');
  const def = cat.default?.[kind]?.uz ?? '';
  const opts = [{ v: '', l: t('voice.eng.default', { m: def }) },
    ...list.map(e => ({ v: e.id, l: e.usable ? `${engName(e)}${e.gpu === 'preferred' && !cat.cuda ? ` · ${t('voice.eng.slowCpu')}` : ''}` : `${engName(e)} · ${engWhy(e, !!cat.cuda)}` }))];
  const cur = list.find(e => e.id === value);
  if (value && !cur) opts.push({ v: value, l: value });
  return (
    <div className="stack stack--tight">
      <Select label={t(kind === 'tts' ? 'voice.eng.tts' : 'voice.eng.stt')} value={value} onChange={onChange} options={opts} id={id} />
      {cur && !cur.usable && <Note kind="warn" title={engWhy(cur, !!cat.cuda)} />}
      {cur?.id === 'mms' && <span className="small muted">{t('voice.eng.mmsLicence')}</span>}
      {cur?.prepare && <span className="small muted">{t('voice.prep.hint')}</span>}
    </div>
  );
}

export function VoiceSettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ['voice-settings'], queryFn: () => get<Settings>('/api/care/voice/settings') });
  const [d, setD] = useState<Settings | null>(null);
  const [clear, setClear] = useState<string[]>([]);
  useEffect(() => { if (q.data) { setD(q.data); setClear([]); } }, [q.data]);
  const save = useMutation({
    mutationFn: (x: Settings) => put<Settings>('/api/care/voice/settings', {
      telegram: { token: x.telegram.token, bot_name: x.telegram.bot_name, polling: x.telegram.polling, webhook_secret: x.telegram.webhook_secret, voice: x.telegram.voice, cabinet_url: x.telegram.cabinet_url },
      speech: { ...x.speech }, assistant: { ...x.assistant }, ai: { enabled: x.ai.enabled, api_key: x.ai.api_key, model: x.ai.model }, clear,
    }),
    onSuccess: r => { qc.setQueryData(['voice-settings'], r); void qc.invalidateQueries({ queryKey: ['voice-status'] }); void qc.invalidateQueries({ queryKey: ['voice-engines'] }); toast(t('voice.saved')); },
  });
  const savedHttp = !!q.data && ((q.data.speech.tts === 'http' && !!q.data.speech.tts_url) || (q.data.speech.stt === 'http' && !!q.data.speech.stt_url));
  const savedServer = !!q.data && (q.data.status.tts !== 'off' && viaServer(q.data.status.tts) || q.data.status.stt !== 'off' && viaServer(q.data.status.stt));
  const eng = useQuery({ queryKey: ['voice-engines'], queryFn: () => get<Engines>('/api/care/voice/engines'), enabled: savedHttp, staleTime: 0 });
  type Check = { tts: { ok: boolean; ms: number; bytes?: number; error?: string } | null; stt: { ok: boolean; ms: number; text?: string; conf?: number | null; error?: string } | null };
  const check = useMutation({ mutationFn: () => post<Check>('/api/care/voice/check', {}) });
  const prep = useMutation({ mutationFn: () => post<PrepOut>('/api/care/voice/prepare', {}), onSuccess: () => void qc.invalidateQueries({ queryKey: ['voice-prepare'] }) });
  const prepSt = useQuery({ queryKey: ['voice-prepare'], queryFn: () => get<PrepStatus>('/api/care/voice/prepare'), enabled: savedHttp,
    refetchInterval: r => ((r.state.data?.pending ?? 0) > 0 ? 5000 : false) });
  type TgCheck = { ok: boolean; problems: string[]; username?: string; error?: string; webhook?: { url: string; pending: number; error: string }; poll?: { ok: boolean; error: string; updates: number } };
  type AiCheck = { ok: boolean; error?: string; enabled?: boolean; got?: { result: string; value: string; confidence: string } };
  const aiCheck = useMutation({ mutationFn: () => post<AiCheck>('/api/care/voice/ai-check', {}) });
  const tgCheck = useMutation({ mutationFn: () => post<TgCheck>('/api/care/voice/tg-check', {}) });
  const test = useMutation({ mutationFn: () => (viaServer(q.data?.status.tts) ? speakService(t('voice.testText'), d?.assistant.lang ?? 'uz')
    : speak(t('voice.testText'), d?.assistant.lang ?? 'uz', d?.speech.tts ?? 'browser')) });

  if (q.isPending) return <><h1>{t('screen.voice')}</h1><Skeleton rows={6} /></>;
  if (q.isError || !d) return <><h1>{t('screen.voice')}</h1><ErrorNote error={q.error} retry={() => void q.refetch()} /></>;
  const tg = (p: Partial<Tg>) => setD({ ...d, telegram: { ...d.telegram, ...p } });
  const sp = (p: Partial<Speech>) => setD({ ...d, speech: { ...d.speech, ...p } });
  const ai = (p: Partial<Ai>) => setD({ ...d, ai: { ...d.ai, ...p } });
  const as = (p: Partial<Assistant>) => setD({ ...d, assistant: { ...d.assistant, ...p } });
  const numOf = (v: string) => Number(v.replace(',', '.'));
  const secret = (key: string, set: boolean, mask: string) => (
    <span className="small muted row" data-secret={key}>
      {set && !clear.includes(key) ? t('voice.secretSet', { m: mask }) : t('voice.secretNone')}
      {set && !clear.includes(key) && <Btn level="text" icon="close" onClick={() => setClear([...clear, key])}>{t('voice.clear')}</Btn>}
    </span>);
  const st = q.data.status;
  const v = voiceName(d.assistant.lang);

  return (
    <div className="stack stack--loose" id="voice-settings">
      <div className="stack stack--tight">
        <h1>{t('screen.voice')}</h1>
        <p className="muted">{t('voice.lead')}</p>
        {q.data.source === 'env' && <Note kind="info" title={t('voice.src.env')} />}
        <p className="row small" data-voice-status>
          <Status kind={st.telegram ? 'ok' : 'warn'}>{t('voice.st.tg')}: {t(st.telegram ? 'voice.st.on' : 'voice.st.off')}</Status>
          <Status kind={st.tts === 'off' ? 'warn' : 'ok'}>{t('voice.tts')}: {modeName(st.tts)}</Status>
          <Status kind={st.stt === 'off' ? 'warn' : 'ok'}>{t('voice.stt')}: {modeName(st.stt)}</Status>
        </p>
      </div>

      <section className="card stack" aria-label={t('voice.sec.assistant')}>
        <h2>{t('voice.sec.assistant')}</h2>
        <div className="stack stack--tight"><span className="field__label">{t('voice.lang')}</span>
          <Seg name="v-lang" label={t('voice.lang')} value={d.assistant.lang} onChange={x => as({ lang: x as 'uz' | 'ru' })} options={[{ v: 'uz', l: 'Oʻzbekcha' }, { v: 'ru', l: 'Ruscha' }]} /></div>
        <Field label={t('voice.threshold')} hint={t('voice.thresholdHint')} inputMode="decimal" pattern={num} value={String(d.assistant.threshold)} onChange={x => as({ threshold: numOf(x) })} id="v-threshold" />
        <Field label={t('voice.tries')} hint={t('voice.triesHint')} inputMode="numeric" pattern={/^\d?$/} value={String(d.assistant.tries)} onChange={x => as({ tries: numOf(x) })} id="v-tries" />
        <Field label={t('voice.pause')} inputMode="numeric" pattern={/^\d{0,2}$/} value={String(d.assistant.pause)} onChange={x => as({ pause: numOf(x) })} id="v-pause" />
        <Field label={t('voice.idle')} inputMode="numeric" pattern={/^\d{0,3}$/} value={String(d.assistant.idle_hours)} onChange={x => as({ idle_hours: numOf(x) })} id="v-idle" />
      </section>

      <section className="card stack" aria-label={t('voice.sec.speech')}>
        <h2>{t('voice.sec.speech')}</h2>
        <div className="stack stack--tight"><span className="field__label">{t('voice.tts')}</span>
          <Seg name="v-tts" label={t('voice.tts')} value={d.speech.tts} onChange={x => sp({ tts: x as Mode })} options={MODES()} /></div>
        <div className="stack stack--tight"><span className="field__label">{t('voice.stt')}</span>
          <Seg name="v-stt" label={t('voice.stt')} value={d.speech.stt} onChange={x => sp({ stt: x as Mode })} options={MODES()} /></div>
        {(d.speech.tts === 'browser' || d.speech.stt === 'browser') && <Note kind="info" title={t('voice.browserNote')} text={v ? t('call.voice', { v }) : undefined} />}
        {d.speech.tts === 'http' && <>
          <Field label={t('voice.ttsUrl')} value={d.speech.tts_url} onChange={x => sp({ tts_url: x })} mono id="v-tts-url" />
          <div className="row">
            <Field label={t('voice.ttsText')} value={d.speech.tts_text_field} onChange={x => sp({ tts_text_field: x })} mono />
            <Field label={t('voice.ttsLang')} value={d.speech.tts_lang_field} onChange={x => sp({ tts_lang_field: x })} mono />
            <Field label={t('voice.ttsAudio')} value={d.speech.tts_audio_key} onChange={x => sp({ tts_audio_key: x })} mono />
          </div></>}
        {d.speech.stt === 'http' && <>
          <Field label={t('voice.sttUrl')} value={d.speech.stt_url} onChange={x => sp({ stt_url: x })} mono id="v-stt-url" />
          <div className="row">
            <Field label={t('voice.sttField')} value={d.speech.stt_field} onChange={x => sp({ stt_field: x })} mono />
            <Field label={t('voice.sttLang')} value={d.speech.stt_lang_field} onChange={x => sp({ stt_lang_field: x })} mono />
            <Field label={t('voice.sttText')} value={d.speech.stt_text_key} onChange={x => sp({ stt_text_key: x })} mono />
            <Field label={t('voice.sttConf')} value={d.speech.stt_conf_key} onChange={x => sp({ stt_conf_key: x })} mono />
          </div></>}
        {(d.speech.tts === 'elevenlabs' || d.speech.stt === 'elevenlabs') && <div className="stack" data-elevenlabs>
          <Note kind="warn" title={t('voice.el.privacy')} text={t('voice.el.privacyText')} />
          <Field label={t('voice.el.key')} type="password" value={d.speech.el_key} onChange={x => sp({ el_key: x })} mono id="v-el-key" />
          {secret('speech.el_key', d.speech.el_key_set, d.speech.el_key_mask)}
          {d.speech.tts === 'elevenlabs' && <Field label={t('voice.el.voice')} hint={t('voice.el.voiceHint')} value={d.speech.el_voice} onChange={x => sp({ el_voice: x })} mono id="v-el-voice" />}
          <div className="row">
            {d.speech.tts === 'elevenlabs' && <Field label={t('voice.el.ttsModel')} value={d.speech.el_tts_model} onChange={x => sp({ el_tts_model: x })} mono id="v-el-tts-model" />}
            {d.speech.stt === 'elevenlabs' && <Field label={t('voice.el.sttModel')} value={d.speech.el_stt_model} onChange={x => sp({ el_stt_model: x })} mono id="v-el-stt-model" />}
          </div>
          {d.speech.stt === 'elevenlabs' && <div className="stack stack--tight" data-el-live><span className="field__label">{t('voice.el.live')}</span>
            <Seg name="v-el-live" label={t('voice.el.live')} value={d.speech.el_live ? 'on' : 'off'} onChange={x => sp({ el_live: x === 'on' })}
              options={[{ v: 'on', l: t('voice.el.live.on') }, { v: 'off', l: t('voice.el.live.off') }]} />
            <span className="small muted">{t('voice.el.liveHint')}</span>
            {d.speech.el_live && <div className="row">
              <Field label={t('voice.el.liveModel')} value={d.speech.el_live_model} onChange={x => sp({ el_live_model: x })} mono id="v-el-live-model" />
              <Field label={t('voice.el.liveSilence')} inputMode="decimal" pattern={num} value={String(d.speech.el_live_silence)} onChange={x => sp({ el_live_silence: Number(x.replace(',', '.')) })} id="v-el-live-silence" />
            </div>}</div>}
          {d.speech.stt === 'elevenlabs' && <div className="stack stack--tight"><span className="field__label">{t('voice.eng.hints')}</span>
            <Seg name="v-el-hints" label={t('voice.eng.hints')} value={d.speech.hints ? 'on' : 'off'} onChange={x => sp({ hints: x === 'on' })}
              options={[{ v: 'on', l: t('voice.eng.hints.on') }, { v: 'off', l: t('voice.eng.hints.off') }]} />
            <span className="small muted">{t('voice.el.hintsCost')}</span></div>}
        </div>}
        {(d.speech.tts === 'http' || d.speech.stt === 'http') && <>
          <div className="stack stack--tight" data-engines>
            <h3>{t('voice.eng.title')}</h3>
            {!savedHttp ? <Note kind="info" title={t('voice.eng.saveFirst')} />
              : eng.isPending ? <Skeleton rows={2} />
              : eng.data?.ok ? <>
                <span className="small muted" data-engines-device>{t(eng.data.cuda ? 'voice.eng.gpu' : 'voice.eng.cpu')}</span>
                {d.speech.tts === 'http' && <EnginePick kind="tts" value={d.speech.tts_engine} onChange={x => sp({ tts_engine: x })} cat={eng.data} id="v-tts-engine" />}
                {d.speech.stt === 'http' && <EnginePick kind="stt" value={d.speech.stt_engine} onChange={x => sp({ stt_engine: x })} cat={eng.data} id="v-stt-engine" />}
              </> : <>
                <Note kind="warn" title={t('voice.eng.noList')} />
                <div className="row">
                  <Field label={t('voice.eng.tts')} value={d.speech.tts_engine} onChange={x => sp({ tts_engine: x })} mono id="v-tts-engine" />
                  <Field label={t('voice.eng.stt')} value={d.speech.stt_engine} onChange={x => sp({ stt_engine: x })} mono id="v-stt-engine" />
                </div></>}
            {savedHttp && <span><Btn level="text" icon="refresh" busy={eng.isFetching} onClick={() => void eng.refetch()}>{t('voice.eng.refresh')}</Btn></span>}
            {d.speech.stt === 'http' && <div className="stack stack--tight"><span className="field__label">{t('voice.eng.hints')}</span>
              <Seg name="v-hints" label={t('voice.eng.hints')} value={d.speech.hints ? 'on' : 'off'} onChange={x => sp({ hints: x === 'on' })}
                options={[{ v: 'on', l: t('voice.eng.hints.on') }, { v: 'off', l: t('voice.eng.hints.off') }]} /></div>}
          </div>
          <Field label={t('voice.auth')} type="password" value={d.speech.auth} onChange={x => sp({ auth: x })} mono id="v-auth" />
          {secret('speech.auth', d.speech.auth_set, d.speech.auth_mask)}</>}
        <span className="row">
          <Btn level="secondary" icon="message" busy={test.isPending} onClick={() => test.mutate()}>{t('voice.test')}</Btn>
          {savedServer && <Btn level="secondary" icon="check" busy={check.isPending} onClick={() => check.mutate()} id="voice-check">{t('voice.check')}</Btn>}
          {savedHttp && q.data?.speech.tts === 'http' && <Btn level="secondary" icon="message" busy={prep.isPending} onClick={() => prep.mutate()} id="voice-prepare">{t('voice.prep')}</Btn>}
        </span>
        {prep.isError && <Note kind="danger" title={errorText(prep.error)} />}
        {prep.data && (prep.data.ok
          ? <Note kind="ok" title={t('voice.prep.sent', { n: prep.data.phrases ?? 0, ready: prep.data.ready ?? 0, queued: prep.data.queued ?? 0 })} />
          : <Note kind="danger" title={t('voice.prep.err')} text={prep.data.error} />)}
        {prepSt.data?.ok && (prepSt.data.pending ?? 0) > 0 && <div data-voice-prepare>
          <Note kind="info" title={t('voice.prep.status', { pending: prepSt.data.pending ?? 0, done: prepSt.data.done ?? 0, failed: prepSt.data.failed ?? 0 })}
            text={prepSt.data.eta_s ? t('voice.prep.eta', { min: Math.max(1, Math.round(prepSt.data.eta_s / 60)) }) : undefined} /></div>}
        {prepSt.data?.ok && prep.data?.ok && prepSt.data.pending === 0 && <Note kind="ok" title={t('voice.prep.idle')} />}
        {test.isError && <Note kind="danger" title={t('voice.check.ttsBad')} text={t('voice.check.hint')} />}
        {check.isError && <Note kind="danger" title={errorText(check.error)} />}
        {check.data && <div className="stack stack--tight" data-voice-check>
          {check.data.tts && <Note kind={check.data.tts.ok ? 'ok' : 'danger'} title={check.data.tts.ok ? t('voice.check.ttsOk', { ms: check.data.tts.ms, kb: Math.round((check.data.tts.bytes ?? 0) / 1000) }) : t('voice.check.ttsBad')} text={check.data.tts.error || undefined} />}
          {check.data.stt && <Note kind={check.data.stt.ok ? 'ok' : 'danger'} title={check.data.stt.ok ? t('voice.check.sttOk', { ms: check.data.stt.ms, text: check.data.stt.text ?? '' }) : t('voice.check.sttBad')} text={check.data.stt.error || undefined} />}
          {!check.data.tts && <Note kind="warn" title={t('voice.check.noTts')} />}
        </div>}
      </section>

      <section className="card stack" aria-label={t('voice.sec.ai')}>
        <h2>{t('voice.sec.ai')}</h2>
        <p className="muted small">{t('voice.ai.lead')}</p>
        <div className="stack stack--tight"><span className="field__label">{t('voice.ai.use')}</span>
          <Seg name="v-ai" label={t('voice.ai.use')} value={d.ai.enabled ? 'on' : 'off'} onChange={x => ai({ enabled: x === 'on' })}
            options={[{ v: 'off', l: t('voice.ai.off') }, { v: 'on', l: t('voice.ai.on') }]} /></div>
        <Field label={t('voice.ai.key')} type="password" value={d.ai.api_key} onChange={x => ai({ api_key: x })} mono id="v-ai-key" />
        {secret('ai.api_key', d.ai.api_key_set, d.ai.api_key_mask)}
        <Field label={t('voice.ai.model')} hint={t('voice.ai.modelHint')} value={d.ai.model} onChange={x => ai({ model: x })} mono id="v-ai-model" />
        {d.ai.enabled && <Note kind="warn" title={t('voice.ai.privacy')} />}
        {q.data?.ai.api_key_set && <span><Btn level="secondary" icon="check" busy={aiCheck.isPending} onClick={() => aiCheck.mutate()} id="ai-check">{t('voice.ai.check')}</Btn></span>}
        {aiCheck.isError && <Note kind="danger" title={errorText(aiCheck.error)} />}
        {aiCheck.data && (aiCheck.data.ok
          ? <Note kind="ok" title={t('voice.ai.ok')} text={aiCheck.data.enabled ? undefined : t('voice.ai.okOff')} />
          : <Note kind="danger" title={aiProblem(aiCheck.data.error ?? '')} />)}
      </section>

      <section className="card stack" aria-label={t('voice.sec.tg')}>
        <h2>{t('voice.sec.tg')}</h2>
        <Field label={t('voice.token')} type="password" value={d.telegram.token} onChange={x => tg({ token: x })} mono id="v-token" />
        {secret('telegram.token', d.telegram.token_set, d.telegram.token_mask)}
        <Field label={t('voice.botName')} value={d.telegram.bot_name} onChange={x => tg({ bot_name: x })} mono id="v-bot" />
        <Field label={t('voice.cabinetUrl')} hint={t('voice.cabinetUrl.hint')} value={d.telegram.cabinet_url} onChange={x => tg({ cabinet_url: x })} mono id="v-cabinet" />
        {!d.telegram.cabinet_url && window.location.protocol === 'https:' && <span><Btn level="text" icon="link" onClick={() => tg({ cabinet_url: `${window.location.origin}/m` })} id="v-cabinet-fill">{t('voice.cabinetUrl.fill', { url: `${window.location.origin}/m` })}</Btn></span>}
        <div className="stack stack--tight"><span className="field__label">{t('voice.polling')}</span>
          <Seg name="v-poll" label={t('voice.polling')} value={d.telegram.polling ? 'on' : 'off'} onChange={x => tg({ polling: x === 'on' })}
            options={[{ v: 'on', l: t('voice.polling.on') }, { v: 'off', l: t('voice.polling.off') }]} /></div>
        <Field label={t('voice.webhook')} type="password" value={d.telegram.webhook_secret} onChange={x => tg({ webhook_secret: x })} mono id="v-webhook" />
        {secret('telegram.webhook_secret', d.telegram.webhook_secret_set, d.telegram.webhook_secret_mask)}
        <div className="stack stack--tight"><span className="field__label">{t('voice.tgVoice')}</span>
          <Seg name="v-tgvoice" label={t('voice.tgVoice')} value={d.telegram.voice ? 'on' : 'off'} onChange={x => tg({ voice: x === 'on' })}
            options={[{ v: 'off', l: t('voice.tgVoice.off') }, { v: 'on', l: t('voice.tgVoice.on') }]} /></div>
        {q.data?.telegram.token_set && <span><Btn level="secondary" icon="check" busy={tgCheck.isPending} onClick={() => tgCheck.mutate()} id="tg-check">{t('voice.tgCheck')}</Btn></span>}
        {tgCheck.isError && <Note kind="danger" title={errorText(tgCheck.error)} />}
        {tgCheck.data && <div className="stack stack--tight" data-tg-check>
          {tgCheck.data.ok && <Note kind="ok" title={t('voice.tgCheck.ok', { bot: tgCheck.data.username ?? '' })} />}
          {tgCheck.data.problems.map(p => <Note key={p} kind={p === 'poll_starting' || p === 'name_mismatch' || p === 'no_cabinet' ? 'warn' : 'danger'}
            title={tgProblem(p, tgCheck.data?.username ?? '')}
            text={p === 'poll_failing' ? tgCheck.data?.poll?.error : p === 'webhook_error' ? tgCheck.data?.webhook?.error : p === 'unreachable' || p === 'bad_token' ? tgCheck.data?.error : undefined} />)}
        </div>}
      </section>

      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      <span><Btn level="primary" icon="check" busy={save.isPending} onClick={() => save.mutate(d)} id="voice-save">{t('voice.save')}</Btn></span>
      <VoiceRecordings />
    </div>
  );
}
