import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useEffect, useState } from 'react';
import { loc, locAny, t, type Key } from '../../i18n';
import { ApiError, del, errorText, get, post, put } from '../../lib/api';
import { fmtDate, fmtDateTime } from '../../lib/format';
import { PLAN_KINDS, type RiskGroup, type Rx, type RxCheck, type Score, type RxCatalog, type Advice, type Attention, type Dynamics, type Fresh, type SpecBooking, type SpecSlot, type Card, type CatalogItem, type Dx, type DxFound, type Order, type Protocol, type Reason, type Signed, type Suggestion, type NextControl, type ReviewItem } from '../../lib/visits';
import type { Field, FormDesc } from '../../lib/forms';
import { Icon } from '../../ui/Icon';
import { RefLinks, Why } from './Why';
import { DxClinical } from './DxClinical';
import { DxRoute } from './DxRoute';
import { answerText } from './FormView';
import { ReferBox } from '../network/Refer';
import { PrintBox } from '../print/PrintBox';
import { TransferBox } from '../pilot/Transfer';
import { Btn, Confirm, Empty, ErrorNote, Note, Seg, Skeleton, Status, Tag, Tick } from '../../ui/kit';

/* Shifokor kartasidagi bloklar (card.steps[].block): tashxis, reja, imzo. Hamshira maʼlumotlaridan «eʼtibor bering» roʻyxati. */

/** Maydon tavsifini topuvchi: «eʼtibor bering» qatoridagi xom qiymatni (kod) oʻqiladigan javobga aylantirish uchun. */
export type FieldLookup = (form: string, field: string) => Field | undefined;
export const lookupIn = (forms: { code: string; form?: FormDesc }[]): FieldLookup => (form, field) => forms.find(f => f.code === form)?.form?.fields.find(x => x.code === field);

export const attentionText = (a: Attention, lookup?: FieldLookup): string => {
  const v = a.value;
  const field = a.field && a.form && lookup ? lookup(a.form, a.field) : undefined;
  const value = field && (typeof v === 'string' || typeof v === 'number' || Array.isArray(v)) ? answerText(field, v)
    : Array.isArray(v) ? v.map(x => (typeof x === 'object' && x !== null ? locAny(x) : String(x))).join(', ') : typeof v === 'object' && v !== null ? locAny(v) : String(v);
  return a.field ? `${loc(a.label)}: ${value}` : `${loc(a.label)} — ${value}`;
};

export function AttentionList({ items, go, lookup }: { items: Attention[]; go?: (a: Attention) => void; lookup?: FieldLookup }) {
  if (!items.length) return <p className="muted">{t('visit.attention.none')}</p>;
  return (
    <ul className="plain-list" data-attention>
      {items.map((a, i) => (
        <li key={i}>
          {go
            ? <a className="list-row" role="link" tabIndex={0} onClick={() => go(a)} onKeyDown={e => { if (e.key === 'Enter') go(a); }}>
                <Status kind={a.level === 'danger' ? 'danger' : 'warn'}>{attentionText(a, lookup)}</Status><span className="grow" /><Icon name="right" sm />
              </a>
            : <span className="list-row"><Status kind={a.level === 'danger' ? 'danger' : 'warn'}>{attentionText(a, lookup)}</Status></span>}
        </li>
      ))}
    </ul>
  );
}

const SEX_ONLY: Record<string, Key> = { 'm:f': 'dx.sexOnly.m', 'f:m': 'dx.sexOnly.f' };

/** Tashxis: MKB-10 boʻyicha qidiruv. Jinsga toʻgʻri kelmaydigan tashxis yashirilmaydi — kulrang, sababi bilan. */
export function DxBlock({ card, dx, setDx, onDone }: { card: Card; dx: Dx[]; setDx: (list: Dx[]) => void; onDone: () => void }) {
  const id = card.visit.id;
  const [q, setQ] = useState('');
  const query = useDeferredValue(q.trim());
  const found = useQuery({ queryKey: ['visits', id, 'dx', query, dx.map(d => d.code).join()], queryFn: () => get<DxFound[]>(`/api/visits/${id}/dx/search?q=${encodeURIComponent(query)}`), enabled: query.length > 0, placeholderData: p => p });
  const add = useMutation({ mutationFn: (code: string) => post<Dx>(`/api/visits/${id}/dx`, { code }), onSuccess: d => { setDx([...dx, d]); setQ(''); } });
  const remove = useMutation({ mutationFn: (code: string) => del(`/api/visits/${id}/dx/${encodeURIComponent(code)}`).then(() => code), onSuccess: code => setDx(dx.filter(d => d.code !== code)) });
  const kind = useMutation({ mutationFn: (v: { code: string; kind: string }) => put<Dx>(`/api/visits/${id}/dx/${encodeURIComponent(v.code)}/kind`, { kind: v.kind }),
    onSuccess: d => setDx(dx.map(x => (x.code === d.code ? d : d.kind === 'main' ? { ...x, kind: 'concomitant' as const } : x))) });
  // Gumon («?») yoki tasdiqlangan: DMED reyestrida yoʻnaltirish shunga bogʻliq (gumonni oilaviy shifokor qoʻyadi va yoʻnaltiradi).
  const suspect = useMutation({ mutationFn: (v: { code: string; suspected: boolean }) => put<Dx>(`/api/visits/${id}/dx/${encodeURIComponent(v.code)}/suspected`, { suspected: v.suspected }),
    onSuccess: d => setDx(dx.map(x => (x.code === d.code ? d : x))) });
  const error = add.error ?? remove.error ?? kind.error ?? suspect.error;
  const [composing, setComposing] = useState<string | null>(null);     // klinik formulirovka yigʻilayotgan tashxis
  // «Koʻp qoʻyadiganlarim»: shu shifokor bir yilda eng koʻp qoʻygan tashxislar (kam boʻlsa — muassasa boʻyicha); bir bosishda qoʻshiladi.
  const often = useQuery({ queryKey: ['visits', id, 'dx', 'frequent', dx.map(d => d.code).join()], queryFn: () => get<DxFound[]>(`/api/visits/${id}/dx/frequent`), placeholderData: p => p });
  // Qoidalardan kelgan tashxis tavsiyalari (kind: dx) — sababi bilan; rejaga (orders) yuborilmaydi.
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  const hints = (sugg.data ?? []).filter(s => s.kind === 'dx' && !dx.some(d => d.code === s.code));
  // Tanlangan tashxisga milliy klinik protokol (SSV buyrugʻi № 180): PDF protokol va standart.
  const protos = useQuery({ queryKey: ['visits', id, 'protocols', dx.map(d => d.code).join()], queryFn: () => get<Record<string, Protocol[]>>(`/api/visits/${id}/protocols`), enabled: dx.length > 0 });
  return (
    <div className="stack" data-block="dx">
      {hints.length > 0 && (
        <section className="stack stack--tight" aria-label={t('dx.hints')}>
          <p className="label-caps">{t('dx.hints')}</p>
          <ul className="plain-list dx-list card card--list" id="dx-hints">
            {hints.map(h => (
              <li key={h.code} className="list-row" data-dx={h.code}>
                <Tag kind="info" icon="bulb">{t('dx.hint')}</Tag>
                <span className="dx-code">{h.code}</span>
                <span className="grow stack stack--tight"><span>{locAny(h.title)}</span>{h.reasons.map((r, i) => <Why key={i} r={r} />)}</span>
                <Btn level="secondary" icon="plus" busy={add.isPending} onClick={() => add.mutate(h.code)}>{t('dx.add')}</Btn>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!query && (often.data?.length ?? 0) > 0 && (
        <section className="stack stack--tight" aria-label={t(often.data![0]!.scope === 'clinic' ? 'dx.often.clinic' : 'dx.often')} id="dx-often">
          <p className="label-caps">{t(often.data![0]!.scope === 'clinic' ? 'dx.often.clinic' : 'dx.often')}</p>
          <div className="row">
            {often.data!.map(d => (
              <button key={d.code} type="button" className="chip" data-dx-often={d.code} disabled={add.isPending} onClick={() => add.mutate(d.code)}>
                <span className="dx-code">{d.code}</span> {locAny(d.title)}
              </button>
            ))}
          </div>
        </section>
      )}
      <label className="field" htmlFor="dx-search">
        <span className="field__label">{t('dx.search')}</span>
        <span className="search search--full"><Icon name="search" /><input className="input" id="dx-search" type="search" autoComplete="off" placeholder={t('dx.search.ph')} value={q} onChange={e => setQ(e.target.value)} /></span>
      </label>
      {query && (found.isPending ? <Skeleton rows={2} />
        : found.isError ? <ErrorNote error={found.error} retry={() => void found.refetch()} />
        : !found.data.length ? <p className="muted">{t('dx.notFound')}</p>
        : <ul className="plain-list dx-list card card--list" id="dx-found">
            {found.data.map(d => (
              <li key={d.code} className="list-row" data-dx={d.code} data-allowed={d.allowed}>
                <span className={`dx-code${d.allowed ? '' : ' muted'}`}>{d.code}{d.dual ?? ''}</span>
                <span className={`grow stack stack--tight${d.allowed ? '' : ' muted'}`}>
                  <span>{locAny(d.title)}</span>
                  {d.parent && <span className="small muted">{d.parent.code} · {locAny(d.parent.title)}</span>}
                  {(d.group || d.dmed === false || d.age_note) && (
                    <span className="row">
                      {d.group && <Tag kind="info" icon="info">{t('dx.group')}</Tag>}
                      {d.dmed === false && <Tag kind="warn" icon="info">{t('dx.notDmed')}</Tag>}
                      {d.age_note && <span data-dx-age><Tag kind="warn" icon="info">{loc(d.age_note)}</Tag></span>}
                    </span>
                  )}
                </span>
                {d.allowed
                  ? <Btn level="secondary" icon="plus" busy={add.isPending} onClick={() => add.mutate(d.code)}>{t('dx.add')}</Btn>
                  : <Tag icon="info">{t(SEX_ONLY[`${d.only_sex}:${card.visit.patient.sex}`] ?? 'dx.notAllowed')}</Tag>}
              </li>
            ))}
          </ul>)}
      {error ? <Note kind="danger" title={errorText(error)} /> : null}
      <div className="stack stack--tight">
        <p className="label-caps">{t('dx.chosen')}</p>
        {!dx.length ? <p className="muted">{t('dx.none')}</p>
          : <ul className="plain-list dx-list" id="dx-chosen">
              {dx.map(d => (
                <li key={d.code} className="dx-item stack stack--tight" data-dx={d.code}>
                  <div className="list-row">
                    <span className="dx-code">{d.code}</span><span className="grow stack stack--tight"><span>{locAny(d.title)}</span>
                      {d.clinical && <span className="small" data-dx-clinical-text><span className="muted">{t('dx.cl.label')}: </span>{d.clinical.uz}</span>}
                      {(protos.data?.[d.code] ?? []).map(pr => (
                        <span key={pr.code} className="refs" data-protocol={pr.code}>
                          <span className="small muted">{t('dx.protocols')}: «{locAny(pr.title)}»</span>
                          {pr.protocol_url && <a className="ref" href={pr.protocol_url} target="_blank" rel="noopener noreferrer"><Icon name="doc" sm /><span>{t('dx.protocol.pdf')}</span></a>}
                          {pr.standard_url && <a className="ref" href={pr.standard_url} target="_blank" rel="noopener noreferrer"><Icon name="doc" sm /><span>{t('dx.protocol.std')}</span></a>}
                          {pr.note && <span className="small muted">{locAny(pr.note)}</span>}
                        </span>
                      ))}</span>
                    <Btn level="text" icon="close" busy={remove.isPending} onClick={() => remove.mutate(d.code)}>{t('common.remove')}</Btn>
                  </div>
                  {/* Ikkinchi qator: tashxis turi, aniqligi va klinik formulirovka — bitta qatorga sigʻmaydi. */}
                  <div className="row dx-item__ctl">
                    <Seg name={`dxkind-${d.code}`} label={t('dx.kind.label')} value={d.kind ?? 'main'} onChange={k => kind.mutate({ code: d.code, kind: k })}
                      options={[{ v: 'main', l: t('dx.kind.main') }, { v: 'concomitant', l: t('dx.kind.concomitant') }]} />
                    <Seg name={`dxsus-${d.code}`} label={t('dx.sure.label')} value={d.suspected ? 'yes' : 'no'} onChange={k => suspect.mutate({ code: d.code, suspected: k === 'yes' })}
                      options={[{ v: 'no', l: t('dx.sure.confirmed') }, { v: 'yes', l: t('dx.sure.suspected') }]} />
                    <Btn level="secondary" icon="edit" onClick={() => setComposing(composing === d.code ? null : d.code)}>{t(d.clinical ? 'dx.cl.change' : 'dx.cl.open')}</Btn>
                  </div>
                  <DxRoute visitId={id} dx={d} />
                  {composing === d.code && <DxClinical visitId={id} dx={d} onSaved={n => setDx(dx.map(x => (x.code === n.code ? n : x)))} onClose={() => setComposing(null)} />}
                </li>
              ))}
            </ul>}
      </div>
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" why={dx.length ? [] : [t('dx.why')]} whyLead={t('common.because')} onClick={onDone}>{t('dx.confirm')}</Btn></div>
    </div>
  );
}

const RX_MODE: Record<string, Key> = { start: 'rx.mode.start', add: 'rx.mode.add', continue: 'rx.mode.continue' };
const SEX_WORD: Record<string, Key> = { f: 'patient.sex.f', m: 'patient.sex.m' };
export function reasonText(r: Reason): string {
  if (r.kind === 'screening') return t('order.why.screening', { sex: r.sex ? t(SEX_WORD[r.sex] ?? 'patient.sex.f').toLowerCase() : '', age: r.age ?? '' });
  const text = typeof r.text === 'string' ? r.text : locAny(r.text);
  if (r.kind === 'chronic' || r.kind === 'therapy') return text;
  return t(r.kind === 'form' ? 'order.why.form' : 'order.why.rule', { text });
}
const GROUPS: { kind: string; label: Key }[] = [{ kind: 'lab', label: 'order.group.lab' }, { kind: 'fd', label: 'order.group.fd' }, { kind: 'referral', label: 'order.group.referral' }];
const key = (o: { kind: string; code: string }) => `${o.kind}:${o.code}`;

/** Asos («i»): qaysi akt va bandga koʻra taklif qilingan. */
function Basis({ r }: { r: Reason }) {
  const [open, setOpen] = useState(false);
  if (!r.basis?.act && !r.basis?.ref) return null;
  return (
    <span className="pop-wrap">
      <button type="button" className="btn btn--text btn--icon" aria-label={t('order.basis')} aria-expanded={open} onClick={() => setOpen(o => !o)} onBlur={() => setOpen(false)}><Icon name="info" sm /></button>
      {open && <span className="pop stack stack--tight" role="note"><span className="strong">{typeof r.text === 'string' ? r.text : locAny(r.text)}</span><span className="small">{t('order.basis')}: {[r.basis.act, r.basis.ref].filter(Boolean).join(', ')}</span></span>}
    </span>
  );
}

/** Mutaxassisga yozish: yoʻllanma saqlangach — mutaxassislar va boʻsh vaqtlar; yozilgan sana «keyingi qabul»ga tushadi. */
function SpecBook({ id, code, booking, onBooked }: { id: string; code: string; booking: SpecBooking | null | undefined; onBooked: (b: SpecBooking) => void }) {
  const [open, setOpen] = useState(false);
  const slots = useQuery({ queryKey: ['visits', id, 'slots', code], enabled: open, queryFn: () => get<SpecSlot[]>(`/api/visits/${id}/referrals/${code}/slots`), gcTime: 0 });
  const book = useMutation({ mutationFn: (slot: string) => post<SpecBooking>(`/api/visits/${id}/referrals/${code}/book`, { slot }), onSuccess: b => { setOpen(false); onBooked(b); } });
  return (
    <div className="stack stack--tight" data-spec-book={code}>
      {booking && <p data-booked><Status kind="ok">{t('spec.booked', { doctor: locAny(booking.doctor.name), room: booking.room, date: booking.date, time: booking.time })}</Status></p>}
      <div className="row"><Btn level="secondary" icon="calendar" onClick={() => setOpen(o => !o)}>{booking ? t('spec.change') : t('spec.book')}</Btn></div>
      {open && (slots.isPending ? <Skeleton rows={2} /> : slots.isError ? <ErrorNote error={slots.error} retry={() => void slots.refetch()} />
        : !slots.data.length ? <p className="muted">{t('spec.none')}</p>
        : <div className="stack stack--tight" role="group" aria-label={t('spec.pick')}>
            <div className="row" data-slots>{slots.data.slice(0, 24).map(s => (
              <Btn key={s.id} level="secondary" onClick={() => book.mutate(s.id)}>{`${s.date.slice(5)} ${s.time} · ${locAny(s.doctor.name)} · ${s.room}`}</Btn>))}</div>
          </div>)}
      {book.isError && <Note kind="danger" title={errorText(book.error)} />}
    </div>
  );
}

/** Reja: taklif qilingan tekshiruv va yoʻllanmalar — har biri sababi bilan va alohida qabul qilinadi. */
export function PlanBlock({ card, orders, setOrders, onDone }: { card: Card; orders: Order[]; setOrders: (o: Order[], titles: Record<string, string>) => void; onDone: () => void }) {
  const id = card.visit.id;
  const qc = useQueryClient();
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(orders.filter(o => PLAN_KINDS.includes(o.kind)).map(key)));
  // Shifokor oʻzi qoʻshgan tayinlovlar (taklifda yoʻq): sababi — «shifokor qarori».
  const [extra, setExtra] = useState<CatalogItem[]>([]);
  const [q, setQ] = useState('');
  const [booked, setBooked] = useState<Record<string, SpecBooking>>({});
  const [wentOn, setWentOn] = useState(false);
  const catalog = useQuery({ queryKey: ['visits', id, 'catalog'], queryFn: () => get<CatalogItem[]>(`/api/visits/${id}/catalog`), staleTime: Infinity });
  const save = useMutation({
    mutationFn: (items: { kind: string; code: string }[]) => put<Order[]>(`/api/visits/${id}/orders`, { items }),
    onSuccess: saved => {
      setOrders(saved, Object.fromEntries((sugg.data ?? []).map(x => [x.code, loc(x.title) || x.code])));
      void qc.invalidateQueries({ queryKey: ['visits', id, 'suggestions'] });
      if (saved.some(o => o.kind === 'referral' && !o.booking && !booked[o.code]) && !wentOn) setWentOn(true); else onDone();      // yoʻllanma bor, yozilish yoʻq: avval yozish imkoni
    },
  });
  if (sugg.isPending) return <Skeleton rows={3} />;
  if (sugg.isError) return <ErrorNote error={sugg.error} retry={() => void sugg.refetch()} />;
  // Avval saqlangan, lekin endi taklifda yoʻq tayinlov ham roʻyxatda qoladi — sababi bilan birga saqlangan.
  const rows: { kind: string; code: string; title: string; reasons: Reason[]; fresh?: Fresh }[] = [
    ...sugg.data.filter(s => PLAN_KINDS.includes(s.kind)).map(s => ({ kind: s.kind, code: s.code, title: loc(s.title) || s.code, reasons: s.reasons, fresh: s.fresh })),
    ...orders.filter(o => PLAN_KINDS.includes(o.kind) && !sugg.data.some(s => key(s) === key(o))).map(o => ({ kind: o.kind, code: o.code, title: locAny(o.title) || o.code, reasons: o.reason ? [o.reason] : [] })),
  ];
  for (const x of extra) if (!rows.some(r => key(r) === key(x))) rows.push({ kind: x.kind, code: x.code, title: locAny(x.title) || x.code, reasons: [] });
  const query = q.trim().toLowerCase();
  const found = query ? (catalog.data ?? []).filter(c => PLAN_KINDS.includes(c.kind) && !rows.some(r => key(r) === key(c)) && (locAny(c.title).toLowerCase().includes(query) || c.code.toLowerCase().includes(query))).slice(0, 8) : [];
  const suggested = sugg.data.filter(s => PLAN_KINDS.includes(s.kind) && !s.fresh);    // yaqinda topshirilgan tahlil «hammasini belgilash»ga kirmaydi
  const toggle = (k: string, on: boolean) => setChosen(prev => { const next = new Set(prev); if (on) next.add(k); else next.delete(k); return next; });
  const kinds = [...GROUPS, ...[...new Set(rows.map(r => r.kind))].filter(k => !GROUPS.some(g => g.kind === k)).map(kind => ({ kind, label: 'order.group.other' as Key }))];
  return (
    <div className="stack" data-block="plan">
      {!rows.length ? <Empty icon="flask" title={t('order.empty.title')} text={t('order.empty.text')} />
        : <>
            <div className="row row--between"><p className="muted">{t('order.lead')}</p>
              {suggested.length > 0 && <Btn level="secondary" id="plan-accept" onClick={() => setChosen(new Set([...chosen, ...suggested.map(key)]))}>{t('order.accept')}</Btn>}</div>
            {kinds.map(g => {
              const list = rows.filter(r => r.kind === g.kind);
              if (!list.length) return null;
              return (
                <section key={g.kind} className="stack stack--tight" aria-label={t(g.label)}>
                  <p className="label-caps">{t(g.label)}</p>
                  {list.map(r => {
                    const k = key(r), cid = `order-${r.kind}-${r.code}`;
                    return (
                      <div key={k} className="suggest" data-order={r.code}>
                        <span className="check"><input type="checkbox" id={cid} checked={chosen.has(k)} onChange={e => toggle(k, e.target.checked)} /></span>
                        <label htmlFor={cid} className="stack stack--tight">
                          <span className="strong">{r.title}</span>
                          {r.fresh && <span data-fresh={r.fresh.state}><Status kind={r.fresh.state === 'valid' ? 'ok' : 'info'}>{r.fresh.state === 'valid' ? t('order.fresh.valid', { date: fmtDate(r.fresh.date), until: fmtDate(r.fresh.until) }) : t('order.fresh.pending', { date: fmtDate(r.fresh.date) })}</Status></span>}
                          {r.reasons.map((x, i) => <Why key={i} r={x} />)}
                          {!r.reasons.length && <span className="small muted" data-reason="doctor">{t('order.why.doctor')}</span>}
                        </label>
                        <span className="row">{r.reasons.filter(x => x.kind === 'screening').slice(0, 1).map((x, i) => <Basis key={i} r={x} />)}</span>
                        {r.kind === 'referral' && orders.some(o => key(o) === k) && <SpecBook id={id} code={r.code} booking={booked[r.code] ?? orders.find(o => key(o) === k)?.booking} onBooked={b => setBooked(prev => ({ ...prev, [r.code]: b }))} />}
                      </div>
                    );
                  })}
                </section>
              );
            })}
          </>}
      <section className="stack stack--tight" aria-label={t('order.more')}>
        <label className="field" htmlFor="plan-search">
          <span className="field__label">{t('order.more')}</span>
          <span className="search search--full"><Icon name="search" /><input className="input" id="plan-search" type="search" autoComplete="off" placeholder={t('order.more.ph')} value={q} onChange={e => setQ(e.target.value)} /></span>
        </label>
        {catalog.isError && <ErrorNote error={catalog.error} retry={() => void catalog.refetch()} />}
        {query && catalog.data && !found.length && <p className="muted">{t('order.more.none')}</p>}
        {found.length > 0 && (
          <ul className="plain-list card card--list" id="plan-found">
            {found.map(c => (
              <li key={key(c)} className="list-row" data-order={c.code}>
                <Tag>{t(GROUPS.find(g => g.kind === c.kind)?.label ?? 'order.group.other')}</Tag><span className="grow">{locAny(c.title) || c.code}</span>
                <Btn level="secondary" icon="plus" onClick={() => { setExtra(x => [...x, c]); setChosen(prev => new Set([...prev, key(c)])); setQ(''); }}>{t('dx.add')}</Btn>
              </li>
            ))}
          </ul>
        )}
      </section>
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {wentOn && <Note kind="info" title={t('spec.savedFirst')} />}
      <div className="row row--top">
        <Btn level="primary" id="primary" icon="check" busy={save.isPending} onClick={() => save.mutate(rows.filter(r => chosen.has(key(r))).map(r => ({ kind: r.kind, code: r.code })))}>
          {t('order.save', { n: rows.filter(r => chosen.has(key(r))).length })}
        </Btn>
      </div>
    </div>
  );
}

/** Tasdiqlash va imzo: chapda topilmalar, oʻngda tashxis va reja. Imzo qaytarilmaydi — joyida tasdiqlash. */
export function SignBlock({ card, dx, orders, rx, orderTitle, findings, blockers, onSigned, onNotReady }: {
  card: Card; dx: Dx[]; orders: Order[]; rx: Rx[]; orderTitle: (code: string) => string; findings: string[]; blockers: { text: string; go: () => void }[]; onSigned: (s: Signed) => void; onNotReady: (step: string) => void;
}) {
  const id = card.visit.id;
  const risk = useQuery({ queryKey: ['visits', id, 'risk-group'], queryFn: () => get<RiskGroup>(`/api/visits/${id}/risk-group`), gcTime: 0 });
  // Shifokor tanlovi: tanlamaguncha — tasdiqlangan yoki taklif qilingan guruh.
  const [picked, setPicked] = useState<number | null>(null);
  const group = picked ?? risk.data?.confirmed ?? risk.data?.proposed ?? null;
  const hasDx = card.steps.some(s => s.block === 'dx');       // shoshilinch kartada tashxis yoʻq: xavf guruhi ham yoʻq
  const adult = risk.data?.adult === true && hasDx;
  // «Tasdiqlaysizmi?» tashxis va xavf guruhini birga tasdiqlaydi: avval guruh saqlanadi, keyin koʻrik imzolanadi.
  const sign = useMutation({
    mutationFn: async () => {
      // Guruh va imzo — bitta soʻrov, bitta tranzaksiya: imzo oʻtmasa, guruh ham tasdiqlanmaydi.
      return post<Signed>(`/api/visits/${id}/sign`, adult && group != null ? { risk_group: group } : {});
    },
    onSuccess: onSigned,
  });
  const qc = useQueryClient();
  const review = useQuery({ queryKey: ['visits', id, 'review', dx.map(d => d.code).join()], queryFn: () => get<{ items: ReviewItem[] }>(`/api/visits/${id}/review`), gcTime: 0 });
  const pending = (review.data?.items ?? []).filter(i => !i.confirmed);
  const toReview = () => document.getElementById('review')?.scrollIntoView({ block: 'center' });
  useEffect(() => {
    const e = sign.error;
    if (e instanceof ApiError && e.code === 'visits.review_pending') {
      void qc.invalidateQueries({ queryKey: ['visits', id, 'review'] });
      toReview();
    }
    if (e instanceof ApiError && e.code === 'visits.not_ready') {
      const steps = e.details['steps'] as { step: string }[] | undefined;
      if (steps?.[0]) onNotReady(steps[0].step);
    }
  }, [sign.error]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="stack" data-block="sign">
      <div className="confirm">
        <section className="card stack stack--tight" aria-label={t('confirm.findings')}>
          <p className="label-caps">{t('confirm.findings')}</p>
          <AttentionList items={card.attention} lookup={lookupIn(card.steps.flatMap(x => x.forms))} />
          {findings.map((f, i) => <p key={i}>{f}</p>)}
        </section>
        {hasDx && <section className="card stack stack--tight" aria-label={t('confirm.dx')}>
          <p className="label-caps">{t('confirm.dx')}</p>
          {!dx.length ? <p className="muted">{t('dx.none')}</p> : <ul className="plain-list dx-list">{dx.map(d => <li key={d.code} className="row"><span className="dx-code">{d.code}</span><span>{locAny(d.title)}</span></li>)}</ul>}
          <p className="label-caps">{t('confirm.plan')}</p>
          {!orders.some(o => PLAN_KINDS.includes(o.kind)) ? <p className="muted">{t('order.none')}</p> : <p>{orders.filter(o => PLAN_KINDS.includes(o.kind)).map(o => locAny(o.title) || orderTitle(o.code)).join(', ')}</p>}
          {rx.length > 0 && <><p className="label-caps">{t('rx.title')}</p>{rx.map(r => <p key={r.code}><span lang="la" className="mono">{r.line}</span> {loc(r.signa)}</p>)}</>}
          {orders.some(o => o.kind === 'education') && <><p className="label-caps">{t('hist.education')}</p><p>{orders.filter(o => o.kind === 'education').map(o => locAny(o.title) || o.code).join(', ')}</p></>}
          {risk.isError && <ErrorNote error={risk.error} retry={() => void risk.refetch()} />}
          {risk.isPending && <Skeleton rows={1} />}
          {risk.data && adult && (
            <div className="stack stack--tight" id="risk" data-risk-proposed={risk.data.proposed}>
              <p className="label-caps">{t('patient.risk')}</p>
              <p>{t('risk.proposed', { n: risk.data.proposed, title: loc(risk.data.groups.find(g => g.number === risk.data.proposed)?.title) })}</p>
              {risk.data.reasons.length > 0
                ? <ul className="plain-list row">{risk.data.reasons.map((r, i) => <li key={i}><Tag icon="info">{locAny(r.text)}</Tag></li>)}</ul>
                : <p className="small muted">{t('risk.noReasons')}</p>}
              <span className="seg" role="radiogroup" aria-label={t('patient.risk')}>
                {risk.data.groups.map(g => (
                  <span key={g.number} className="seg__pair">
                    <input type="radio" name="risk-group" id={`risk-${g.number}`} checked={group === g.number} onChange={() => setPicked(g.number)} />
                    <label htmlFor={`risk-${g.number}`}><Icon name="check" sm />{t('patient.riskValue', { n: g.number })}</label>
                  </span>
                ))}
              </span>
              <p className="small muted">{loc(risk.data.groups.find(g => g.number === group)?.title)}{group !== risk.data.proposed ? ` · ${t('risk.changed')}` : ''}</p>
            </div>
          )}
        </section>}
      </div>
      {hasDx && <NextControlBox visitId={id} rx={rx} />}
      {review.isError && <ErrorNote error={review.error} retry={() => void review.refetch()} />}
      {review.data && review.data.items.length > 0 && <ReviewBox visitId={id} card={card} items={review.data.items} onFix={onNotReady} />}
      {sign.isError && <Note kind="danger" title={errorText(sign.error)} />}
      {!hasDx && <Note kind="danger" title={t('emergency.title')} text={t('emergency.note')} />}
      <Confirm level="primary" id="primary" icon="lock" label={t(hasDx ? 'confirm.sign' : 'emergency.close')} question={`${t('confirm.ask')} ${t(hasDx ? 'confirm.askText' : 'emergency.closeAsk')}`} yes={t(hasDx ? 'confirm.yes' : 'emergency.yes')} busy={sign.isPending}
        whyLinks={[...blockers, ...pending.map(i => ({ text: `${loc(i.text).split(/(?<=[.!?])\s/)[0]} — ${t('review.needOk')}`, go: toReview }))]}
        why={risk.isPending || review.isPending ? [t('risk.loading')] : []} whyLead={t('common.missing')} onYes={() => sign.mutate()} />
    </div>
  );
}

/** Kartani tekshirish: tizim taqiqlamaydi, soʻraydi. Har bir band — «Tasdiqlayman» yoki «Tuzatish» (kerakli qadamga oʻtadi).
    Tasdiq maʼlumot izi bilan saqlanadi: maʼlumot oʻzgarsa, band yana soʻraladi; tasdiqlangan — tashrif yozuviga tushadi. */
function ReviewBox({ visitId, card, items, onFix }: { visitId: string; card: Card; items: ReviewItem[]; onFix: (step: string) => void }) {
  const qc = useQueryClient();
  const set = useMutation({
    mutationFn: ({ code, ok }: { code: string; ok: boolean }) => put<{ items: ReviewItem[] }>(`/api/visits/${visitId}/review/${encodeURIComponent(code)}`, { ok }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['visits', visitId, 'review'] }),
  });
  const stepOf = (i: ReviewItem) => i.step && card.steps.some(s => s.block === i.step || s.code === i.step)
    ? (card.steps.find(s => s.code === i.step) ?? card.steps.find(s => s.block === i.step))!.code
    : card.steps.find(s => s.forms.some(f => f.code === (i.form ?? '')))?.code ?? null;
  const left = items.filter(i => !i.confirmed).length;
  return (
    <section className="card stack stack--tight" id="review" aria-labelledby="h-review" data-review={left}>
      <div className="row row--between"><h3 id="h-review">{t('review.title')}</h3>
        {left ? <Status kind="warn">{t('review.left', { n: left })}</Status> : <Status kind="ok">{t('review.allOk')}</Status>}</div>
      <p className="small muted">{t('review.lead')}</p>
      <ul className="plain-list stack stack--tight">
        {items.map(i => {
          const step = stepOf(i);
          return (
            <li key={i.code} className="review-item stack stack--tight" data-review-item={i.code} data-review-ok={i.confirmed}>
              <p>{i.confirmed ? <Tick>{loc(i.text)}</Tick> : loc(i.text)}</p>
              {i.refs && i.refs.length > 0 && <RefLinks refs={i.refs} />}
              <span className="row">
                {i.confirmed
                  ? <Btn level="text" icon="close" busy={set.isPending} onClick={() => set.mutate({ code: i.code, ok: false })}>{t('review.undo')}</Btn>
                  : <Btn level="secondary" icon="check" busy={set.isPending} onClick={() => set.mutate({ code: i.code, ok: true })}>{t('review.ok')}</Btn>}
                {!i.confirmed && step && <Btn level="text" icon="edit" onClick={() => onFix(step)}>{t('review.fix')}</Btn>}
              </span>
            </li>
          );
        })}
      </ul>
      {set.isError && <Note kind="danger" title={errorText(set.error)} />}
    </section>
  );
}

const FOLLOW: [number, Key][] = [[14, 'next.d14'], [30, 'next.d30'], [90, 'next.d90'], [91, 'next.d90'], [180, 'next.d180'], [182, 'next.d180'], [365, 'next.d365']];
const followLabel = (d: number) => { const k = FOLLOW.find(([n]) => n === d)?.[1]; return k ? t(k) : t('next.days', { n: d }); };

/** Keyingi nazorat (dispanser hisobidagi bemor): tizim muddatni taklif qiladi — davolash oʻzgargan boʻlsa 1 oy, aks holda dispanser rejasi;
    shifokor muddatni tanlaydi va vaqtni bosadi — yozuv shu yerda yaratiladi. Majburiy emas. */
function NextControlBox({ visitId, rx }: { visitId: string; rx: Rx[] }) {
  const qc = useQueryClient();
  const [days, setDays] = useState<number | null>(null);
  const key = ['visits', visitId, 'next-control', days, rx.map(r => r.code).join()];
  const q = useQuery({ queryKey: key, queryFn: () => get<NextControl | null>(`/api/visits/${visitId}/next-control${days ? `?days=${days}` : ''}`), gcTime: 0 });
  const book = useMutation({
    mutationFn: (time: string) => post(`/api/visits/${visitId}/next-control`, { day: q.data?.day, time }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['visits', visitId, 'next-control'] }); void qc.invalidateQueries({ queryKey: ['visits', visitId, 'review'] }); },
  });
  if (q.isPending) return <Skeleton rows={1} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => void q.refetch()} />;
  const n = q.data;
  if (!n) return null;
  return (
    <section className="card stack stack--tight" aria-labelledby="h-next" data-next-control data-next-why={n.why}>
      <h3 id="h-next">{t('next.title')}</h3>
      {n.booked
        ? <Tick>{t('next.booked', { date: fmtDate(n.booked.day), time: n.booked.time })}</Tick>
        : <>
            <p className="small muted">{n.why === 'changed' ? t('next.why.changed') : t('next.why.plan', { icd: n.icd.join(', '), every: followLabel(n.regular) })}</p>
            <Seg name="next-days" label={t('next.title')} value={String(n.days)} onChange={v => setDays(Number(v))} options={n.options.map(o => ({ v: String(o), l: followLabel(o) }))} />
            {n.times.length
              ? <div className="stack stack--tight"><p className="small">{t('next.day', { date: fmtDate(n.day) })}</p>
                  <div className="row">{n.times.map(tm => <button key={tm} type="button" className="chip" data-next-time={tm} disabled={book.isPending} onClick={() => book.mutate(tm)}>{tm}</button>)}</div></div>
              : <p className="muted">{t('next.noTimes')}</p>}
            {book.isError && <Note kind="danger" title={errorText(book.error)} />}
            <p className="small muted">{t('next.optional')}</p>
          </>}
    </section>
  );
}

/** Bemorga eslatma: imzodan keyin avtomatik yuboriladi (kabinet, Telegram); kabineti yoʻq bemorga — chop etish yoki ogʻzaki. */
function MemoBox({ signed }: { signed: Signed }) {
  if (!signed.memo) return null;
  return (
    <section className="card stack stack--tight" aria-labelledby="h-memo" data-memo={signed.memo_to ?? 'none'}>
      <div className="row row--between"><h3 id="h-memo">{t('memo.title')}</h3>
        {signed.memo_to === 'telegram' ? <Status kind="ok">{t('memo.sent.telegram')}</Status> : signed.memo_to === 'cabinet' ? <Status kind="ok">{t('memo.sent.cabinet')}</Status> : <Status kind="warn">{t('memo.noChannel')}</Status>}</div>
      <p className="memo-text">{signed.memo.uz}</p>
      {!signed.memo_to && <p className="small muted">{t('memo.noChannelHint')}</p>}
    </section>
  );
}

export function SignedView({ signed, onLeave }: { signed: Signed; onLeave: () => void }) {
  return (
    <div className="stack stack--loose enter" id="signed">
      <div className="card card--ok">
        <div className="stack stack--tight grow">
          <Tick>{t('confirm.signedAt', { time: fmtDateTime(signed.signed_at) })}</Tick>
          {signed.signature.trial && <p><Status kind="warn">{loc(signed.signature.note) || t('confirm.trial')}</Status></p>}
          <p className="small muted">{t('confirm.signedText')}</p>
          <p className="small muted">{t('confirm.hash')} <code className="mono wrap">{signed.sha256}</code></p>
        </div>
      </div>
      <MemoBox signed={signed} />
      <TransferBox signed={signed} />
      {signed.visit_id && <PrintBox visitId={signed.visit_id} />}
      {signed.visit_id && <ReferBox visitId={signed.visit_id} />}
      <div className="row"><Btn level="primary" id="primary" icon="right" onClick={onLeave}>{t('visit.backToQueue')}</Btn></div>
    </div>
  );
}

/* ───────── Hamshira: prognoz va bemorni oʻqitish ───────── */
const groundsText = (x: Advice['warnings'][number]) => (x.grounds?.length ? t('advice.grounds', { list: x.grounds.map(g => locAny(g)).join('; ') }) : '');
const explainText = (x: Advice['warnings'][number]) => (typeof x.explain === 'string' ? x.explain : locAny(x.explain));

/** Prognoz roʻyxati: ogohlantirishlar — izohi bilan, eslatmalar — oddiy qatorlar. Qoidalar serverda bajariladi. */
export function AdviceList({ id, version }: { id: string; version: number }) {
  // version — avvalgi qadamlar saqlanganda oshadi: prognoz yangi javoblar boʻyicha qayta soʻraladi.
  const advice = useQuery({ queryKey: ['visits', id, 'advice', version], queryFn: () => get<Advice>(`/api/visits/${id}/advice`), gcTime: 0, placeholderData: p => p });
  if (advice.isPending) return <Skeleton rows={2} />;
  if (advice.isError) return <ErrorNote error={advice.error} retry={() => void advice.refetch()} />;
  const { warnings, notes, scores = [], skipped = [] } = advice.data;
  // Boʻsh prognoz «hammasi yaxshi» degani emas: qaysi shkalalar hisoblanmagani va nima uchun koʻrsatiladi (masalan, bolaga — kattalar shkalasi).
  const why = skipped.length > 0 && (
    <div className="stack stack--tight" data-advice-skipped>
      <p className="small muted">{t('advice.skipped')}</p>
      <ul className="plain-list stack stack--tight small">{skipped.map((x, i) => <li key={i}><strong>{locAny(x.title)}</strong> — {locAny(x.reason)}</li>)}</ul>
    </div>
  );
  if (!warnings.length && !notes.length && !scores.length) return <div className="stack stack--tight" data-advice="none"><p>{t(skipped.length ? 'advice.noneComputed' : 'advice.none')}</p>{why}</div>;
  return (
    <div className="stack stack--tight" data-advice>
      {scores.map(s => <ScoreCard key={s.code} s={s} />)}
      {!warnings.length && !notes.length && <p className="muted" data-advice="none">{t('advice.none')}</p>}
      {warnings.map((w, i) => <Note key={`w${i}`} kind="warn" title={locAny(w.text)} text={[groundsText(w), explainText(w) ? t('advice.because', { text: explainText(w) }) : ''].filter(Boolean).join(' · ') || undefined} />)}
      {notes.map((n, i) => <p key={`n${i}`} className="row"><Tag kind="info" icon="info">{t('advice.note')}</Tag><span>{locAny(n.text)}</span></p>)}
    </div>
  );
}

/** Dori tekshiruvi qatori: xavfli — qizil, ehtiyot — sariq, maʼlumot yoʻq — koʻk. */
function CheckLine({ c }: { c: RxCheck }) {
  return <p className={`rx-check rx-check--${c.level}`} data-rx-check={c.kind} data-level={c.level} data-rule={c.rule}><Icon name={c.level === 'info' ? 'info' : 'alert'} sm />
    <span>{locAny(c.text)}{c.basis && <span className="small muted" data-rx-basis> · {t('rx.basis', { src: c.basis })}</span>}</span></p>;
}

/** Xavf shkalasi: natija (yoki oraliq), toifa, 175-son buyruq boʻyicha harakat va hisob tarkibi — shifokor nimaga tayanganini koʻradi. */
function ScoreCard({ s }: { s: Score }) {
  const cat = s.category_title ? loc(s.category_title) : s.category && typeof s.category !== 'string' ? loc(s.category) : '';
  const high = s.level ? s.level !== 'ok' : s.code === 'score2' ? s.category === 'high' || s.category === 'very_high' : (s.min ?? 0) >= 12;
  const kind = s.level === 'danger' ? 'danger' : high ? 'warn' : 'ok';
  const head = s.code === 'score2'
    ? (s.value != null ? t('score.percent', { v: String(s.value).replace('.', ',') }) : t('score.notCalc'))
    : s.value != null ? t('score.points', { n: s.value }) : s.applicable ? t('score.range', { a: s.min ?? 0, b: s.max ?? 0 }) : t('score.notCalc');
  return (
    <div className="card stack stack--tight" data-score={s.code}>
      <div className="row row--between">
        <p className="strong">{loc(s.title)}</p>
        {s.model && <Tag icon="info">{s.model}</Tag>}
      </div>
      <p className="row"><span className="strong" data-score-value>{head}</span>{cat && <Tag kind={kind} icon={high ? 'alert' : 'check'}>{cat}</Tag>}{!cat && s.category_min && <Tag kind={kind} icon={high ? 'alert' : 'info'}>{t('score.atLeast', { cat: loc(s.category_min) })}</Tag>}{s.risk10 && <span className="small muted">{t('score.risk10', { r: s.risk10 })}</span>}</p>
      {s.reason && <p className="small">{loc(s.reason)}</p>}
      {s.value == null && s.applicable && s.code !== 'score2' && <p className="small muted">{t('score.rangeHint')}</p>}
      {s.extra && <p className="small strong" data-score-extra><Icon name="alert" sm /> {loc(s.extra)}</p>}
      {s.action && <p className="small">{loc(s.action)}</p>}
      {!s.action && s.action_min && <p className="small">{t('score.atLeastAction', { text: loc(s.action_min) })}</p>}
      {s.band175 && <p className="small muted">{t('score.band175', { band: s.band175 })}</p>}
      {s.missing && s.missing.length > 0 && <p className="small" data-score-missing><Icon name="alert" sm /> {t('score.missing', { list: s.missing.map(m => loc(m)).join(', ') })}</p>}
      {s.items && s.items.length > 0 && (
        <details>
          <summary className="small">{t('score.details')}{s.region ? ` · ${t('score.region', { region: loc(s.region) })}` : ''}</summary>
          <dl className="kv">
            {s.items.map((it, i) => (
              <div className="kv__pair" key={i}>
                <dt>{loc(it.label)}</dt>
                <dd>{it.value != null ? locAny(it.value) : <span className="muted">{t('score.noData')}</span>}
                  {it.min != null && <span className="small muted"> · {it.min === it.max ? t('score.points', { n: it.min }) : t('score.range', { a: it.min, b: it.max ?? it.min })}</span>}
                  {it.note && <span className="small muted"> — {loc(it.note)}</span>}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
    </div>
  );
}

/** Hamshirada: dastlabki xavf guruhi — faqat koʻrish uchun; tasdiqlash yoki oʻzgartirish — shifokorda. 18 yoshgacha koʻrsatilmaydi. */
function RiskPreview({ id, version }: { id: string; version: number }) {
  const risk = useQuery({ queryKey: ['visits', id, 'risk-group', version], queryFn: () => get<RiskGroup>(`/api/visits/${id}/risk-group`), gcTime: 0, placeholderData: p => p });
  if (risk.isPending) return <Skeleton rows={1} />;
  if (risk.isError) return <ErrorNote error={risk.error} retry={() => void risk.refetch()} />;
  if (!risk.data.adult) return null;
  const g = risk.data;
  return (
    <div className="card stack stack--tight" id="risk-preview">
      <div className="row row--between">
        <p className="strong">{t('risk.preview', { n: g.proposed, title: loc(g.groups.find(x => x.number === g.proposed)?.title) })}</p>
        <Tag kind="info" icon="info">{t('risk.preliminary')}</Tag>
      </div>
      {g.reasons.length > 0
        ? <ul className="plain-list row">{g.reasons.map((r, i) => <li key={i}><Tag icon="info">{locAny(r.text)}</Tag></li>)}</ul>
        : <p className="small muted">{t('risk.noReasons')}</p>}
      <p className="small muted">{t('risk.doctorDecides')}</p>
    </div>
  );
}

/** Takroriy qabul: oxirgi imzolangan qabuldagi tashxis, tayinlovlar va shikoyatlar — shifokor dinamikani solishtiradi. */
export function DynamicsBlock({ id, onDone }: { id: string; onDone: () => void }) {
  const q = useQuery({ queryKey: ['visits', id, 'dynamics'], queryFn: () => get<Dynamics>(`/api/visits/${id}/dynamics`), staleTime: Infinity });
  if (q.isPending) return <Skeleton rows={2} />;
  if (q.isError) return <ErrorNote error={q.error} retry={() => void q.refetch()} />;
  const d = q.data;
  const asked = d?.complaints ? d.complaints.form.fields.filter(f => d.complaints!.answers[f.code] != null && f.type !== 'section' && f.type !== 'note') : [];
  return (
    <div className="stack" data-block="dynamics">
      {!d ? <p className="muted">{t('dyn.none')}</p> : (
        <dl className="kv">
          <div className="kv__pair"><dt>{t('dyn.last', { date: fmtDateTime(d.signed_at) })}</dt><dd /></div>
          <div className="kv__pair"><dt>{t('dyn.dx')}</dt><dd>{d.dx.map(x => `${x.code} ${locAny(x.title)}`).join('; ') || '—'}</dd></div>
          <div className="kv__pair"><dt>{t('dyn.orders')}</dt><dd>{d.orders.filter(o => o.kind !== 'education').map(o => (o.title ? locAny(o.title) : o.code)).join(', ') || t('order.none')}</dd></div>
          {d.rx.length > 0 && <div className="kv__pair"><dt>{t('dyn.rx')}</dt><dd>{d.rx.map(r => r.line).join('; ')}</dd></div>}
          {asked.length > 0 && <div className="kv__pair"><dt>{t('dyn.complaints')}</dt><dd>{asked.map(f => `${loc(f.label)}: ${answerText(f, d.complaints!.answers[f.code] as never)}`).join('; ')}</dd></div>}
        </dl>
      )}
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" onClick={onDone}>{t('dyn.seen')}</Btn></div>
    </div>
  );
}

export function AdviceBlock({ id, version, onDone }: { id: string; version: number; onDone: () => void }) {
  return (
    <div className="stack" data-block="advice">
      <AdviceList id={id} version={version} />
      <RiskPreview id={id} version={version} />
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" onClick={onDone}>{t('advice.seen')}</Btn></div>
    </div>
  );
}

/** Bemorni oʻqitish mavzulari: qoidalar taklif qiladi (sababi bilan), hamshira belgilaydi. Shifokor rejasidan alohida saqlanadi. */
export function EducationBlock({ card, orders, setOrders, onDone }: { card: Card; orders: Order[]; setOrders: (o: Order[]) => void; onDone: () => void }) {
  const id = card.visit.id;
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  const catalog = useQuery({ queryKey: ['visits', id, 'catalog'], queryFn: () => get<CatalogItem[]>(`/api/visits/${id}/catalog`), staleTime: Infinity });
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(orders.filter(o => o.kind === 'education').map(o => o.code)));
  const [more, setMore] = useState(false);
  const save = useMutation({
    mutationFn: (codes: string[]) => put<Order[]>(`/api/visits/${id}/orders`, { items: codes.map(code => ({ kind: 'education', code })), education: true }),
    onSuccess: saved => { setOrders(saved); onDone(); },
  });
  if (sugg.isPending) return <Skeleton rows={3} />;
  if (sugg.isError) return <ErrorNote error={sugg.error} retry={() => void sugg.refetch()} />;
  const offered = sugg.data.filter(s => s.kind === 'education');
  const saved = orders.filter(o => o.kind === 'education' && !offered.some(s => s.code === o.code));
  const rest = (catalog.data ?? []).filter(c => c.kind === 'education' && !offered.some(s => s.code === c.code) && !saved.some(o => o.code === c.code));
  const toggle = (code: string, on: boolean) => setChosen(prev => { const next = new Set(prev); if (on) next.add(code); else next.delete(code); return next; });
  const row = (code: string, title: string, reasons: Reason[], own: boolean) => (
    <div key={code} className="suggest" data-topic={code}>
      <span className="check"><input type="checkbox" id={`edu-${code}`} checked={chosen.has(code)} onChange={e => toggle(code, e.target.checked)} /></span>
      <label htmlFor={`edu-${code}`} className="stack stack--tight">
        <span className="strong">{title}</span>
        {reasons.map((x, i) => <Why key={i} r={x} />)}
        {own && !reasons.length && <span className="small muted">{t('edu.own')}</span>}
      </label>
      <span />
    </div>
  );
  return (
    <div className="stack" data-block="education">
      {offered.length > 0
        ? <div className="row row--between"><p className="muted">{t('edu.lead')}</p><Btn level="secondary" id="edu-all" onClick={() => setChosen(new Set([...chosen, ...offered.map(s => s.code)]))}>{t('edu.all')}</Btn></div>
        : <p className="muted">{t('edu.none')}</p>}
      {offered.map(s => row(s.code, locAny(s.title) || s.code, s.reasons, false))}
      {saved.map(o => row(o.code, locAny(o.title) || o.code, o.reason ? [o.reason] : [], true))}
      {catalog.isError && <ErrorNote error={catalog.error} retry={() => void catalog.refetch()} />}
      {rest.length > 0 && (
        <section className="card card--list" aria-label={t('edu.more')}>
          <button type="button" className="list-row" id="edu-more" aria-expanded={more} onClick={() => setMore(m => !m)}>
            <Icon name={more ? 'down' : 'right'} sm /><span className="grow strong">{t('edu.more')}</span><span className="small muted">{t('edu.moreCount', { n: rest.length })}</span>
          </button>
          {more && <div className="stack stack--tight form__rows">{rest.map(c => row(c.code, locAny(c.title) || c.code, [], true))}</div>}
        </section>
      )}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" busy={save.isPending} onClick={() => save.mutate([...chosen])}>{t('edu.save', { n: chosen.size })}</Btn></div>
    </div>
  );
}

/* ───────── Shifokor: retseptlar (XPN boʻyicha) ───────── */
// Qidiruv kirill va lotin yozuvida bir xil ishlaydi: ikkalasi ham lotinga oʻgiriladi (реестрда savdo nomlari kirillda).
const TRANSLIT: Record<string, string> = Object.fromEntries(
  'а:a б:b в:v г:g д:d е:e ё:e ж:j з:z и:i й:i к:k л:l м:m н:n о:o п:p р:r с:s т:t у:u ф:f х:h ц:ts ч:ch ш:sh щ:sh ъ: ы:i ь: э:e ю:yu я:ya ў:o ғ:g қ:q ҳ:h'.split(' ').map(p => p.split(':') as [string, string]),
);
/* Kombinatsiyaning ikkinchi dorisi tayinlanmagan sabablari (server: record.SKIP_WHY). */
const SKIP_WHY: [string, Key][] = [['step', 'rx.skip.step'], ['frail', 'rx.skip.frail'], ['intol', 'rx.skip.intol'], ['stock', 'rx.skip.stock'], ['refuse', 'rx.skip.refuse']];
type RxItem = { code: string; dose: string; freq: number; days: number; amount?: number | null; reason?: Rx['reason'] };
/* Suyuq shakllar (bolalar uchun): suspenziya, sirop, tomchi — doza bir qabuldagi hajm bilan beriladi. */
const LIQUID_FORM: Record<string, Key> = { 'Susp.': 'rx.form.susp', 'Sir.': 'rx.form.sir', 'Gtt.': 'rx.form.gtt' };
const UNIT: Record<string, Key> = { ml: 'rx.unit.ml', gtt: 'rx.unit.gtt' };

/** Bir qabuldagi hajm: oʻnli son, maydondan chiqqanda saqlanadi (Enter — maydondan chiqish, ikki marta yuborilmaydi). */
function AmountField({ code, amount, unit, busy, onCommit }: { code: string; amount: number; unit: string; busy: boolean; onCommit: (v: number) => void }) {
  const [draft, setDraft] = useState(String(amount).replace('.', ','));
  const id = `rx-${code}-amount`;
  const commit = () => {
    const v = Number(draft.replace(',', '.'));
    if (!draft.trim() || !Number.isFinite(v) || v <= 0) { setDraft(String(amount).replace('.', ',')); return; }
    if (v !== amount) onCommit(v);
  };
  return (
    <span className="row">
      <input className="input input--rate" id={id} inputMode="decimal" autoComplete="off" disabled={busy} value={draft} aria-label={t('rx.amount')}
        onChange={e => setDraft(e.target.value)} onBlur={commit} onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur(); } }} />
      <span>{t(UNIT[unit] ?? 'rx.unit.ml')}</span>
    </span>
  );
}

/** Retsept: dori XPN boʻyicha tanlanadi, keyin ketma-ket — doza → kuniga necha marta → necha kun (katalogdagi odatiy qiymatlar belgilangan).
    Lotincha retsept qatorini server tuzadi; har oʻzgarishdan keyin saqlanadi va qator yangilanadi. */
export function RxBlock({ card, rx, setRx, onDone }: { card: Card; rx: Rx[]; setRx: (list: Rx[]) => void; onDone: () => void }) {
  const id = card.visit.id;
  const catalog = useQuery({ queryKey: ['visits', id, 'rx', 'catalog'], queryFn: () => get<RxCatalog>(`/api/visits/${id}/rx/catalog`), staleTime: Infinity });
  const [q, setQ] = useState('');
  const [nudge, setNudge] = useState(0);
  const qc = useQueryClient();
  const save = useMutation({ mutationFn: (items: RxItem[]) => put<Rx[]>(`/api/visits/${id}/rx`, { items }), onSuccess: list => { setRx(list); void qc.invalidateQueries({ queryKey: ['visits', id, 'suggestions'] }); } });
  // Tavsiya: qoidalar taklif qilgan dorilar — doza va sxema bilan, sababi va protokol sahifasi bilan; har biri alohida qoʻshiladi.
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  if (catalog.isPending) return <Skeleton rows={2} />;
  if (catalog.isError) return <ErrorNote error={catalog.error} retry={() => void catalog.refetch()} />;
  const items = catalog.data.items;
  const plain = (list: Rx[]): RxItem[] => list.map(r => ({ code: r.code, dose: r.dose, freq: r.freq, days: r.days, amount: r.amount ?? null, reason: r.reason ?? null }));
  const offers = (sugg.data ?? []).filter(x => x.kind === 'rx' && !rx.some(r => r.code === x.code));
  const asItem = (x: Suggestion): RxItem => {
    const why = x.reasons[0];
    return { code: x.code, dose: x.dose ?? '', freq: x.freq ?? 1, days: x.days ?? 0, reason: why ? { text: why.text, source: why.source, refs: why.refs ?? [] } : null };
  };
  const take = (...xs: Suggestion[]) => save.mutate([...plain(rx), ...xs.map(asItem)]);
  /* Kombinatsiya: qoida ikki dorini birga tavsiya qilgan, shifokor bittasini olgan — ikkinchisi tavsiyada qoladi.
     Uni qoʻshish yoki sababini bir bosishda belgilash kerak, aks holda kartada «ikki dori bilan boshlash» deb yozilib, bitta dori turadi. */
  const halfOf = (r: Rx) => r.reason?.skip ? [] : r.mates_missing ?? [];
  const addMates = (r: Rx) => {
    const ms = halfOf(r);
    const ofr = ms.map(m => offers.find(x => x.code === m.code));
    // Taklifda boʻlsa — uning dozasi va sababi bilan; boʻlmasa — katalogdagi odatiy doza, sababi — shu dori sababi (bitta qoida).
    save.mutate([...plain(rx), ...ms.map((m, i) => { const o = ofr[i]; if (o) return asItem(o); const it = items.find(x => x.code === m.code); return { code: m.code, dose: it?.doses[0] ?? '', freq: it?.freq_per_day ?? 1, days: it?.days ?? 0, reason: r.reason ? { text: r.reason.text, source: r.reason.source, refs: r.reason.refs ?? [] } : null }; })]);
  };
  const half = rx.filter(r => halfOf(r).length > 0);
  // «Xavfli» tekshiruvli dori (homiladorlik, KFT, oʻzaro taʼsir) bilan keyingi bosqichga oʻtilmaydi: kartochka silkinadi va koʻrinadigan joyga keladi.
  // Allergiyaning oʻz yoʻli bor: dorixona yozma sababsiz bermaydi (server ham xuddi shunday tekshiradi).
  const blocked = rx.filter(r => (r.checks ?? []).some(c => c.level === 'danger'));
  const finish = () => {
    if (!blocked.length && !half.length) return onDone();
    setNudge(n => n + 1);
    const cards = [...blocked, ...half].map(r => document.querySelector<HTMLElement>(`section[data-rx="${CSS.escape(r.code)}"]`)).filter((x): x is HTMLElement => !!x);
    cards[0]?.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    for (const el of cards) {
      if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
        el.animate([0, -10, 10, -8, 8, -4, 4, 0].map(x => ({ transform: `translateX(${x}px)` })), { duration: 500, easing: 'ease-in-out' });
      }
    }
  };
  const change = (code: string, patch: Partial<RxItem>) => save.mutate(plain(rx).map(r => (r.code === code ? { ...r, ...patch } : r)));
  const query = q.trim().toLowerCase();
  // Поиск: латинское и русское МНН, а также торговые названия из госреестра — выписывается всё равно МНН.
  const norm = (s: string) => [...s.toLowerCase()].map(c => TRANSLIT[c] ?? c).join('').replace(/[^a-z0-9]/g, '');
  const nq = norm(query);
  const tradeHit = (names: string[] = []) => names.find(n => norm(n).includes(nq));
  const found = query ? items.filter(i => !rx.some(r => r.code === i.code) && (norm(i.latin).includes(nq) || norm(locAny(i.title)).includes(nq) || tradeHit(i.reg?.trade))).slice(0, 8) : [];
  const outside = query.length >= 3 && found.length < 8 ? (catalog.data.unlisted ?? []).filter(u => norm(u.ru).includes(nq) || tradeHit(u.trade)).slice(0, 8 - found.length) : [];
  const freqText = (n: number) => (n ? t('rx.freq', { n }) : t('rx.freq.asNeeded'));
  const daysText = (n: number) => (n ? t('rx.days', { n }) : t('rx.days.long'));
  const seg = (code: string, part: string, label: string, value: string, options: { v: string; l: string }[], pick: (v: string) => void) => (
    <div className="qa" role="group" aria-label={label} data-rx-part={part}>
      <span>{label}</span>
      <span className="seg" role="radiogroup" aria-label={label}>
        {options.map((o, i) => (
          <span key={o.v} className="seg__pair">
            <input type="radio" name={`rx-${code}-${part}`} id={`rx-${code}-${part}-${i}`} checked={value === o.v} onChange={() => pick(o.v)} />
            <label htmlFor={`rx-${code}-${part}-${i}`}><Icon name="check" sm />{o.l}</label>
          </span>
        ))}
      </span>
    </div>
  );
  return (
    <div className="stack" data-block="rx">
      {offers.length > 0 && (
        <section className="stack stack--tight" aria-label={t('rx.offers')} id="rx-offers">
          <p className="label-caps">{t('rx.offers')}</p>
          <p className="small muted">{t('rx.offers.lead')}</p>
          {(() => {
            const pair = offers.filter(x => x.together?.some(c => offers.some(o => o.code === c)));
            const safe = pair.every(x => !(x.checks ?? []).some(c => c.level === 'danger'));
            return pair.length > 1 && safe ? (
              <div className="row" data-rx-combo={pair.map(x => x.code).join('+')}>
                <Btn level="primary" icon="plus" id="rx-take-all" busy={save.isPending} onClick={() => take(...pair)}>{t('rx.takeAll', { names: pair.map(x => x.latin ?? x.code).join(' + ') })}</Btn>
              </div>) : null;
          })()}
          {offers.map(x => {
            const stop = (x.checks ?? []).filter(c => c.level === 'danger');
            return (
              <article key={x.code} className="card stack stack--tight" data-rx-offer={x.code} data-mode={x.mode}>
                <div className="row row--between row--top">
                  <span className="stack stack--tight grow">
                    <span className="row"><Tag kind={x.mode === 'continue' ? undefined : 'info'} icon={x.mode === 'continue' ? 'refresh' : 'bulb'}>{t(RX_MODE[x.mode ?? 'start'] ?? 'rx.mode.start')}</Tag>
                      <span className="strong" lang="la">{x.latin}</span><span className="muted small">· {locAny(x.title)}</span></span>
                    <span><span lang="la" className="mono rx__line">{x.line}</span> <span>{loc(x.signa ?? null)}</span></span>
                  </span>
                  <Btn level="secondary" icon="plus" busy={save.isPending} why={stop.map(c => locAny(c.text))} whyLead={t('common.because')} onClick={() => take(x)}>{t('rx.add')}</Btn>
                </div>
                {(x.checks ?? []).map((c, i) => <CheckLine key={i} c={c} />)}
                <span className="stack stack--tight">{x.reasons.map((r, i) => <Why key={i} r={r} />)}</span>
              </article>
            );
          })}
        </section>
      )}
      <label className="field" htmlFor="rx-search">
        <span className="field__label">{t('rx.search')}</span>
        <span className="search search--full"><Icon name="search" /><input className="input" id="rx-search" type="search" autoComplete="off" placeholder={t('rx.search.ph')} value={q} onChange={e => setQ(e.target.value)} /></span>
        <span className="field__hint">{t('rx.search.hint')}</span>
      </label>
      {query && !found.length && !outside.length && <p className="muted">{t('rx.notFound')}</p>}
      {(found.length > 0 || outside.length > 0) && (
        <ul className="plain-list card card--list" id="rx-found">
          {found.map(i => {
            const trade = !norm(i.latin).includes(nq) && !norm(locAny(i.title)).includes(nq) ? tradeHit(i.reg?.trade) : undefined;
            return (
            <li key={i.code} className="list-row" data-rx={i.code}>
              <span className="grow stack stack--tight">
                <span><span className="strong" lang="la">{i.latin}</span> <span className="muted">· {locAny(i.title)}</span>{i.form && LIQUID_FORM[i.form] && <> <Tag icon="info">{t(LIQUID_FORM[i.form]!)}</Tag></>}</span>
                {trade && <span className="small muted" data-rx-trade>{t('rx.trade', { name: trade })}</span>}
              </span>
              <Btn level="secondary" icon="plus" busy={save.isPending} onClick={() => { setQ(''); save.mutate([...plain(rx), { code: i.code, dose: i.doses[0] ?? '', freq: i.freq_per_day ?? 1, days: i.days ?? 0 }]); }}>{t('rx.add')}</Btn>
            </li>
            );
          })}
          {outside.map(u => (
            <li key={`${u.atc}-${u.ru}`} className="list-row" data-rx-unlisted={u.atc}>
              <span className="grow stack stack--tight">
                <span><span className="strong">{u.ru}</span> <span className="muted small mono">{u.atc}</span></span>
                <span className="small muted">{t('rx.unlisted', { n: u.n })}{tradeHit(u.trade) ? ` · ${t('rx.trade', { name: tradeHit(u.trade)! })}` : ''}</span>
              </span>
              <Tag icon="info">{t('rx.unlisted.tag')}</Tag>
            </li>
          ))}
        </ul>
      )}
      {catalog.data.registry && <p className="small muted" data-rx-registry>{t('rx.registry', { date: catalog.data.registry.date, n: catalog.data.registry.records })}</p>}
      {!rx.length && <p className="muted">{t('rx.none')}</p>}
      {rx.map(r => {
        const item = items.find(i => i.code === r.code);
        const opts = (list: number[], cur: number, text: (n: number) => string) => [...new Set([...list, cur])].map(n => ({ v: String(n), l: text(n) }));
        return (
          <section key={r.code} className={`card stack${nudge && blocked.includes(r) ? ' card--blocked' : ''}`} data-rx={r.code} data-rx-blocked={blocked.includes(r) || undefined} aria-label={item?.latin ?? r.code}>
            <div className="row row--between">
              <h3><span lang="la">{item?.latin ?? r.code}</span> <span className="muted small">· {locAny(item?.title)}</span>{item?.form && LIQUID_FORM[item.form] && <> <Tag icon="info">{t(LIQUID_FORM[item.form]!)}</Tag></>}</h3>
              <Btn level="text" icon="close" busy={save.isPending} onClick={() => save.mutate(plain(rx).filter(x => x.code !== r.code))}>{t('common.remove')}</Btn>
            </div>
            {/* Suyuq shaklda konsentratsiya yoki qabul soni oʻzgarsa, hajm vazn boʻyicha qayta hisoblanadi (server). */}
            {seg(r.code, 'dose', r.unit ? t('rx.conc') : t('rx.dose'), r.dose, [...new Set([...(item?.doses ?? []), r.dose])].map(d => ({ v: d, l: d })), v => change(r.code, r.unit ? { dose: v, amount: null } : { dose: v }))}
            {r.unit && r.amount != null && (
              <div className="qa" role="group" aria-label={t('rx.amount')} data-rx-part="amount">
                <span>{t('rx.amount')}</span>
                <span className="row">
                  <AmountField key={`${r.amount}-${r.dose}`} code={r.code} amount={r.amount} unit={r.unit} busy={save.isPending} onCommit={v => change(r.code, { amount: v })} />
                  {r.suggest_amount != null && r.suggest_amount !== r.amount && (
                    <span data-rx-suggest={r.suggest_amount}><Btn level="text" icon="bulb" busy={save.isPending} onClick={() => change(r.code, { amount: r.suggest_amount })}>
                      {t('rx.amount.suggest', { n: String(r.suggest_amount).replace('.', ','), unit: t(UNIT[r.unit] ?? 'rx.unit.ml') })}</Btn></span>
                  )}
                </span>
              </div>
            )}
            {seg(r.code, 'freq', t('rx.freqLabel'), String(r.freq), opts(catalog.data.freq_options, r.freq, freqText), v => change(r.code, r.unit ? { freq: Number(v), amount: null } : { freq: Number(v) }))}
            {seg(r.code, 'days', t('rx.daysLabel'), String(r.days), opts(catalog.data.days_options, r.days, daysText), v => change(r.code, { days: Number(v) }))}
            <p data-rx-line><span lang="la" className="mono rx__line">{r.line}</span> <span>{loc(r.signa)}</span>{r.allergy && <> <Tag kind="danger" icon="alert">{t('ph.allergy', { a: r.allergy })}</Tag></>}</p>
            {(r.checks ?? []).map((c, i) => <CheckLine key={i} c={c} />)}
            {halfOf(r).length > 0 && (
              <div className="stack stack--tight" data-rx-half={r.code}>
                <Note kind={nudge ? 'danger' : 'warn'} title={t('rx.half', { names: halfOf(r).map(x => x.latin ?? x.code).join(', ') })} />
                <div className="row">
                  <Btn level="secondary" icon="plus" busy={save.isPending} onClick={() => addMates(r)}>{t('rx.half.add')}</Btn>
                  {SKIP_WHY.map(([w, k]) => <button key={w} type="button" className="chip" data-skip={w} disabled={save.isPending} onClick={() => change(r.code, { reason: { ...(r.reason ?? {}), skip: { codes: halfOf(r).map(x => x.code), why: w } } })}>{t(k)}</button>)}
                </div>
              </div>
            )}
            {r.reason?.skip && <p className="small muted" data-rx-skipped={r.reason.skip.why}>{t('rx.skipped', { names: (r.reason.skip.names ?? r.reason.skip.codes).join(', '), why: t(SKIP_WHY.find(([w]) => w === r.reason?.skip?.why)?.[1] ?? 'rx.skip.step') })}</p>}
            {r.reason?.text && <p className="small muted" data-rx-why>{t('rx.why', { text: typeof r.reason.text === 'string' ? r.reason.text : locAny(r.reason.text) })}</p>}
            {r.reason?.refs && r.reason.refs.length > 0 && <RefLinks refs={r.reason.refs} />}
          </section>
        );
      })}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {nudge > 0 && half.length > 0 && !blocked.length && <Note kind="danger" title={t('rx.half.stop')} />}
      {nudge > 0 && blocked.length > 0 && <Note kind="danger" title={t('rx.blocked', { names: blocked.map(r => items.find(i => i.code === r.code)?.latin ?? r.code).join(', ') })} />}
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" busy={save.isPending} onClick={finish}>{rx.length ? t('rx.save', { n: rx.length }) : t('rx.skip')}</Btn></div>
    </div>
  );
}
