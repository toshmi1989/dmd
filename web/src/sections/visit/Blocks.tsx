import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useDeferredValue, useEffect, useState } from 'react';
import { loc, locAny, t, type Key } from '../../i18n';
import { ApiError, del, errorText, get, post, put } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import type { Attention, Card, Dx, DxFound, Order, Reason, Signed, Suggestion } from '../../lib/visits';
import type { Field, FormDesc } from '../../lib/forms';
import { Icon } from '../../ui/Icon';
import { answerText } from './FormView';
import { Btn, Confirm, Empty, ErrorNote, Note, Skeleton, Status, Tag, Tick } from '../../ui/kit';

/* Shifokor kartasidagi bloklar (card.steps[].block): tashxis, reja, imzo. Hamshira maʼlumotlaridan «eʼtibor bering» roʻyxati. */

/** Maydon tavsifini topuvchi: «eʼtibor bering» qatoridagi xom qiymatni (kod) oʻqiladigan javobga aylantirish uchun. */
export type FieldLookup = (form: string, field: string) => Field | undefined;
export const lookupIn = (forms: { code: string; form?: FormDesc }[]): FieldLookup => (form, field) => forms.find(f => f.code === form)?.form?.fields.find(x => x.code === field);

export const attentionText = (a: Attention, lookup?: FieldLookup): string => {
  const v = a.value;
  const field = a.field && lookup ? lookup(a.form, a.field) : undefined;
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
  const error = add.error ?? remove.error;
  // Qoidalardan kelgan tashxis tavsiyalari (kind: dx) — sababi bilan; rejaga (orders) yuborilmaydi.
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  const hints = (sugg.data ?? []).filter(s => s.kind === 'dx' && !dx.some(d => d.code === s.code));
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
                <span className="grow stack stack--tight"><span>{locAny(h.title)}</span>{h.reasons.map((r, i) => <span key={i} className="small muted">{reasonText(r)}</span>)}</span>
                <Btn level="secondary" icon="plus" busy={add.isPending} onClick={() => add.mutate(h.code)}>{t('dx.add')}</Btn>
              </li>
            ))}
          </ul>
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
                <span className={`dx-code${d.allowed ? '' : ' muted'}`}>{d.code}</span>
                <span className={`grow${d.allowed ? '' : ' muted'}`}>{locAny(d.title)}</span>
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
                <li key={d.code} className="list-row" data-dx={d.code}>
                  <span className="dx-code">{d.code}</span><span className="grow">{locAny(d.title)}</span>
                  <Btn level="text" icon="close" busy={remove.isPending} onClick={() => remove.mutate(d.code)}>{t('common.remove')}</Btn>
                </li>
              ))}
            </ul>}
      </div>
      <div className="row row--top"><Btn level="primary" id="primary" icon="check" why={dx.length ? [] : [t('dx.why')]} whyLead={t('common.because')} onClick={onDone}>{t('dx.confirm')}</Btn></div>
    </div>
  );
}

const SEX_WORD: Record<string, Key> = { f: 'patient.sex.f', m: 'patient.sex.m' };
export function reasonText(r: Reason): string {
  if (r.kind === 'screening') return t('order.why.screening', { sex: r.sex ? t(SEX_WORD[r.sex] ?? 'patient.sex.f').toLowerCase() : '', age: r.age ?? '' });
  const text = typeof r.text === 'string' ? r.text : locAny(r.text);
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

/** Reja: taklif qilingan tekshiruv va yoʻllanmalar — har biri sababi bilan va alohida qabul qilinadi. */
export function PlanBlock({ card, orders, setOrders, onDone }: { card: Card; orders: Order[]; setOrders: (o: Order[], titles: Record<string, string>) => void; onDone: () => void }) {
  const id = card.visit.id;
  const qc = useQueryClient();
  const sugg = useQuery({ queryKey: ['visits', id, 'suggestions'], queryFn: () => get<Suggestion[]>(`/api/visits/${id}/suggestions`), gcTime: 0 });
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(orders.map(key)));
  const save = useMutation({
    mutationFn: (items: { kind: string; code: string }[]) => put<Order[]>(`/api/visits/${id}/orders`, { items }),
    onSuccess: saved => { setOrders(saved, Object.fromEntries((sugg.data ?? []).map(x => [x.code, loc(x.title) || x.code]))); void qc.invalidateQueries({ queryKey: ['visits', id, 'suggestions'] }); onDone(); },
  });
  if (sugg.isPending) return <Skeleton rows={3} />;
  if (sugg.isError) return <ErrorNote error={sugg.error} retry={() => void sugg.refetch()} />;
  // Avval saqlangan, lekin endi taklifda yoʻq tayinlov ham roʻyxatda qoladi — sababi bilan birga saqlangan.
  const rows: { kind: string; code: string; title: string; reasons: Reason[] }[] = [
    ...sugg.data.filter(s => s.kind !== 'dx').map(s => ({ kind: s.kind, code: s.code, title: loc(s.title) || s.code, reasons: s.reasons })),
    ...orders.filter(o => o.kind !== 'dx' && !sugg.data.some(s => key(s) === key(o))).map(o => ({ kind: o.kind, code: o.code, title: o.code, reasons: o.reason ? [o.reason] : [] })),
  ];
  const toggle = (k: string, on: boolean) => setChosen(prev => { const next = new Set(prev); if (on) next.add(k); else next.delete(k); return next; });
  const kinds = [...GROUPS, ...[...new Set(rows.map(r => r.kind))].filter(k => !GROUPS.some(g => g.kind === k)).map(kind => ({ kind, label: 'order.group.other' as Key }))];
  return (
    <div className="stack" data-block="plan">
      {!rows.length ? <Empty icon="flask" title={t('order.empty.title')} text={t('order.empty.text')} />
        : <>
            <div className="row row--between"><p className="muted">{t('order.lead')}</p>
              <Btn level="secondary" id="plan-accept" onClick={() => setChosen(new Set([...chosen, ...sugg.data.filter(s => s.kind !== 'dx').map(key)]))}>{t('order.accept')}</Btn></div>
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
                          {r.reasons.map((x, i) => <span key={i} className="small muted" data-reason={x.kind}>{reasonText(x)}</span>)}
                        </label>
                        <span className="row">{r.reasons.filter(x => x.kind === 'screening').slice(0, 1).map((x, i) => <Basis key={i} r={x} />)}</span>
                      </div>
                    );
                  })}
                </section>
              );
            })}
          </>}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      <div className="row row--top">
        <Btn level="primary" id="primary" icon="check" busy={save.isPending} onClick={() => save.mutate(rows.filter(r => chosen.has(key(r))).map(r => ({ kind: r.kind, code: r.code })))}>
          {t('order.save', { n: rows.filter(r => chosen.has(key(r))).length })}
        </Btn>
      </div>
    </div>
  );
}

/** Tasdiqlash va imzo: chapda topilmalar, oʻngda tashxis va reja. Imzo qaytarilmaydi — joyida tasdiqlash. */
export function SignBlock({ card, dx, orders, orderTitle, findings, blockers, onSigned, onNotReady }: {
  card: Card; dx: Dx[]; orders: Order[]; orderTitle: (code: string) => string; findings: string[]; blockers: { text: string; go: () => void }[]; onSigned: (s: Signed) => void; onNotReady: (step: string) => void;
}) {
  const sign = useMutation({ mutationFn: () => post<Signed>(`/api/visits/${card.visit.id}/sign`), onSuccess: onSigned });
  useEffect(() => {
    const e = sign.error;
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
        <section className="card stack stack--tight" aria-label={t('confirm.dx')}>
          <p className="label-caps">{t('confirm.dx')}</p>
          {!dx.length ? <p className="muted">{t('dx.none')}</p> : <ul className="plain-list dx-list">{dx.map(d => <li key={d.code} className="row"><span className="dx-code">{d.code}</span><span>{locAny(d.title)}</span></li>)}</ul>}
          <p className="label-caps">{t('confirm.plan')}</p>
          {!orders.length ? <p className="muted">{t('order.none')}</p> : <p>{orders.map(o => orderTitle(o.code)).join(', ')}</p>}
        </section>
      </div>
      {sign.isError && <Note kind="danger" title={errorText(sign.error)} />}
      <Confirm level="primary" id="primary" icon="lock" label={t('confirm.sign')} question={`${t('confirm.ask')} ${t('confirm.askText')}`} yes={t('confirm.yes')} busy={sign.isPending}
        whyLinks={blockers} whyLead={t('common.missing')} onYes={() => sign.mutate()} />
    </div>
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
      <div className="row"><Btn level="primary" id="primary" icon="right" onClick={onLeave}>{t('visit.backToQueue')}</Btn></div>
    </div>
  );
}
