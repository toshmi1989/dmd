import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t, type Key } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { fmtDate, fmtDateTime } from '../../lib/format';
import type { NetCard, Referral, ReferralFull } from '../../lib/network';
import type { Workplace } from '../../lib/types';
import { Sheet, type Rendered } from '../print/Sheet';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Skeleton, Status, Tag } from '../../ui/kit';

/* Tarmoq: muassasalararo yoʻllanmalar — maslahat va shifoxonaga yotqizish (ТЗ, «Сеть»). Holatlar va ijrochilar marshrutdan (data) keladi. */

const STATE: Record<string, Key> = { sent: 'net.state.sent', accepted: 'net.state.accepted', declined: 'net.state.declined', concluded: 'net.state.concluded', admitted: 'net.state.admitted', discharged: 'net.state.discharged', closed: 'net.state.closed' };
const DO: Record<string, Key> = { accepted: 'net.do.accepted', declined: 'net.do.declined', concluded: 'net.do.concluded', admitted: 'net.do.admitted', discharged: 'net.do.discharged', closed: 'net.do.closed' };
const FIELD: Record<string, Key> = { 'decline.reason': 'net.f.decline', 'conclusion.text': 'net.f.conclusion', 'epicrisis.diagnosis': 'net.f.diagnosis', 'epicrisis.outcome': 'net.f.outcome' };
const OPTIONAL: Record<string, Key[]> = { concluded: ['net.f.recommendations'], discharged: ['net.f.treatment', 'net.f.recommendations'] };

function Detail({ id, wp, back }: { id: string; wp: Workplace; back: () => void }) {
  const qc = useQueryClient();
  const r = useQuery({ queryKey: ['net', 'one', id], queryFn: () => get<ReferralFull>(`/api/network/referrals/${id}`) });
  const [vals, setVals] = useState<Record<string, string>>({});
  const [card, setCard] = useState<NetCard | null>(null);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['net'] }); };
  const move = useMutation({ mutationFn: (to: string) => post(`/api/network/referrals/${id}/move`, { to, data: { ...vals, ...(vals['recommendations'] ? { 'conclusion.recommendations': vals['recommendations'], 'epicrisis.recommendations': vals['recommendations'] } : {}), ...(vals['treatment'] ? { 'epicrisis.treatment': vals['treatment'] } : {}) } }), onSuccess: () => { setVals({}); refresh(); } });
  const [sheet, setSheet] = useState<Rendered | null>(null);
  const printIt = useMutation({ mutationFn: (code: string) => get<Rendered>(`/api/network/referrals/${id}/print/${code}?lang=uz`), onSuccess: setSheet });
  const askCard = useMutation({ mutationFn: () => post<NetCard>(`/api/network/referrals/${id}/card`), onSuccess: setCard });
  if (r.isPending) return <Skeleton rows={5} />;
  if (r.isError) return <ErrorNote error={r.error} retry={() => void r.refetch()} />;
  const x = r.data;
  const mine = x.moves.filter(m => m.who.includes(wp.role));
  return (
    <div className="stack" data-referral={x.id} data-state={x.state}>
      <Btn level="text" icon="list" onClick={back}>{t('net.back')}</Btn>
      <div className="row row--between"><h2>{x.patient.full_name}</h2><Status kind={x.state === 'closed' ? 'ok' : x.overdue ? 'danger' : 'info'}>{t(STATE[x.state] ?? 'net.state.sent')}</Status></div>
      <p className="muted">{t(x.kind === 'consult' ? 'net.kind.consult' : 'net.kind.hosp')} · {x.from.name} → {x.to.name}{x.urgent ? ` · ${t('net.urgent')}` : ''}</p>
      <p>{x.reason}</p>
      {x.due_at && x.state !== 'closed' && <p className="small muted">{t('net.due')}: {fmtDateTime(x.due_at)}{x.overdue ? ` · ${t('net.overdue')}` : ''}</p>}
      <section className="card stack stack--tight" aria-label={t('net.package')}><p className="label-caps">{t('net.package')}</p>
        {x.package.visits.length === 0 ? <p className="muted small">{t('net.package.empty')}</p> : x.package.visits.map((v, i) => <p key={i} className="small">{fmtDate(v.date)} · {v.purpose ?? '—'} · {v.dx.map(d => `${d.code} ${loc(d.title)}`).join('; ') || '—'}</p>)}</section>
      {x.conclusion && <Note kind="ok" title={t('net.f.conclusion')}><p>{x.conclusion.text}</p>{x.conclusion.recommendations && <p className="small">{x.conclusion.recommendations}</p>}</Note>}
      {x.decline && <Note kind="warn" title={t('net.f.decline')}><p>{x.decline.reason}</p></Note>}
      {x.epicrisis && <Note kind="ok" title={t('net.epicrisis')}><p>{x.epicrisis.diagnosis} — {x.epicrisis.outcome}</p>{x.epicrisis.recommendations && <p className="small">{x.epicrisis.recommendations}</p>}</Note>}
      {(x.conclusion || x.epicrisis) && <div className="row no-print"><Btn level="secondary" icon="print" id="net-print" busy={printIt.isPending} onClick={() => printIt.mutate(`doc${'.'}net_${x.epicrisis ? 'epicrisis' : 'conclusion'}`)}>{t('net.print')}</Btn></div>}
      {sheet && <Sheet doc={sheet} onClose={() => setSheet(null)} />}
      <section className="stack stack--tight" aria-label={t('net.history')}><p className="label-caps">{t('net.history')}</p>
        <ol className="plain-list">{x.steps.map((s, i) => <li key={i} className="small" data-step={s.to}>{fmtDateTime(s.at)} · {t(STATE[s.to] ?? 'net.state.sent')}</li>)}</ol></section>
      {mine.length > 0 && <section className="card stack stack--tight" id="net-actions" aria-label={t('net.actions')}>
        {mine.map(m => (
          <div key={m.to} className="stack stack--tight" data-move={m.to}>
            {m.require.map(k => <Field key={k} id={`nf-${k}`} label={t(FIELD[k] ?? 'net.f.conclusion')} value={vals[k] ?? ''} onChange={v => setVals({ ...vals, [k]: v })} />)}
            {(OPTIONAL[m.to] ?? []).map(k => <Field key={k} id={`nf-${k}`} label={t(k)} value={vals[k === 'net.f.treatment' ? 'treatment' : 'recommendations'] ?? ''} onChange={v => setVals({ ...vals, [k === 'net.f.treatment' ? 'treatment' : 'recommendations']: v })} />)}
            <div className="row"><Btn level={m.to === 'declined' ? 'secondary' : 'primary'} id={`net-to-${m.to}`} busy={move.isPending} why={m.require.filter(k => !(vals[k] ?? '').trim()).map(k => t(FIELD[k] ?? 'net.f.conclusion'))} whyLead={t('common.because')} onClick={() => move.mutate(m.to)}>{t(DO[m.to] ?? 'net.do.closed')}</Btn></div>
          </div>))}
        {move.isError && <Note kind="danger" title={errorText(move.error)} />}
      </section>}
      {x.side === 'to' && ['accepted', 'admitted'].includes(x.state) && <section className="stack stack--tight"><div className="row"><Btn level="secondary" id="net-card" icon="doc" busy={askCard.isPending} onClick={() => askCard.mutate()}>{t('net.card')}</Btn></div>
        <p className="small muted">{t('net.card.hint')}</p>{askCard.isError && <Note kind="danger" title={errorText(askCard.error)} />}
        {card && <section className="card stack stack--tight" id="net-card-view" data-docs={card.documents.length}>{card.documents.length === 0 ? <p className="muted">{t('net.card.empty')}</p> : card.documents.map(d => <article key={d.id} className="stack stack--tight"><p className="strong">{fmtDateTime(d.signed_at)}</p>{d.text.map((s, i) => <p key={i} className="small"><span className="strong">{s.title}</span>: {s.lines.join('; ')}</p>)}</article>)}</section>}</section>}
    </div>
  );
}

function List({ box, onOpen }: { box: 'out' | 'in'; onOpen: (id: string) => void }) {
  const [state, setState] = useState('');
  const list = useQuery({ queryKey: ['net', 'list', box, state], queryFn: () => get<Referral[]>(`/api/network/referrals?box=${box}${state ? `&state=${state}` : ''}`) });
  return (
    <div className="stack" id={`net-${box}`}>
      <Seg name={`net-state-${box}`} label={t('net.state')} value={state} onChange={setState} options={[{ v: '', l: t('links.all') }, { v: 'sent', l: t('net.state.sent') }, { v: 'accepted', l: t('net.state.accepted') }, { v: 'closed', l: t('net.state.closed') }]} />
      {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <Empty icon="doc" title={t(box === 'in' ? 'net.in' : 'net.out')} text={t('net.empty')} />
        : <ul className="plain-list card card--list">{list.data.map(r => (
          <li key={r.id} className="list-row" data-ref={r.id} data-state={r.state}><span className="grow stack stack--tight"><span className="strong">{r.patient.full_name}</span><span className="small muted">{box === 'in' ? r.from.name : r.to.name} · {t(r.kind === 'consult' ? 'net.kind.consult' : 'net.kind.hosp')} · {r.reason.slice(0, 60)}</span></span>
            {r.urgent && <Tag kind="danger">{t('net.urgent')}</Tag>}{r.overdue && <Tag kind="warn">{t('net.overdue')}</Tag>}<Status kind={r.state === 'closed' ? 'ok' : 'info'}>{t(STATE[r.state] ?? 'net.state.sent')}</Status>
            <Btn level="secondary" icon="right" onClick={() => onOpen(r.id)}>{t('cn.open')}</Btn></li>))}</ul>}
    </div>
  );
}

export function NetworkScreen({ wp, box }: { wp: Workplace; box: 'out' | 'in' }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <>
      <h1>{t(box === 'in' ? 'net.in' : 'net.out')}</h1>
      <p className="muted">{t('net.lead')}</p>
      {open ? <Detail id={open} wp={wp} back={() => setOpen(null)} /> : <List box={box} onOpen={setOpen} />}
    </>
  );
}
