import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Target } from '../../lib/network';
import { Btn, Field, Note, Select } from '../../ui/kit';

/* Imzolangan tashrifdan boshqa muassasaga yoʻllash: maslahat yoki shifoxonaga yotqizish. Bemorning kartasidan paket serverda yigʻiladi. */
export function ReferBox({ visitId }: { visitId: string }) {
  const visit = useQuery({ queryKey: ['visit', visitId, 'patient'], queryFn: () => get<{ patient: { id: string; node_id: string } }>(`/api/visits/${visitId}`) });
  const targets = useQuery({ queryKey: ['net', 'targets'], queryFn: () => get<Target[]>('/api/network/targets'), staleTime: 300_000 });
  const [kind, setKind] = useState('consult');
  const [to, setTo] = useState('');
  const [reason, setReason] = useState('');
  const [urgent, setUrgent] = useState(false);
  const send = useMutation({ mutationFn: () => post('/api/network/referrals', { kind, patient_id: visit.data!.patient.id, to_node_id: to, reason, urgent }) });
  if (!visit.data) return null;
  const options = (targets.data ?? []).filter(x => x.id !== visit.data.patient.node_id);
  return (
    <section className="card stack stack--tight" id="refer" aria-label={t('net.send')}>
      <p className="strong">{t('net.send')}</p>
      {send.isSuccess ? <p role="status" id="refer-sent" className="small">{t('net.sent')}</p> : <>
        <Select id="rf-kind" label={t('net.kind')} value={kind} onChange={setKind} options={[{ v: 'consult', l: t('net.kind.consult') }, { v: 'hosp', l: t('net.kind.hosp') }]} />
        <Select id="rf-to" label={t('net.to')} value={to} onChange={setTo} options={[{ v: '', l: '—' }, ...options.map(o => ({ v: o.id, l: o.name }))]} />
        <Field id="rf-reason" label={t('net.reason')} value={reason} onChange={setReason} />
        <label className="row" htmlFor="rf-urgent"><input type="checkbox" id="rf-urgent" checked={urgent} onChange={e => setUrgent(e.target.checked)} /><span>{t('net.urgent')}</span></label>
        {send.isError && <Note kind="danger" title={errorText(send.error)} />}
        <div className="row"><Btn level="secondary" id="rf-send" icon="right" busy={send.isPending} why={[!to && t('net.to'), !reason.trim() && t('net.reason')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => send.mutate()}>{t('net.send.do')}</Btn></div></>}
    </section>
  );
}
