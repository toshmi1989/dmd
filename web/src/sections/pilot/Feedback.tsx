import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDate } from '../../lib/format';
import type { PilotMe } from '../../lib/pilot';
import type { Workplace } from '../../lib/types';
import { Btn, Field, Note, Select } from '../../ui/kit';

/* Pilot: ish oʻrnidagi tezkor aloqa — izoh qoldirish tugmasi, haftalik soʻrov va tahrirni muzlatish haqida eslatma (ТЗ 14.2). */

export function usePilotMe() {
  return useQuery({ queryKey: ['pilot', 'me'], queryFn: () => get<PilotMe>('/api/pilot/me'), retry: false, refetchInterval: 300_000 });
}

export function RemarkForm({ wp, where, done }: { wp: Workplace | undefined; where: string; done: () => void }) {
  const [kind, setKind] = useState('bug');
  const [severity, setSeverity] = useState('minor');
  const [text, setText] = useState('');
  const [loss, setLoss] = useState(false);
  const send = useMutation({ mutationFn: () => post('/api/pilot/remarks', { kind, severity, text, where, role_code: wp?.role ?? null, node_id: wp?.node?.id ?? null, data_loss: loss }), onSuccess: done });
  return (
    <section className="card stack stack--tight" id="remark-form" aria-label={t('pilot.remark')}>
      <Select id="rm-kind" label={t('pilot.kind')} value={kind} onChange={setKind} options={[{ v: 'bug', l: t('pilot.kind.bug') }, { v: 'wish', l: t('pilot.kind.wish') }, { v: 'question', l: t('pilot.kind.question') }]} />
      <Select id="rm-sev" label={t('pilot.severity')} value={severity} onChange={setSeverity} options={[{ v: 'minor', l: t('pilot.severity.minor') }, { v: 'major', l: t('pilot.severity.major') }, { v: 'critical', l: t('pilot.severity.critical') }]} />
      <Field id="rm-text" label={t('pilot.text')} value={text} onChange={setText} />
      <label className="row" htmlFor="rm-loss"><input type="checkbox" id="rm-loss" checked={loss} onChange={e => setLoss(e.target.checked)} /><span>{t('pilot.loss')}</span></label>
      {send.isError && <Note kind="danger" title={errorText(send.error)} />}
      <div className="row"><Btn level="primary" id="rm-send" icon="check" busy={send.isPending} why={text.trim().length >= 5 ? [] : [t('pilot.text')]} whyLead={t('common.because')} onClick={() => send.mutate()}>{t('pilot.send')}</Btn></div>
    </section>
  );
}

export function RemarkButton({ wp, where }: { wp: Workplace | undefined; where: string }) {
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <div className="stack stack--tight">
      <Btn level="text" icon="alert" id="remark-open" onClick={() => { setOpen(!open); setSent(false); }}>{t('pilot.remark')}</Btn>
      {open && !sent && <RemarkForm wp={wp} where={where} done={() => setSent(true)} />}
      {sent && <p role="status" className="small" id="remark-sent">{t('pilot.sent')}</p>}
    </div>
  );
}

export function PilotBanners({ wp }: { wp: Workplace | undefined }) {
  const qc = useQueryClient();
  const me = usePilotMe();
  const [score, setScore] = useState('');
  const [comment, setComment] = useState('');
  const answer = useMutation({ mutationFn: () => post('/api/pilot/survey', { score: Number(score), comment, node_id: wp?.node?.id ?? null }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['pilot', 'me'] }) });
  if (!me.data) return null;
  return (
    <>
      {me.data.freeze_until && <Note kind="info" title={t('pilot.freeze', { date: fmtDate(me.data.freeze_until) })} />}
      {me.data.survey_due && (
        <section className="card stack stack--tight" id="survey" aria-label={t('pilot.survey')}>
          <p className="strong">{t('pilot.survey')}</p>
          <Select id="sv-score" label={t('pilot.survey.score')} value={score} onChange={setScore} options={[{ v: '', l: '—' }, ...[1, 2, 3, 4, 5].map(n => ({ v: String(n), l: String(n) }))]} />
          <Field id="sv-comment" label={t('pilot.survey.comment')} value={comment} onChange={setComment} />
          {answer.isError && <Note kind="danger" title={errorText(answer.error)} />}
          <div className="row"><Btn level="secondary" id="sv-send" icon="check" busy={answer.isPending} why={score ? [] : [t('pilot.survey.score')]} whyLead={t('common.because')} onClick={() => answer.mutate()}>{t('pilot.send')}</Btn></div>
        </section>)}
    </>
  );
}
