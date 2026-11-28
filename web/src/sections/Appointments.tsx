import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { loc, t } from '../i18n';
import { errorText, get, post } from '../lib/api';
import { fmtDate } from '../lib/format';
import { useFlip } from '../lib/motion';
import type { Account, Assignment, Workplace } from '../lib/types';
import { Btn, Confirm, Empty, ErrorNote, Field, Note, Skeleton, Status } from '../ui/kit';
import { useToast } from '../ui/toast';
import { TempPassword, useTree } from './shared';

/* Tayinlashlar (rahbar, TZ 5.5): kadrlar xizmati taklif qiladi, rahbar tasdiqlaydi; rad etish — sabab bilan.
   Tasdiqlangach xodimning hisob yozuvi yoqiladi — shu yerda login koʻrinadi va vaqtinchalik parol beriladi. */

type Approved = { id: string; name: string; post: string; account: Account | null };

function Request({ a, nodeName, primary, onApproved }: { a: Assignment; nodeName: string; primary: boolean; onApproved: (x: Approved) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState('');
  const refresh = () => qc.invalidateQueries({ queryKey: ['staff'] });
  const approve = useMutation({
    mutationFn: () => post<{ id: string; status: string; account: Account | null }>(`/api/staff/assignments/${a.id}/approve`),
    onSuccess: async r => { onApproved({ id: a.id, name: a.person.full_name, post: loc(a.position.title), account: r.account }); toast(t('staff.req.toast')); await refresh(); },
  });
  const reject = useMutation({
    mutationFn: () => post(`/api/staff/assignments/${a.id}/reject`, { reason: reason.trim() }),
    onSuccess: async () => { toast(t('staff.req.rejected')); await refresh(); },
  });
  const error = approve.error ?? reject.error;
  return (
    <div className="card stack" data-key={a.id} data-request={a.person.full_name}>
      <div className="row row--between"><h2>{t('staff.req.title')}</h2><Status kind="info">{t('staff.req.state')}</Status></div>
      <dl className="kv">
        <dt>{t('staff.req.post')}</dt><dd>{loc(a.position.title)}</dd>
        <dt>{t('staff.req.person')}</dt><dd>{a.person.full_name}</dd>
        <dt>{t('staff.req.spec')}</dt><dd>{a.person.specialty || '—'}</dd>
        <dt>{t('staff.req.node')}</dt><dd>{nodeName}</dd>
        <dt>{t('asg.start')}</dt><dd>{fmtDate(a.start_date)}</dd>
      </dl>
      {error ? <Note kind="danger" title={errorText(error)} /> : null}
      {rejecting
        ? <>
            <div className="enter"><Field id={`rej-${a.id}`} label={t('staff.req.reason')} value={reason} onChange={setReason} autoFocus /></div>
            <div className="row row--top">
              <Btn level="danger" busy={reject.isPending} why={reason.trim() ? [] : [t('staff.req.reason')]} onClick={() => reject.mutate()}>{t('staff.req.rejectGo')}</Btn>
              <Btn level="text" onClick={() => setRejecting(false)}>{t('common.back')}</Btn>
            </div>
          </>
        : <div className="row">
            <Btn level={primary ? 'primary' : 'secondary'} id={primary ? 'primary' : undefined} icon="check" busy={approve.isPending} onClick={() => approve.mutate()}>{t('staff.req.approve')}</Btn>
            <Btn level="danger" onClick={() => setRejecting(true)}>{t('staff.req.reject')}</Btn>
          </div>}
    </div>
  );
}

function EndRequest({ a, nodeName }: { a: Assignment; nodeName: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const approve = useMutation({
    mutationFn: () => post(`/api/staff/assignments/${a.id}/approve-end`),
    onSuccess: async () => { toast(t('staff.end.toast')); await qc.invalidateQueries({ queryKey: ['staff'] }); },
  });
  return (
    <div className="card stack" data-key={a.id} data-end-request={a.person.full_name}>
      <div className="row row--between"><h2>{t('staff.end.title')}</h2><Status kind="warn">{t('staff.req.state')}</Status></div>
      <dl className="kv">
        <dt>{t('staff.req.person')}</dt><dd>{a.person.full_name}</dd>
        <dt>{t('staff.req.post')}</dt><dd>{loc(a.position.title)}</dd>
        <dt>{t('staff.req.node')}</dt><dd>{nodeName}</dd>
        <dt>{t('asg.end')}</dt><dd>{fmtDate(a.end_date)}</dd>
        <dt>{t('asg.endReason')}</dt><dd>{a.end_reason || '—'}</dd>
      </dl>
      {approve.isError && <Note kind="danger" title={errorText(approve.error)} />}
      {/* Tugatish tasdiqlansa hisob yozuvi oʻchadi — qaytarib boʻlmaydi, shuning uchun joyida tasdiqlash. */}
      <Confirm label={t('staff.end.approve')} question={t('staff.end.question', { name: a.person.full_name })} yes={t('staff.end.yes')} busy={approve.isPending} onYes={() => approve.mutate()} />
    </div>
  );
}

export function Appointments(_: { wp: Workplace }) {
  const tree = useTree();
  const proposed = useQuery({ queryKey: ['staff', 'assignments', 'proposed'], queryFn: () => get<Assignment[]>('/api/staff/assignments?status=proposed') });
  const ending = useQuery({ queryKey: ['staff', 'assignments', 'end_proposed'], queryFn: () => get<Assignment[]>('/api/staff/assignments?status=end_proposed') });
  const [done, setDone] = useState<Approved[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const items = [...(proposed.data ?? []), ...(ending.data ?? [])];
  useFlip(box, items.map(a => a.id).join('|'));
  const nodeName = (id: string) => tree.data?.find(n => n.id === id)?.name ?? '';

  const title = <h1>{t('screen.appointments')}</h1>;
  if (proposed.isPending || ending.isPending) return <>{title}<Skeleton rows={3} /></>;
  const error = proposed.error ?? ending.error;
  if (error) return <>{title}<ErrorNote error={error} retry={() => { void proposed.refetch(); void ending.refetch(); }} /></>;

  return (
    <>{title}
      {done.map(d => (
        <div className="stack stack--tight" key={d.id} data-approved={d.name}>
          <Note kind="ok" title={t('staff.req.okTitle', { name: d.name })} text={d.account ? t('staff.req.okText', { login: d.account.login }) : t('officials.noAccount')} />
          {d.account && <TempPassword accountId={d.account.id} login={d.account.login} />}
        </div>
      ))}
      {!items.length && <Empty icon="users" title={t('appt.empty.title')} text={t('appt.empty.text')} />}
      <div className="stack" ref={box}>
        {(proposed.data ?? []).map((a, i) => <Request key={a.id} a={a} nodeName={nodeName(a.position.node_id)} primary={i === 0} onApproved={x => setDone(list => [x, ...list])} />)}
        {(ending.data ?? []).map(a => <EndRequest key={a.id} a={a} nodeName={nodeName(a.position.node_id)} />)}
      </div>
    </>
  );
}
