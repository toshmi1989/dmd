import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { errorText, get, post } from '../lib/api';
import { fmtDate } from '../lib/format';
import type { Workplace } from '../lib/types';
import { Btn, Empty, ErrorNote, Field, Note, Skeleton, Status } from '../ui/kit';

/* Biriktirish arizalari (ТЗ, Д.1 п. 4–6): qabul qiluvchi poliklinika 3 ish kunida qaror qiladi; rad etish — faqat sababi bilan. */
type App = { id: string; patient: { id: string; full_name: string; age: number | null }; from: string; to: string; state: 'pending' | 'approved' | 'rejected'; reason: string; decision: string; due_at: string; overdue: boolean };

function Row({ a }: { a: App }) {
  const qc = useQueryClient();
  const [why, setWhy] = useState('');
  const decide = useMutation({ mutationFn: (approve: boolean) => post(`/api/patients/attachments/${a.id}/decide`, { approve, reason: why }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['attach'] }) });
  return (
    <article className="card stack stack--tight" data-attach={a.id} data-state={a.state}>
      <div className="row row--between"><span className="strong">{a.patient.full_name}{a.patient.age !== null ? `, ${a.patient.age}` : ''}</span><Status kind={a.overdue ? 'danger' : a.state === 'pending' ? 'info' : a.state === 'approved' ? 'ok' : 'warn'}>{t(a.state === 'pending' ? 'att.pending' : a.state === 'approved' ? 'att.approved' : 'att.rejected')}</Status></div>
      <p className="small muted">{a.from} → {a.to} · {t('att.due')}: {fmtDate(a.due_at)}{a.overdue ? ` · ${t('net.overdue')}` : ''}</p>
      {a.reason && <p className="small">{a.reason}</p>}
      {a.state === 'pending' ? <>
        <Field id={`att-${a.id}`} label={t('att.reason')} value={why} onChange={setWhy} />
        {decide.isError && <Note kind="danger" title={errorText(decide.error)} />}
        <div className="row"><Btn level="primary" icon="check" busy={decide.isPending} onClick={() => decide.mutate(true)}>{t('att.approve')}</Btn>
          <Btn level="secondary" busy={decide.isPending} why={why.trim().length >= 5 ? [] : [t('att.reason')]} whyLead={t('common.because')} onClick={() => decide.mutate(false)}>{t('att.reject')}</Btn></div></>
        : a.decision && <p className="small muted">{a.decision}</p>}
    </article>
  );
}

export function Attachments({ wp }: { wp: Workplace }) {
  void wp;
  const [state, setState] = useState('pending');
  const list = useQuery({ queryKey: ['attach', state], queryFn: () => get<App[]>(`/api/patients/attachments/queue?state=${state}`) });
  return (
    <>
      <h1>{t('screen.attachments')}</h1>
      <p className="muted">{t('att.lead')}</p>
      <div className="row"><Btn level={state === 'pending' ? 'primary' : 'secondary'} onClick={() => setState('pending')}>{t('att.pending')}</Btn><Btn level={state === 'approved' ? 'primary' : 'secondary'} onClick={() => setState('approved')}>{t('att.approved')}</Btn><Btn level={state === 'rejected' ? 'primary' : 'secondary'} onClick={() => setState('rejected')}>{t('att.rejected')}</Btn></div>
      {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <Empty icon="users" title={t('screen.attachments')} text={t('att.empty')} /> : list.data.map(a => <Row key={a.id} a={a} />)}
    </>
  );
}
