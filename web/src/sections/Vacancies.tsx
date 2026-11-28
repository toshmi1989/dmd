import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useRef, useState } from 'react';
import { loc, t, type Key } from '../i18n';
import { errorText, get, post } from '../lib/api';
import { fmtDate, fmtRate, today } from '../lib/format';
import { useFlip } from '../lib/motion';
import type { Assignment, AssignmentStatus, Position, StaffNode, Workplace } from '../lib/types';
import { Btn, Empty, ErrorNote, Field, Form, Note, Seg, Skeleton, Status } from '../ui/kit';
import { useToast } from '../ui/toast';
import { usePersons } from './Persons';
import { useTree } from './shared';

/* Boʻsh stavkalar va arizalar (kadrlar xizmati, TZ 5.5): xodimni boʻsh stavkaga taklif qilish — ariza rahbarga ketadi;
   ishdan boʻshatish ham shu yoʻl bilan: kadrlar taklif qiladi, rahbar tasdiqlaydi. */

export const STATUS_KEY: Record<AssignmentStatus, Key> = {
  proposed: 'asg.status.proposed', approved: 'asg.status.approved', rejected: 'asg.status.rejected', end_proposed: 'asg.status.end_proposed', ended: 'asg.status.ended',
};
export const STATUS_KIND: Record<AssignmentStatus, 'ok' | 'warn' | 'danger' | 'info'> = { proposed: 'info', approved: 'ok', rejected: 'danger', end_proposed: 'warn', ended: 'warn' };

function Propose({ position, nodeName, onDone }: { position: Position; nodeName: string; onDone: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [q, setQ] = useState('');
  const query = useDeferredValue(q.trim());
  const persons = usePersons(query);
  const [personId, setPersonId] = useState('');
  const [start, setStart] = useState(today());
  const person = persons.data?.find(p => p.id === personId);
  const propose = useMutation({
    mutationFn: () => post<{ id: string; status: string }>('/api/staff/assignments', { position_id: position.id, person_id: personId, start_date: start }),
    onSuccess: async () => { toast(t('vac.proposed', { name: person?.full_name ?? '' })); await qc.invalidateQueries({ queryKey: ['staff'] }); onDone(); },
  });
  const why = [!person && t('vac.person'), !start && t('asg.start')].filter((x): x is string => !!x);
  return (
    <Form onSubmit={() => { if (!why.length) propose.mutate(); }} className="card stack enter" label={t('vac.proposeTitle', { post: loc(position.title) })}>
      <div className="stack stack--tight"><h2>{t('vac.proposeTitle', { post: loc(position.title) })}</h2><p className="muted">{nodeName}</p></div>
      <Field id="vac-search" type="search" label={t('vac.person')} hint={t('vac.personHint')} value={q} onChange={setQ} autoFocus />
      {persons.isPending ? <Skeleton rows={1} />
        : persons.isError ? <ErrorNote error={persons.error} retry={() => void persons.refetch()} />
        : !persons.data.length ? <p className="muted small">{query ? t('person.notFound.text') : t('person.empty.text')}</p>
        : <Seg name="vac-person" label={t('vac.person')} value={personId} onChange={setPersonId}
            options={persons.data.slice(0, 12).map(p => ({ v: p.id, l: p.specialty ? `${p.full_name} · ${p.specialty}` : p.full_name }))} />}
      <div className="fields"><Field id="vac-start" type="date" label={t('asg.start')} value={start} onChange={setStart} /></div>
      {propose.isError && <Note kind="danger" title={errorText(propose.error)} />}
      <div className="row row--top">
        <Btn level="primary" id="primary" icon="check" submit busy={propose.isPending} why={why}>{t('vac.proposeGo')}</Btn>
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </Form>
  );
}

function EndForm({ a, onDone }: { a: Assignment; onDone: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [date, setDate] = useState(today());
  const [reason, setReason] = useState('');
  const end = useMutation({
    mutationFn: () => post(`/api/staff/assignments/${a.id}/end`, { end_date: date, reason: reason.trim() }),
    onSuccess: async () => { toast(t('vac.endProposed')); await qc.invalidateQueries({ queryKey: ['staff'] }); onDone(); },
  });
  const why = [!date && t('asg.end'), !reason.trim() && t('asg.endReason')].filter((x): x is string => !!x);
  return (
    <Form onSubmit={() => { if (!why.length) end.mutate(); }} className="stack enter" label={t('vac.endTitle')}>
      <div className="fields">
        <Field type="date" label={t('asg.end')} value={date} onChange={setDate} />
        <div className="grow"><Field label={t('asg.endReason')} value={reason} onChange={setReason} autoFocus /></div>
      </div>
      {end.isError && <Note kind="danger" title={errorText(end.error)} />}
      <div className="row row--top">
        <Btn level="secondary" submit busy={end.isPending} why={why}>{t('vac.endGo')}</Btn>
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </Form>
  );
}

export function Vacancies(_: { wp: Workplace }) {
  const tree = useTree();
  const nodes = (tree.data ?? []).filter(n => n.status === 'active');
  // Boʻsh stavkalarning umumiy roʻyxatini server bermaydi: har bir tugun shtati alohida soʻraladi.
  const staff = useQueries({ queries: nodes.map(n => ({ queryKey: ['staff', 'node', n.id], queryFn: () => get<StaffNode>(`/api/staff/nodes/${n.id}`) })) });
  const list = useQuery({ queryKey: ['staff', 'assignments', 'all'], queryFn: () => get<Assignment[]>('/api/staff/assignments') });
  const [open, setOpen] = useState<string | null>(null);
  const [ending, setEnding] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  useFlip(listRef, (list.data ?? []).map(a => `${a.id}:${a.status}`).join('|'));

  const nodeName = (id: string) => tree.data?.find(n => n.id === id)?.name ?? '';
  const loading = tree.isPending || staff.some(s => s.isPending);
  const failed = staff.find(s => s.isError);
  const free = staff.flatMap(s => (s.data ? s.data.positions.filter(p => p.free > 0).map(p => ({ node: s.data.node, p })) : []));
  const openRow = free.find(x => x.p.id === open);

  return (
    <><h1>{t('screen.vacancies')}</h1>
      <section className="stack" aria-label={t('vac.free')}>
        <h2>{t('vac.free')}</h2>
        {tree.isError ? <ErrorNote error={tree.error} retry={() => void tree.refetch()} />
          : loading ? <Skeleton rows={3} />
          : failed && !free.length ? <ErrorNote error={failed.error} />
          : !free.length ? <Empty icon="list" title={t('vac.empty.title')} text={t('vac.empty.text')} />
          : openRow ? <Propose key={openRow.p.id} position={openRow.p} nodeName={openRow.node.name} onDone={() => setOpen(null)} />
          : <div className="scroll-x"><table className="table" id="vacancies-table">
              <thead><tr><th>{t('vac.col.node')}</th><th>{t('staff.col.post')}</th><th>{t('staff.col.state')}</th><th /></tr></thead>
              <tbody>{free.map(({ node, p }) => (
                <tr key={p.id} data-post={p.post}>
                  <td>{node.name}</td><td>{loc(p.title)}</td>
                  <td><span className="slots"><Status kind="warn">{t('staff.free', { n: fmtRate(p.free) })}</Status>{p.proposed > 0 && <Status kind="info">{t('staff.cand', { n: fmtRate(p.proposed) })}</Status>}</span></td>
                  <td className="n"><Btn level="secondary" icon="plus" onClick={() => setOpen(p.id)}>{t('vac.propose')}</Btn></td>
                </tr>
              ))}</tbody>
            </table></div>}
      </section>

      <section className="stack" aria-label={t('vac.requests')}>
        <h2>{t('vac.requests')}</h2>
        {list.isPending ? <Skeleton rows={2} />
          : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
          : !list.data.length ? <Empty icon="doc" title={t('vac.noRequests.title')} text={t('vac.noRequests.text')} />
          : <div className="stack" ref={listRef}>{list.data.map(a => (
              <div className="card stack" key={a.id} data-key={a.id} data-request={a.person.full_name}>
                <div className="row row--between">
                  <h3>{a.person.full_name}</h3>
                  <Status kind={STATUS_KIND[a.status]}>{t(STATUS_KEY[a.status])}</Status>
                </div>
                <dl className="kv">
                  <dt>{t('staff.col.post')}</dt><dd>{loc(a.position.title)}</dd>
                  <dt>{t('vac.col.node')}</dt><dd>{nodeName(a.position.node_id)}</dd>
                  <dt>{t('asg.start')}</dt><dd>{fmtDate(a.start_date)}</dd>
                  {a.end_date && <><dt>{t('asg.end')}</dt><dd>{fmtDate(a.end_date)}</dd></>}
                  {a.status === 'rejected' && a.reason && <><dt>{t('asg.rejectReason')}</dt><dd>{a.reason}</dd></>}
                  {a.end_reason && <><dt>{t('asg.endReason')}</dt><dd>{a.end_reason}</dd></>}
                </dl>
                {a.status === 'approved' && (ending === a.id
                  ? <EndForm a={a} onDone={() => setEnding(null)} />
                  : <div className="row"><Btn level="text" onClick={() => setEnding(a.id)}>{t('vac.end')}</Btn></div>)}
              </div>
            ))}</div>}
      </section>
    </>
  );
}
