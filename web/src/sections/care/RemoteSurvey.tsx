import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t, type Key } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Text } from '../../lib/forms';
import { fmtDate } from '../../lib/format';
import { Btn, Note, Status, Tag } from '../../ui/kit';

/* Masofaviy skrining, 4-qadam — Telegram orqali ovozli yordamchi (TZ 7.3, sinov).
   Bot qoʻngʻiroq qila olmaydi (Bot API da qoʻngʻiroq yoʻq): savolni ovozli va matnli xabar bilan yuboradi, bemor tugma, matn yoki ovoz bilan javob beradi.
   Hamshira: ulash havolasini beradi → soʻrovni boshlaydi → suhbatni oʻqiydi. Javoblar — bemor soʻzi: yuzma-yuz tashrifda tasdiqlanadi. */

type Link = { code: string; link: string | null; command: string; bot: string | null; telegram: boolean };
type Result = { level: 'ok' | 'warn' | 'bad' | null; text: Text | null; calc: Record<string, number>; preliminary: boolean; missing: string[] };
type Survey = {
  id: string; patient_id: string; via: 'sim_call' | 'tg_voice' | 'cabinet'; state: 'consent' | 'active' | 'done' | 'declined' | 'abandoned'; lang: string; forms: string[]; answered: number;
  skipped: { form: string; field: string; why: string }[]; alarm: boolean; result: Record<string, Result>; created_at: string; updated_at: string;
  full_name?: string; age?: number;
};
type LogRow = { at: string; ai?: boolean; intent?: string; note?: string; kind: 'hello' | 'consent' | 'ask' | 'answer' | 'done' | 'talk'; text?: string; voice?: boolean; field?: string; via?: string; heard?: string | null; value?: unknown; label?: string | null; conf?: number; alarm?: boolean };
type Full = Survey & { answers: Record<string, Record<string, unknown>>; log: LogRow[] };

/** Bemorning javob emas, boshqa gapi (kim? nega? takrorlang, keyinroq…) — robot tayyor ibora bilan javob bergan. */
export const talkLabel = (i?: string): string => ({ repeat: t('talk.repeat'), who: t('talk.who'), why: t('talk.why'), how_long: t('talk.how_long'),
  later: t('talk.later'), stop: t('talk.stop'), human: t('talk.human') } as Record<string, string>)[i ?? ''] ?? t('talk.question');

const STATE_KIND = { consent: 'info', active: 'info', done: 'ok', declined: 'warn', abandoned: 'warn' } as const;
const LEVEL_KIND = { ok: 'ok', warn: 'warn', bad: 'danger' } as const;
const STATE_K = { consent: 'survey.state.consent', active: 'survey.state.active', done: 'survey.state.done', declined: 'survey.state.declined', abandoned: 'survey.state.abandoned' } as const;
const VIA_ICON = { sim_call: 'phone', tg_voice: 'message', cabinet: 'user' } as const;
const VIA_TAG: Record<'sim_call' | 'tg_voice' | 'cabinet', Key> = { sim_call: 'survey.via.call', tg_voice: 'survey.via.tg', cabinet: 'survey.via.cabinet' };
const VIA_K: Record<string, Key> = { form: 'survey.via.form', button: 'survey.via.button', text: 'survey.via.text', voice: 'survey.via.voice' };

/** Roʻyxatdagi odam uchun: Telegram havolasi va soʻrovni boshlash. */
export function RemoteActions({ patientId, who }: { patientId: string; who: string }) {
  const qc = useQueryClient();
  const [link, setLink] = useState<Link | null>(null);
  const mk = useMutation({ mutationFn: () => post<Link>(`/api/care/screening/remote/${patientId}/tg-link`), onSuccess: setLink });
  const go = useMutation({
    mutationFn: () => post<Survey>(`/api/care/screening/remote/${patientId}/survey`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['surveys', who] }),
  });
  return (
    <div className="stack stack--tight" data-remote-actions={patientId}>
      <span className="row">
        <Btn level="text" icon="link" busy={mk.isPending} onClick={() => mk.mutate()}>{t('survey.link')}</Btn>
        <Btn level="text" icon="message" busy={go.isPending} onClick={() => go.mutate()}>{t('survey.start')}</Btn>
      </span>
      {link && (
        <p className="small" data-tg-link>
          {link.link ? <a href={link.link} target="_blank" rel="noreferrer">{link.link}</a> : <span className="mono">{link.command}</span>}
          <span className="muted"> · {t(link.telegram ? 'survey.linkHint' : 'survey.noBot')}</span>
        </p>)}
      {go.isSuccess && <p className="small" role="status">{t('survey.sent')}</p>}
      {(mk.isError || go.isError) && <Note kind="danger" title={errorText((mk.error ?? go.error)!)} />}
    </div>
  );
}

/** Soʻrovlar roʻyxati: holat, natija, xavotir; bosilsa — suhbat toʻliq. */
export function SurveyList({ who }: { who: string }) {
  const q = useQuery({ queryKey: ['surveys', who], queryFn: () => get<Survey[]>(`/api/care/screening/surveys?who=${who}`), refetchInterval: 15_000 });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <section className="dash-card" id="surveys" aria-label={t('survey.title')}>
      <div className="dash-card__head"><h2 className="dash-h2">{t('survey.title')}</h2></div>
      <p className="muted small">{t('survey.lead')}</p>
      {!q.data?.length ? <p className="muted small">{t('survey.none')}</p> : (
        <ul className="plain-list stack stack--tight">
          {q.data.map(s => (
            <li key={s.id} data-survey={s.id} data-state={s.state} className="stack stack--tight">
              <button type="button" className="survey-row" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}>
                <span>
                  <Tag icon={VIA_ICON[s.via]}>{t(VIA_TAG[s.via])}</Tag>{' '}
                  <span className="strong">{s.full_name}</span> <span className="muted small">· {fmtDate(s.created_at)} · {t('survey.answered', { n: s.answered })}</span>
                </span>
                <span className="row">
                  {s.alarm && <Status kind="danger">{t('survey.alarm')}</Status>}
                  <Status kind={STATE_KIND[s.state]}>{t(STATE_K[s.state])}</Status>
                </span>
              </button>
              {Object.entries(s.result).map(([code, r]) => r.level && (
                <p key={code} className="small" data-survey-result={code}>
                  <Status kind={LEVEL_KIND[r.level]}>{r.calc.score != null ? t('survey.score', { n: r.calc.score }) : t('survey.result')}</Status>{' '}
                  {r.text && loc(r.text)}{r.preliminary && <span className="muted"> — {t('survey.preliminary')}</span>}
                </p>))}
              {open === s.id && <Transcript id={s.id} />}
            </li>))}
        </ul>)}
    </section>
  );
}

function Transcript({ id }: { id: string }) {
  const q = useQuery({ queryKey: ['survey', id], queryFn: () => get<Full>(`/api/care/screening/surveys/${id}`) });
  if (!q.data) return <p className="muted small">…</p>;
  const s = q.data;
  return (
    <div className="stack stack--tight" data-transcript={id}>
      {s.skipped.length > 0 && <Note kind="info" title={t('survey.skipped', { n: s.skipped.length })} text={s.skipped.map(x => x.field).join(', ')} />}
      <ol className="plain-list stack stack--tight small">
        {s.log.map((r, i) => (
          <li key={i} data-log={r.kind}>
            {r.kind === 'ask' || r.kind === 'hello'
              ? <span><Tag kind="info">{t('survey.bot')}</Tag> {r.text}{r.voice && <span className="muted"> · {t('survey.voiced')}</span>}</span>
              : r.kind === 'answer'
                ? <span><Tag>{t(VIA_K[r.via ?? 'text'] ?? 'survey.via.text')}</Tag>{' '}
                  {r.heard != null && <span>«{r.heard}» → </span>}
                  <span className="strong">{r.value == null ? t('survey.notUnderstood') : r.value === '__unknown__' ? t('survey.dontKnow') : (r.label ?? String(r.value))}</span>
                  {r.conf != null && r.via !== 'button' && <span className="muted"> · {Math.round(r.conf * 100)} %</span>}
                  {r.ai && <>{' '}<Tag kind="info">{t('survey.byAi')}</Tag></>}</span>
                : r.kind === 'talk'
                  ? <span data-talk={r.intent}><Tag kind={r.intent === 'question' || r.intent === 'human' ? 'warn' : undefined}>{talkLabel(r.intent)}</Tag>{' '}
                    {r.heard != null && <span>«{r.heard}»</span>}{r.note && <span className="strong"> — {r.note}</span>}
                    {r.ai && <>{' '}<Tag kind="info">{t('survey.byAi')}</Tag></>}</span>
                : r.kind === 'consent' ? <span className="muted">{t('survey.consent')}: {String(r.value)}</span>
                  : <span className="muted">{t('survey.finished')}</span>}
          </li>))}
      </ol>
    </div>
  );
}
