import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { locAny, t, type Key } from '../../i18n';
import { ApiError, errorText, get, post } from '../../lib/api';
import { fmtDateTime, fmtInt } from '../../lib/format';
import { PH_POLL_SECONDS, type PhCatalogItem, type PhMove, type PhReimb, type PhReq, type PhRx, type PhStock } from '../../lib/pharmacy';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Field, Note, Select, Seg, Skeleton, Status, Tag } from '../../ui/kit';

/* Dorixona: retsept boʻyicha berish (qisman ham), partiyalar boʻyicha qoldiq (avval muddati yaqini — FEFO), arizalar, jurnal va reimbursatsiya. */

const RX_STATE: Record<string, Key> = { issued: 'ph.rx.state.issued', partial: 'ph.rx.state.partial', dispensed: 'ph.rx.state.dispensed' };
const REQ_STATE: Record<string, Key> = { sent: 'req.state.sent', approved: 'req.state.approved', rejected: 'req.state.rejected', issued: 'req.state.issued' };
const MOVE: Record<string, Key> = { receipt: 'ph.move.receipt', rx: 'ph.move.rx', issue: 'ph.move.issue', writeoff: 'ph.move.writeoff' };

export function PhRxScreen({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['ph', 'rx'], queryFn: () => get<PhRx[]>('/api/pharmacy/rx'), refetchInterval: PH_POLL_SECONDS * 1000 });
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const give = useMutation({ mutationFn: (r: PhRx) => post<PhRx>(`/api/pharmacy/rx/${r.id}/dispense`, r.allergy ? { allergy_reason: reasons[r.id] ?? '' } : undefined), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['ph'] }); } });
  return (
    <>
      <h1>{t('screen.phRx')}</h1>
      <section className="stack" id="ph-rx">
        {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
          : !list.data.length ? <Empty icon="doc" title={t('ph.rx.empty.title')} text={t('ph.rx.empty.text')} />
          : <ul className="plain-list card card--list">
              {list.data.map(r => (
                <li key={r.id} className="list-row" data-rx={r.drug} data-patient={r.patient.full_name} data-state={r.state}>
                  <span className="grow stack stack--tight">
                    <span className="row"><span className="strong">{r.patient.full_name}</span><Status kind={r.state === 'partial' ? 'warn' : 'info'}>{t(RX_STATE[r.state] ?? 'ph.rx.state.issued')}</Status>
                      {r.reimb && <Tag kind="ok" icon="check">{t('ph.reimb')}</Tag>}{!r.in_catalog && <Tag kind="warn" icon="alert">{t('ph.notCatalog')}</Tag>}</span>
                    <span className="small" lang="la">{r.line}</span>
                    {r.allergy && <span className="stack stack--tight" data-allergy={r.allergy}><Tag kind="danger" icon="alert">{t('ph.allergy', { a: r.allergy })}</Tag><Field id={`al-${r.id}`} label={t('ph.allergy.reason')} value={reasons[r.id] ?? ''} onChange={v => setReasons({ ...reasons, [r.id]: v })} /></span>}
                    <span className="small muted">{t('ph.packs', { given: r.packs_given, need: r.packs_needed })} · {t('ph.avail', { n: r.available })}</span>
                  </span>
                  <Btn level="primary" icon="check" busy={give.isPending} why={[...(r.available > 0 ? [] : [t('ph.avail', { n: 0 })]), ...(r.allergy && (reasons[r.id] ?? '').trim().length < 5 ? [t('ph.allergy.reason')] : [])]} whyLead={t('common.because')} onClick={() => give.mutate(r)}>{t('ph.dispense')}</Btn>
                </li>
              ))}
            </ul>}
        {give.isError && <Note kind="danger" title={errorText(give.error)} />}
      </section>
    </>
  );
}

export function PhStockScreen({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const stock = useQuery({ queryKey: ['ph', 'stock'], queryFn: () => get<PhStock[]>('/api/pharmacy/stock') });
  const [filter, setFilter] = useState('all');
  const [drug, setDrug] = useState('');
  const [qty, setQty] = useState('');
  const [exp, setExp] = useState('');
  const [msg, setMsg] = useState('');
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['ph'] }); };
  const receive = useMutation({ mutationFn: () => post<{ batch: string }>('/api/pharmacy/receive', { drug, qty: Number(qty), expiry: exp }), onSuccess: r => { setMsg(t('ph.received', { batch: r.batch })); setQty(''); setExp(''); refresh(); } });
  const off = useMutation({ mutationFn: () => post<{ batches: number }>('/api/pharmacy/writeoff'), onSuccess: r => { setMsg(t('ph.writtenOff', { n: r.batches })); refresh(); } });
  const rows = (stock.data ?? []).filter(s => filter === 'all' ? true : filter === 'min' ? s.below_min : filter === 'expired' ? s.expired > 0 : s.soon > 0);
  const why = [!drug && t('req.pickDrug'), !(Number(qty) > 0) && t('ph.receive.qty'), !exp && t('ph.receive.exp')].filter((x): x is string => !!x);
  return (
    <>
      <h1>{t('screen.phStock')}</h1>
      <div className="cols">
        <section className="stack" aria-label={t('screen.phStock')}>
          <Seg name="ph-filter" label={t('screen.phStock')} value={filter} onChange={setFilter} options={[{ v: 'all', l: t('ph.stock.all') }, { v: 'min', l: t('ph.stock.min') }, { v: 'expired', l: t('ph.stock.expired') }, { v: 'soon', l: t('ph.stock.soon') }]} />
          {stock.isPending ? <Skeleton rows={4} /> : stock.isError ? <ErrorNote error={stock.error} retry={() => void stock.refetch()} />
            : <div className="scroll-x"><table className="table" id="ph-stock"><thead><tr><th>{t('ph.col.drug')}</th><th>{t('ph.col.qty')}</th><th>{t('ph.col.min')}</th><th>{t('ph.col.batches')}</th></tr></thead>
                <tbody>{rows.map(s => (
                  <tr key={s.drug} data-drug={s.drug} data-expired={s.expired > 0 ? '' : undefined}>
                    <td>{locAny(s.title)} <span className="small muted">{locAny(s.pack)}</span></td>
                    <td><span className="strong">{fmtInt(s.qty)}</span>{s.below_min && <> <Tag kind="warn" icon="alert">{t('ph.below')}</Tag></>}</td>
                    <td className="muted">{s.min}</td>
                    <td className="small">{s.batches.map(b => <span key={b.id} className="row"><span className="mono">{b.batch}</span> {b.qty} · {b.expiry}{b.expired && <Status kind="danger">{t('ph.stock.expired')}</Status>}</span>)}</td>
                  </tr>
                ))}</tbody></table></div>}
        </section>
        <section className="stack">
          <div className="card stack">
            <h2>{t('ph.receive')}</h2>
            <Select id="ph-drug" label={t('ph.col.drug')} value={drug} onChange={setDrug} options={[{ v: '', l: '—' }, ...(stock.data ?? []).map(s => ({ v: s.drug, l: locAny(s.title) }))]} />
            <Field id="ph-qty" label={t('ph.receive.qty')} value={qty} onChange={setQty} inputMode="numeric" />
            <Field id="ph-exp" type="date" label={t('ph.receive.exp')} value={exp} onChange={setExp} />
            {receive.isError && <Note kind="danger" title={errorText(receive.error)} />}
            <div className="row"><Btn level="primary" id="primary" icon="plus" busy={receive.isPending} why={why} whyLead={t('common.because')} onClick={() => receive.mutate()}>{t('ph.receive.do')}</Btn></div>
          </div>
          <div className="card stack stack--tight">
            <Btn level="secondary" icon="close" busy={off.isPending} onClick={() => off.mutate()}>{t('ph.writeoff')}</Btn>
            {msg && <p className="small" role="status" data-msg>{msg}</p>}
          </div>
        </section>
      </div>
    </>
  );
}

function ReqList({ role }: { role: 'pharmacy' | 'head' | 'nurse' }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['req', role], queryFn: () => get<PhReq[]>('/api/requisitions'), refetchInterval: PH_POLL_SECONDS * 1000 });
  const act = useMutation({ mutationFn: ({ id, what }: { id: string; what: string }) => post<PhReq>(`/api/requisitions/${id}/${what}`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['req'] }); void qc.invalidateQueries({ queryKey: ['ph'] }); } });
  const short = act.error instanceof ApiError ? (act.error.details?.['short'] as { drug: string; need: number; have: number }[] | undefined) : undefined;
  return (
    <section className="stack" id="requisitions">
      {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <p className="muted">{t('req.empty')}</p>
        : <ul className="plain-list card card--list">
            {list.data.map(r => (
              <li key={r.id} className="list-row" data-req={r.id} data-state={r.state} data-cabinet={r.cabinet}>
                <span className="grow stack stack--tight">
                  <span className="row"><span className="strong">{r.cabinet}</span><Status kind={r.state === 'issued' ? 'ok' : r.state === 'rejected' ? 'danger' : 'info'}>{t(REQ_STATE[r.state] ?? 'req.state.sent')}</Status></span>
                  <span className="small muted">{r.items.map(i => `${locAny(i.title)} × ${i.qty}`).join(', ')}{r.note ? ` · ${r.note}` : ''} · {fmtDateTime(r.created_at)}</span>
                </span>
                {role === 'head' && r.state === 'sent' && <span className="row"><Btn level="primary" icon="check" onClick={() => act.mutate({ id: r.id, what: 'approve' })}>{t('req.approve')}</Btn><Btn level="text" onClick={() => act.mutate({ id: r.id, what: 'reject' })}>{t('req.reject')}</Btn></span>}
                {role === 'pharmacy' && r.state === 'approved' && <Btn level="primary" icon="check" busy={act.isPending} onClick={() => act.mutate({ id: r.id, what: 'issue' })}>{t('req.issue')}</Btn>}
              </li>
            ))}
          </ul>}
      {act.isError && <Note kind="danger" title={errorText(act.error)} text={short ? t('req.short', { list: short.map(s => `${s.drug} ${s.have}/${s.need}`).join(', ') }) : undefined} />}
    </section>
  );
}

export function PhReqsScreen({ wp }: { wp: Workplace }) { void wp; return <><h1>{t('screen.phReqs')}</h1><ReqList role="pharmacy" /></>; }
export function HnReqsScreen({ wp }: { wp: Workplace }) { void wp; return <><h1>{t('screen.hnReqs')}</h1><ReqList role="head" /></>; }

/** Kabinet hamshirasi: oʻz arizasini beradi — bosh hamshira tasdiqlaydi, dorixona beradi. */
export function RequestsScreen({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const cat = useQuery({ queryKey: ['ph', 'catalog'], queryFn: () => get<PhCatalogItem[]>('/api/pharmacy/catalog'), staleTime: Infinity });
  const [cabinet, setCabinet] = useState('');
  const [rows, setRows] = useState<{ drug: string; qty: string }[]>([{ drug: '', qty: '' }]);
  const [note, setNote] = useState('');
  const send = useMutation({
    mutationFn: () => post<PhReq>('/api/requisitions', { cabinet, items: rows.filter(r => r.drug && Number(r.qty) > 0).map(r => ({ drug: r.drug, qty: Number(r.qty) })), note }),
    onSuccess: () => { setRows([{ drug: '', qty: '' }]); setNote(''); void qc.invalidateQueries({ queryKey: ['req'] }); },
  });
  const set = (i: number, patch: Partial<{ drug: string; qty: string }>) => setRows(rs => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const why = [!cabinet.trim() && t('req.cabinet'), !rows.some(r => r.drug && Number(r.qty) > 0) && t('req.item')].filter((x): x is string => !!x);
  return (
    <>
      <h1>{t('screen.requests')}</h1>
      <div className="cols">
        <section className="stack"><h2>{t('req.mine')}</h2><ReqList role="nurse" /></section>
        <section className="card stack" aria-label={t('req.title')}>
          <h2>{t('req.title')}</h2>
          <Field id="req-cabinet" label={t('req.cabinet')} value={cabinet} onChange={setCabinet} />
          {rows.map((r, i) => (
            <div key={i} className="row" data-req-row={i}>
              <Select id={`req-drug-${i}`} label={t('req.item')} value={r.drug} onChange={v => set(i, { drug: v })} options={[{ v: '', l: '—' }, ...(cat.data ?? []).map(c => ({ v: c.code, l: locAny(c.title) }))]} />
              <Field id={`req-qty-${i}`} label={t('req.qty')} value={r.qty} onChange={v => set(i, { qty: v })} inputMode="numeric" />
            </div>
          ))}
          <div className="row"><Btn level="text" icon="plus" onClick={() => setRows(rs => [...rs, { drug: '', qty: '' }])}>{t('req.add')}</Btn></div>
          <Field id="req-note" label={t('req.note')} value={note} onChange={setNote} />
          {send.isError && <Note kind="danger" title={errorText(send.error)} />}
          {send.isSuccess && <p className="small" role="status">{t('req.sent')}</p>}
          <div className="row"><Btn level="primary" id="primary" icon="check" busy={send.isPending} why={why} whyLead={t('common.because')} onClick={() => send.mutate()}>{t('req.send')}</Btn></div>
        </section>
      </div>
    </>
  );
}

export function PhMovesScreen({ wp }: { wp: Workplace }) {
  void wp;
  const month = new Date().toISOString().slice(0, 7);
  const moves = useQuery({ queryKey: ['ph', 'moves'], queryFn: () => get<PhMove[]>('/api/pharmacy/moves') });
  const rep = useQuery({ queryKey: ['ph', 'reimb', month], queryFn: () => get<PhReimb>(`/api/pharmacy/reimbursement?month=${month}`) });
  return (
    <>
      <h1>{t('screen.phMoves')}</h1>
      <div className="cols">
        <section className="stack" aria-labelledby="h-moves">
          <h2 id="h-moves">{t('ph.moves')}</h2>
          {moves.isPending ? <Skeleton rows={4} /> : moves.isError ? <ErrorNote error={moves.error} retry={() => void moves.refetch()} />
            : <ul className="plain-list card card--list" id="ph-moves">{moves.data.map(m => (
                <li key={m.id} className="list-row" data-kind={m.kind}><span className="small muted">{fmtDateTime(m.at)}</span><span className="grow">{t(MOVE[m.kind] ?? 'ph.move.rx')} · {m.drug} · <span className="mono">{m.batch}</span></span>
                  <span className="strong">{m.qty > 0 ? `+${m.qty}` : m.qty}</span>{m.reimb && <Tag kind="ok" icon="check">{t('ph.reimb')}</Tag>}</li>))}</ul>}
        </section>
        <section className="card stack stack--tight" id="ph-reimb">
          <h2>{t('ph.reimb.title', { month })}</h2>
          {!rep.data || !rep.data.by_drug.length ? <p className="muted">{t('ph.reimb.none')}</p>
            : <><dl className="kv"><div className="kv__pair"><dt>{t('ph.reimb.sum')}</dt><dd>{fmtInt(rep.data.sum)}</dd></div><div className="kv__pair"><dt>{t('ph.reimb.rx')}</dt><dd>{rep.data.prescriptions}</dd></div><div className="kv__pair"><dt>{t('ph.reimb.packs')}</dt><dd>{rep.data.packs}</dd></div></dl>
                <ul className="plain-list">{rep.data.by_drug.map(d => <li key={d.drug} className="list-row"><span className="grow">{d.title ? locAny(d.title) : d.drug}</span><span>{d.packs}</span><span className="strong">{fmtInt(d.sum)}</span></li>)}</ul></>}
        </section>
      </div>
    </>
  );
}
