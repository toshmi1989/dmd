import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { loc, locAny, t, type Key } from '../../i18n';
import { errorText, get, post, put } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import { ORDER_POLL_SECONDS, type Flag, type LabParam, type LabValues, type OrderBrief, type OrderDetail } from '../../lib/orders';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Note, Skeleton, Status, Tag } from '../../ui/kit';

/* Laboratoriya stoli: navbat → buyurtma (idishlar, tayyorgarlik) → natijalarni kiritish (bayroqlar va hisoblangan qiymatlar serverdan) → tasdiqlash. */

const STATE: Record<OrderBrief['state'], Key> = { draft: 'fd.state.draft', ordered: 'lab.state.ordered', collected: 'lab.state.collected', resulted: 'lab.state.resulted', confirmed: 'lab.state.confirmed', reviewed: 'lab.state.reviewed' };
export const FLAG_TEXT: Record<Flag, Key> = { N: 'lab.flag.N', L: 'lab.flag.L', H: 'lab.flag.H', A: 'lab.flag.A' };
export const FLAG_MARK: Record<Flag, string> = { N: '', L: '↓', H: '↑', A: '!' };

export function refText(p: LabParam): string {
  if (p.ref_text) return locAny(p.ref_text);
  if (p.ref.sel) return p.ref.sel.filter(s => s.normal).map(s => locAny(s.title)).join(', ');
  const { lo, hi } = p.ref;
  const n = (x: number) => String(x).replace('.', ',');
  return lo !== undefined && hi !== undefined ? `${n(lo)}–${n(hi)}` : lo !== undefined ? `≥ ${n(lo)}` : hi !== undefined ? `≤ ${n(hi)}` : '';
}

export function FlagTag({ flag }: { flag: Flag | null }) {
  if (!flag) return null;
  return <Status kind={flag === 'N' ? 'ok' : 'warn'}>{FLAG_MARK[flag] ? `${FLAG_MARK[flag]} ` : ''}{t(FLAG_TEXT[flag])}</Status>;
}

const shown = (p: LabParam): string => (p.value === null || p.value === undefined ? '' : typeof p.value === 'number' ? String(p.value).replace('.', ',') : String(p.value));

/** Yoʻllanma konteksti: ijrochi nima uchun va kim uchun tekshirayotganini biladi (TZ, B.3, 40-qator). */
export function RefContextCard({ o }: { o: OrderBrief }) {
  const c = o.context;
  if (!c) return null;
  const v = c.vitals ?? {};
  const reason = c.reason?.text ? (typeof c.reason.text === 'string' ? c.reason.text : locAny(c.reason.text)) : t('ctx.doctor');
  const n = (x: number | null | undefined) => (x == null ? '' : String(x).replace('.', ','));
  const meas = [v.sys != null && v.dia != null ? `${t('ctx.bp')} ${v.sys}/${v.dia}` : '', v.hr != null ? `${t('ctx.hr')} ${v.hr}` : '', v.temp != null ? `${t('ctx.temp')} ${n(v.temp)}` : '', v.bmi != null ? `${t('ctx.bmi')} ${n(v.bmi)}` : ''].filter(Boolean).join(' · ');
  return (
    <section className="card stack stack--tight" aria-label={t('ctx.title')} data-ref-context>
      <p className="label-caps">{t('ctx.title')}</p>
      <dl className="kv">
        <div className="kv__pair"><dt>{t('ctx.reason')}</dt><dd>{reason}</dd></div>
        {c.booking && <div className="kv__pair" data-booking><dt>{t('ctx.booking')}</dt><dd>{`${c.booking.date} ${c.booking.time} · ${c.booking.room}`}</dd></div>}
        {c.purpose && <div className="kv__pair"><dt>{t('ctx.purpose')}</dt><dd>{c.purpose}</dd></div>}
        {c.diagnosis.length > 0 && <div className="kv__pair"><dt>{t('ctx.dx')}</dt><dd>{c.diagnosis.map(d => `${d.code} ${locAny(d.title)}`).join('; ')}</dd></div>}
        {c.complaints.length > 0 && <div className="kv__pair"><dt>{t('ctx.complaints')}</dt><dd>{c.complaints.map(x => locAny(x)).join(', ')}</dd></div>}
        {meas && <div className="kv__pair"><dt>{t('ctx.vitals')}</dt><dd>{meas}</dd></div>}
        {(o.prior_orders ?? []).length > 0 && <div className="kv__pair" data-prior-orders><dt>{t('ctx.prior')}</dt><dd>{(o.prior_orders ?? []).map(x => `${x.date}${x.abnormal ? ` (${t('ctx.priorAbn', { n: x.abnormal })})` : ''}`).join('; ')}</dd></div>}
      </dl>
    </section>
  );
}

function Entry({ order, onChange }: { order: OrderDetail; onChange: (d: OrderDetail) => void }) {
  const [vals, setVals] = useState<LabValues>(() => Object.fromEntries(order.tests.map(tt => [tt.code, Object.fromEntries(tt.params.filter(p => !p.calc && p.value !== null).map(p => [p.code, p.value as string | number]))])));
  const save = useMutation({ mutationFn: (v: LabValues) => put<OrderDetail>(`/api/lab/orders/${order.id}/results`, { values: v }), onSuccess: d => onChange(d) });
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const locked = order.confirmed;
  const set = (tc: string, pc: string, v: string) => {
    const next = { ...vals, [tc]: { ...(vals[tc] ?? {}), [pc]: v } };
    setVals(next);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => save.mutate(next), 700);      // kiritish toʻxtagach saqlanadi
  };
  return (
    <div className="stack" data-lab-entry>
      {order.tests.map(tt => (
        <section key={tt.code} className="card stack stack--tight" data-test={tt.code}>
          <h3>{locAny(tt.title)}</h3>
          <table className="table"><thead><tr><th>{t('lab.col.param')}</th><th>{t('lab.col.value')}</th><th>{t('lab.col.ref')}</th><th>{t('lab.col.flag')}</th></tr></thead>
            <tbody>{tt.params.map(p => {
              const cur = vals[tt.code]?.[p.code];
              return (
                <tr key={p.code} data-param={`${tt.code}.${p.code}`}>
                  <td>{locAny(p.title)}</td>
                  <td>{p.calc ? <span data-calc>{p.value === 'TG' ? t('lab.calc.tg') : shown(p)} <span className="small muted">{p.unit} · {t('lab.calc')}</span></span>
                    : locked ? <span>{shown(p)} {p.unit}</span>
                    : p.ref.sel ? (
                      <select className="input" aria-label={locAny(p.title)} value={String(cur ?? '')} onChange={e => set(tt.code, p.code, e.target.value)}>
                        <option value="" />{p.ref.sel.map(s => <option key={s.code} value={s.code}>{locAny(s.title)}</option>)}
                      </select>
                    ) : (
                      <span className="num"><input className="input" inputMode={p.ref.text_only ? undefined : 'decimal'} aria-label={locAny(p.title)} autoComplete="off" value={String(cur ?? '').replace('.', ',')}
                        onChange={e => set(tt.code, p.code, e.target.value)} />{p.unit && <span className="num__unit">{p.unit}</span>}</span>
                    )}</td>
                  <td className="small muted">{refText(p)}</td>
                  <td data-flag={p.flag ?? undefined}><FlagTag flag={p.flag} /></td>
                </tr>
              );
            })}</tbody></table>
        </section>
      ))}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
    </div>
  );
}

function Detail({ id }: { id: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['lab', 'order', id], queryFn: () => get<OrderDetail>(`/api/lab/orders/${id}`) });
  const refresh = (d: OrderDetail) => { qc.setQueryData(['lab', 'order', id], d); void qc.invalidateQueries({ queryKey: ['lab', 'worklist'] }); };
  const collect = useMutation({ mutationFn: () => post<OrderDetail>(`/api/lab/orders/${id}/collect`), onSuccess: refresh });
  const confirm = useMutation({ mutationFn: () => post<OrderDetail>(`/api/lab/orders/${id}/confirm`), onSuccess: refresh });
  if (q.isPending) return <Skeleton rows={4} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => void q.refetch()} />;
  const o = q.data;
  return (
    <div className="stack" data-lab-order={o.id}>
      <div className="row row--between"><h2>{o.patient.full_name}</h2><Status kind={o.state === 'confirmed' || o.state === 'reviewed' ? 'ok' : 'info'}>{t(STATE[o.state])}</Status></div>
      <RefContextCard o={o} />
      {o.elsewhere && <Note kind="info" title={t('lab.elsewhere')} />}
      <section className="card stack stack--tight" aria-label={t('lab.prep')}>
        {o.tests.map(tt => (
          <div key={tt.code} className="stack stack--tight">
            <p className="strong">{locAny(tt.title)}</p>
            {tt.tube && <p className="row"><span className="tube" data-tube={tt.tube_code ?? undefined} aria-hidden="true" /><span className="small">{t('lab.tube')}: {locAny(tt.tube.note)}</span></p>}
            {tt.material && <p className="small muted">{t('lab.material')}: {locAny(tt.material)}{tt.tat ? ` · ${t('lab.tat')}: ${locAny(tt.tat)}` : ''}</p>}
            {tt.prep.map((pr, i) => <p key={i} className="small" data-prep><Tag kind="info" icon="info">{t('lab.prep')}</Tag> {locAny(pr)}</p>)}
          </div>
        ))}
      </section>
      <Entry key={`${o.id}:${o.confirmed}`} order={o} onChange={refresh} />
      {o.valid_until && <p className="small muted">{t('lab.validUntil', { date: fmtDateTime(o.valid_until) })}</p>}
      {(collect.isError || confirm.isError) && <Note kind="danger" title={errorText(collect.error ?? confirm.error)} />}
      <div className="row row--top">
        {o.state === 'ordered' && <Btn level="secondary" icon="check" busy={collect.isPending} onClick={() => collect.mutate()}>{t('lab.collect')}</Btn>}
        {!o.confirmed && <Btn level="primary" id="primary" icon="check" busy={confirm.isPending} why={o.state === 'resulted' ? [] : [t('lab.confirm.why')]} whyLead={t('common.because')} onClick={() => confirm.mutate()}>{t('lab.confirm')}</Btn>}
      </div>
    </div>
  );
}

export function Lab({ wp }: { wp: Workplace }) {
  void wp;
  const [sel, setSel] = useState<string | null>(null);
  const list = useQuery({ queryKey: ['lab', 'worklist'], queryFn: () => get<OrderBrief[]>('/api/lab/worklist?done=1'), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  return (
    <>
      <h1>{t('screen.lab')}</h1>
      <div className="cols cols--tree">
        <section className="stack" aria-label={t('lab.queue')}>
          <h2>{t('lab.queue')}</h2>
          {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
            : !list.data.length ? <Empty icon="flask" title={t('lab.empty.title')} text={t('lab.empty.text')} />
            : <ul className="plain-list card card--list" id="lab-worklist">
                {list.data.map(o => (
                  <li key={o.id} className="list-row" data-order={o.code} data-patient={o.patient.full_name} data-state={o.state} aria-current={sel === o.id ? 'true' : undefined}>
                    <span className="grow stack stack--tight">
                      <span className="strong">{o.patient.full_name}</span>
                      <span className="small muted">{o.titles.map(x => loc(x)).join(', ') || o.code}</span>
                      <span className="row"><Status kind={o.state === 'confirmed' ? 'ok' : 'info'}>{t(STATE[o.state])}</Status>
                        <Btn level="secondary" icon="right" onClick={() => setSel(o.id)}>{t('queue.openVisit')}</Btn></span>
                    </span>
                  </li>
                ))}
              </ul>}
        </section>
        <section className="stack" aria-live="polite">{sel ? <Detail key={sel} id={sel} /> : <p className="muted">{t('lab.pick')}</p>}</section>
      </div>
    </>
  );
}
