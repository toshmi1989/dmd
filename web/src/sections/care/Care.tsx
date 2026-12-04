import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { loc, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { CareCard, CareEvent, Nosology, Outreach, Vacc, VacPlan } from '../../lib/care';
import { fmtDate } from '../../lib/format';
import type { Patient } from '../../lib/visits';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Select, Skeleton, Status, Tag } from '../../ui/kit';

/* Hamrohlik: ish roʻyxati (patronaj, dispanser, emlash), bemor kuzatuv kartasi (homiladorlik, dispanser, emlash), sayyor xizmat. Muddatlar — maʼlumotnomalardan. */

const KIND: Record<string, string> = { patronage: 'care.kind.patronage', dispensary: 'care.kind.dispensary', vaccination: 'care.kind.vaccination' };
const REASONS = ['unreachable', 'refused', 'moved', 'hospitalized', 'other'] as const;
const RS = { unreachable: 'care.reason.unreachable', refused: 'care.reason.refused', moved: 'care.reason.moved', hospitalized: 'care.reason.hospitalized', other: 'care.reason.other' } as const;
const STATE_K = { planned: 'care.state.planned', done: 'care.state.done', missed: 'care.state.missed', cancelled: 'care.state.cancelled' } as const;
const RISK_K = { none: 'care.risk.none', low: 'care.risk.low', medium: 'care.risk.medium', high: 'care.risk.high' } as const;
const VST_K = { done: 'care.vstate.done', refused: 'care.vstate.refused', exempt: 'care.vstate.exempt' } as const;
const VP_K = { done: 'care.vstate.done', refused: 'care.vstate.refused', exempt: 'care.vstate.exempt', overdue: 'care.vplan.overdue', soon: 'care.vplan.soon', planned: 'care.vplan.planned' } as const;
const VP_KIND = { done: 'ok', refused: 'warn', exempt: 'warn', overdue: 'danger', soon: 'info', planned: 'info' } as const;
const iso = (d: Date) => d.toISOString().slice(0, 10);

function EventRow({ e, patientLine }: { e: CareEvent; patientLine: boolean }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<'done' | 'miss'>('done');
  const [risk, setRisk] = useState('');
  const [notes, setNotes] = useState('');
  const [next, setNext] = useState('');
  const [reason, setReason] = useState('unreachable');
  const refresh = () => { setOpen(false); void qc.invalidateQueries({ queryKey: ['care'] }); };
  const done = useMutation({ mutationFn: () => post(`/api/care/events/${e.id}/done`, { risk: risk || null, notes, next_on: next || null }), onSuccess: refresh });
  const miss = useMutation({ mutationFn: () => post(`/api/care/events/${e.id}/miss`, { reason, notes }), onSuccess: refresh });
  const err = done.error ?? miss.error;
  return (
    <li className="stack stack--tight card" data-event={e.code} data-state={e.state} data-overdue={e.overdue ? 'true' : 'false'}>
      <div className="row row--between">
        <span className="stack stack--tight"><span className="strong">{patientLine && e.patient ? `${e.patient.full_name} · ` : ''}{e.label}</span>
          <span className="small muted">{t(KIND[e.kind] as 'care.kind.patronage')} · {fmtDate(e.due_date)}</span></span>
        <span className="row">{e.overdue && <Status kind="danger">{t('care.overdue')}</Status>}<Status kind={e.state === 'done' ? 'ok' : e.state === 'missed' ? 'warn' : 'info'}>{t(STATE_K[e.state])}</Status>
          {e.risk && <Tag kind={e.risk === 'high' ? 'danger' : e.risk === 'medium' ? 'warn' : 'ok'}>{t(RISK_K[e.risk as keyof typeof RISK_K] ?? 'care.risk.none')}</Tag>}
          {e.state === 'planned' && <Btn level="secondary" icon="right" onClick={() => setOpen(!open)}>{t('care.act')}</Btn>}</span>
      </div>
      {open && (
        <div className="stack stack--tight" data-event-form>
          <Seg name={`mode-${e.id}`} label={t('care.act')} value={mode} onChange={v => setMode(v as 'done' | 'miss')} options={[{ v: 'done', l: t('care.done') }, { v: 'miss', l: t('care.miss') }]} />
          {mode === 'done' ? <>
            {e.kind === 'patronage' && <Select id={`rk-${e.id}`} label={t('care.risk')} value={risk} onChange={setRisk} options={[{ v: '', l: '—' }, { v: 'none', l: t('care.risk.none') }, { v: 'medium', l: t('care.risk.medium') }, { v: 'high', l: t('care.risk.high') }]} />}
            <Field id={`nt-${e.id}`} label={t('care.notes')} value={notes} onChange={setNotes} />
            {(risk === 'medium' || e.kind === 'dispensary') && <Field id={`nx-${e.id}`} type="date" label={t(risk === 'medium' ? 'care.nextRequired' : 'care.next')} value={next} onChange={setNext} />}
            <div className="row"><Btn level="primary" icon="check" busy={done.isPending} onClick={() => done.mutate()}>{t('care.save')}</Btn></div></>
            : <>
              <Select id={`rs-${e.id}`} label={t('care.reason')} value={reason} onChange={setReason} options={REASONS.map(r => ({ v: r, l: t(RS[r]) }))} />
              <Field id={`mn-${e.id}`} label={t('care.notes')} value={notes} onChange={setNotes} />
              <div className="row"><Btn level="secondary" busy={miss.isPending} onClick={() => miss.mutate()}>{t('care.save')}</Btn></div></>}
          {err && <Note kind="danger" title={errorText(err)} />}
        </div>)}
    </li>
  );
}

export function CareWork({ wp }: { wp: Workplace }) {
  void wp;
  const [kind, setKind] = useState('');
  const [days, setDays] = useState('14');
  const list = useQuery({ queryKey: ['care', 'work', kind, days], queryFn: () => get<CareEvent[]>(`/api/care/worklist?days=${days}${kind ? `&kind=${kind}` : ''}`) });
  return (
    <>
      <h1>{t('screen.careWork')}</h1>
      <p className="muted">{t('care.lead')}</p>
      <div className="row">
        <Seg name="care-kind" label={t('care.kind')} value={kind} onChange={setKind} options={[{ v: '', l: t('links.all') }, { v: 'patronage', l: t('care.kind.patronage') }, { v: 'dispensary', l: t('care.kind.dispensary') }, { v: 'vaccination', l: t('care.kind.vaccination') }]} />
        <Seg name="care-days" label={t('care.period')} value={days} onChange={setDays} options={[{ v: '7', l: t('pilot.days', { n: 7 }) }, { v: '14', l: t('pilot.days', { n: 14 }) }, { v: '30', l: t('pilot.days', { n: 30 }) }]} />
      </div>
      {list.isPending ? <Skeleton rows={4} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
        : !list.data.length ? <Empty icon="calendar" title={t('screen.careWork')} text={t('care.empty')} />
        : <ul className="plain-list stack" id="care-list">{list.data.map(e => <EventRow key={e.id} e={e} patientLine />)}</ul>}
    </>
  );
}

function Pregnancy({ card }: { card: CareCard }) {
  const qc = useQueryClient();
  const active = card.pregnancies.find(g => g.state === 'active');
  const [weeks, setWeeks] = useState('');
  const [risk, setRisk] = useState('low');
  const [on, setOn] = useState('');
  const [child, setChild] = useState('');
  const [sex, setSex] = useState('f');
  const refresh = () => void qc.invalidateQueries({ queryKey: ['care'] });
  const reg = useMutation({ mutationFn: () => post(`/api/care/patient/${card.patient.id}/pregnancy`, { weeks: Number(weeks), risk }), onSuccess: refresh });
  const del = useMutation({ mutationFn: () => post(`/api/care/pregnancy/${active!.id}/deliver`, { on, discharge_on: on, outcome: 'tugʻruq', ...(child ? { child_name: child, child_sex: sex } : {}) }), onSuccess: refresh });
  if (card.patient.sex !== 'f') return null;
  return (
    <section className="card stack stack--tight" data-block="pregnancy" aria-label={t('care.pregnancy')}><h3>{t('care.pregnancy')}</h3>
      {active ? <>
        <p data-pregnancy="active">{t('care.pregnancy.now', { w: active.weeks_now ?? 0, edd: fmtDate(active.edd) })} {active.late && <Status kind="warn">{t('care.late')}</Status>}</p>
        <Field id="dl-on" type="date" label={t('care.deliveredOn')} value={on} onChange={setOn} /><Field id="dl-child" label={t('care.childName')} value={child} onChange={setChild} />
        {child && <Select id="dl-sex" label={t('care.childSex')} value={sex} onChange={setSex} options={[{ v: 'f', l: 'f' }, { v: 'm', l: 'm' }]} />}
        {del.isError && <Note kind="danger" title={errorText(del.error)} />}
        <div className="row"><Btn level="secondary" id="dl-save" busy={del.isPending} why={on ? [] : [t('care.deliveredOn')]} whyLead={t('common.because')} onClick={() => del.mutate()}>{t('care.deliver')}</Btn></div></>
        : <>
          <div className="row"><Field id="pg-weeks" label={t('care.weeks')} value={weeks} onChange={setWeeks} inputMode="numeric" pattern={/^\d{0,2}$/} />
            <Select id="pg-risk" label={t('care.pregRisk')} value={risk} onChange={setRisk} options={[{ v: 'low', l: t('care.risk.low') }, { v: 'medium', l: t('care.risk.medium') }, { v: 'high', l: t('care.risk.high') }]} /></div>
          {reg.isError && <Note kind="danger" title={errorText(reg.error)} />}
          <div className="row"><Btn level="secondary" id="pg-save" busy={reg.isPending} why={weeks ? [] : [t('care.weeks')]} whyLead={t('common.because')} onClick={() => reg.mutate()}>{t('care.registerPregnancy')}</Btn></div></>}
    </section>
  );
}

function Dispensary({ card, canEnrol }: { card: CareCard; canEnrol: boolean }) {
  const qc = useQueryClient();
  const reg = useQuery({ queryKey: ['care', 'registry'], queryFn: () => get<{ items: Nosology[] }>('/api/care/dispensary/registry'), staleTime: 600_000 });
  const [nos, setNos] = useState('');
  const [basis, setBasis] = useState('');
  const [why, setWhy] = useState<Record<string, string>>({});
  const refresh = () => void qc.invalidateQueries({ queryKey: ['care'] });
  const enrol = useMutation({ mutationFn: () => post(`/api/care/patient/${card.patient.id}/dispensary`, { nosology: nos, basis }), onSuccess: () => { setBasis(''); refresh(); } });
  const exit = useMutation({ mutationFn: (id: string) => post(`/api/care/dispensary/${id}/exit`, { reason: why[id] ?? '' }), onSuccess: refresh });
  const title = (c: string) => { const n = reg.data?.items.find(x => x.code === c); return n ? `${n.no}. ${loc(n.title)} (${n.icd.join(', ')})` : c; };
  return (
    <section className="card stack stack--tight" data-block="dispensary" aria-label={t('care.dispensary')}><h3>{t('care.dispensary')}</h3>
      {card.dispensary.single_plan && <Note kind="info" title={t('care.singlePlan')} />}
      <ul className="plain-list stack stack--tight">{card.dispensary.items.map(d => (
        <li key={d.id} className="stack stack--tight" data-disp={d.nosology} data-state={d.state}>
          <span className="row"><span className="strong">{title(d.nosology)}</span><Tag kind="info">{t('care.perYear', { n: d.per_year })}</Tag><Status kind={d.state === 'active' ? 'ok' : 'warn'}>{t(d.state === 'active' ? 'care.disp.active' : 'care.disp.exited')}</Status></span>
          <span className="small muted">{fmtDate(d.started_on)} · {d.basis}{d.exit_reason ? ` · ${d.exit_reason}` : ''}</span>
          {canEnrol && d.state === 'active' && <div className="row"><Field id={`ex-${d.id}`} label={t('care.exitReason')} value={why[d.id] ?? ''} onChange={v => setWhy({ ...why, [d.id]: v })} /><Btn level="text" busy={exit.isPending} onClick={() => exit.mutate(d.id)}>{t('care.exit')}</Btn></div>}
        </li>))}</ul>
      {canEnrol ? <>
        <Select id="ds-nos" label={t('care.nosology')} value={nos} onChange={setNos} options={[{ v: '', l: '—' }, ...(reg.data?.items ?? []).map(n => ({ v: n.code, l: `${n.no}. ${loc(n.title)} · ${n.icd.join(', ')}` }))]} />
        <Field id="ds-basis" label={t('care.basis')} value={basis} onChange={setBasis} />
        {(enrol.isError || exit.isError) && <Note kind="danger" title={errorText(enrol.error ?? exit.error)} />}
        <div className="row"><Btn level="secondary" id="ds-save" busy={enrol.isPending} why={[!nos && t('care.nosology'), basis.trim().length < 5 && t('care.basis')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => enrol.mutate()}>{t('care.enrol')}</Btn></div></>
        : <p className="small muted">{t('care.doctorOnly')}</p>}
    </section>
  );
}

function Vaccines({ card }: { card: CareCard }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['care', 'vaccines'], queryFn: () => get<{ code: string; title: { ru?: string; uz?: string } }[]>('/api/care/vaccines'), staleTime: 600_000 });
  const [f, setF] = useState({ vaccine: '', state: 'done', dose: '1', given: iso(new Date()), series: '', expiry: '', reason: '', review: '', consent: false });
  const rec = useMutation({ mutationFn: () => post<Vacc[]>(`/api/care/patient/${card.patient.id}/vaccination`, { vaccine: f.vaccine, state: f.state, dose_no: Number(f.dose) || 1, ...(f.state === 'done' ? { given_on: f.given, series: f.series, expiry: f.expiry || null, consent: f.consent } : { reason: f.reason, review_on: f.review || null }) }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['care'] }) });
  const pick = (x: VacPlan) => setF({ ...f, vaccine: x.vaccine, dose: String(x.dose_no), state: 'done' });
  return (
    <section className="card stack stack--tight" data-block="vaccination" aria-label={t('care.vaccination')}><h3>{t('care.vaccination')}</h3>
      {card.vac_plan.length > 0 && (
        <div className="stack stack--tight" id="vac-plan">
          <h4>{t('care.vplan')}</h4>
          {card.vac_calendar.draft && <Note kind="warn" title={t('care.vplan.draft')}>{card.vac_calendar.basis?.ref ?? ''}</Note>}
          <div className="scroll-x"><table className="table">
            <thead><tr><th scope="col">{t('care.vplan.due')}</th><th scope="col">{t('care.vaccine')}</th><th scope="col">{t('care.vstate')}</th><th scope="col"><span className="visually-hidden">{t('care.record')}</span></th></tr></thead>
            <tbody>{card.vac_plan.map(x => (
              <tr key={`${x.vaccine}-${x.dose_no}`} data-dose={x.label} data-state={x.state}>
                <td>{fmtDate(x.due)}</td>
                <td><span className="strong">{x.label}</span> <span className="small muted">{loc(x.title)}</span></td>
                <td><Status kind={VP_KIND[x.state]}>{t(VP_K[x.state])}</Status>{x.given_on ? <span className="small muted"> {fmtDate(x.given_on)}</span> : null}</td>
                <td>{(x.state === 'overdue' || x.state === 'soon') && <Btn level="text" onClick={() => pick(x)}>{t('care.vplan.fill')}</Btn>}</td>
              </tr>))}</tbody>
          </table></div>
        </div>)}
      <ul className="plain-list stack stack--tight">{card.vaccinations.map(v => <li key={v.id} className="small" data-vacc={v.vaccine}><span className="strong">{v.vaccine}</span> · {t(VST_K[v.state])} · {v.given_on ? fmtDate(v.given_on) : v.review_on ? `${t('care.reviewOn')} ${fmtDate(v.review_on)}` : ''}{v.series ? ` · ${v.series}` : ''}</li>)}</ul>
      <div className="row">
        <Select id="vc-v" label={t('care.vaccine')} value={f.vaccine} onChange={v => setF({ ...f, vaccine: v })} options={[{ v: '', l: '—' }, ...(list.data ?? []).map(x => ({ v: x.code, l: loc(x.title) }))]} />
        <Select id="vc-s" label={t('care.vstate')} value={f.state} onChange={v => setF({ ...f, state: v })} options={[{ v: 'done', l: t('care.vstate.done') }, { v: 'refused', l: t('care.vstate.refused') }, { v: 'exempt', l: t('care.vstate.exempt') }]} />
        <Field id="vc-d" label={t('care.dose')} value={f.dose} onChange={v => setF({ ...f, dose: v })} inputMode="numeric" />
      </div>
      {f.state === 'done' ? <div className="row"><Field id="vc-on" type="date" label={t('care.givenOn')} value={f.given} onChange={v => setF({ ...f, given: v })} /><Field id="vc-ser" label={t('care.series')} value={f.series} onChange={v => setF({ ...f, series: v })} mono /><Field id="vc-exp" type="date" label={t('care.expiry')} value={f.expiry} onChange={v => setF({ ...f, expiry: v })} />
        <label className="row" htmlFor="vc-consent"><input type="checkbox" id="vc-consent" checked={f.consent} onChange={e => setF({ ...f, consent: e.target.checked })} /><span>{t('care.consent')}</span></label></div>
        : <div className="row"><Field id="vc-rs" label={t('care.reason')} value={f.reason} onChange={v => setF({ ...f, reason: v })} />{f.state === 'exempt' && <Field id="vc-rv" type="date" label={t('care.reviewOn')} value={f.review} onChange={v => setF({ ...f, review: v })} />}</div>}
      {rec.isError && <Note kind="danger" title={errorText(rec.error)} />}
      <div className="row"><Btn level="secondary" id="vc-save" busy={rec.isPending} why={f.vaccine ? [] : [t('care.vaccine')]} whyLead={t('common.because')} onClick={() => rec.mutate()}>{t('care.record')}</Btn></div>
    </section>
  );
}

export function CarePatient({ wp }: { wp: Workplace }) {
  const [q, setQ] = useState('');
  const [params, setParams] = useSearchParams();      // «Mening uchastkam»dan: ?p=<bemor> — karta darhol ochiladi
  const [sel, setSelRaw] = useState<string | null>(params.get('p'));
  const setSel = (id: string | null) => { setSelRaw(id); if (!id && params.has('p')) setParams({}, { replace: true }); };
  const found = useQuery({ queryKey: ['care', 'find', q], queryFn: () => get<{ items: Patient[] }>(`/api/patients?q=${encodeURIComponent(q)}`), enabled: q.trim().length >= 2 });
  const card = useQuery({ queryKey: ['care', 'card', sel], queryFn: () => get<CareCard>(`/api/care/patient/${sel}`), enabled: !!sel });
  const qc = useQueryClient();
  const plan = useMutation({ mutationFn: () => post(`/api/care/patient/${sel}/child-plan`), onSuccess: () => void qc.invalidateQueries({ queryKey: ['care'] }) });
  return (
    <>
      <h1>{t('screen.carePatient')}</h1>
      <Field id="cp-q" label={t('care.find')} value={q} onChange={setQ} />
      {found.data && !sel && <ul className="plain-list card card--list" id="cp-found">{found.data.items.map(x => <li key={x.id} className="list-row"><span className="grow">{x.full_name} · {t('patient.ageValue', { n: x.age })}</span><Btn level="secondary" icon="right" onClick={() => setSel(x.id)}>{t('cn.open')}</Btn></li>)}</ul>}
      {sel && (card.isPending ? <Skeleton rows={4} /> : card.isError ? <ErrorNote error={card.error} retry={() => void card.refetch()} /> : (
        <div className="stack" data-care-card={sel}>
          <div className="row row--between"><h2>{card.data.patient.full_name}, {t('patient.ageValue', { n: card.data.patient.age })}</h2><Btn level="text" onClick={() => setSel(null)}>{t('care.other')}</Btn></div>
          {card.data.patient.age < 6 && <div className="row"><Btn level="secondary" id="cp-childplan" busy={plan.isPending} onClick={() => plan.mutate()}>{t('care.childPlan')}</Btn></div>}
          <Pregnancy card={card.data} />
          <Dispensary card={card.data} canEnrol={wp.permissions.includes('care.dispensary')} />
          <Vaccines card={card.data} />
          <section className="stack stack--tight" aria-label={t('care.schedule')}><h3>{t('care.schedule')}</h3>
            {card.data.events.length === 0 ? <p className="muted small">{t('care.empty')}</p> : <ul className="plain-list stack">{card.data.events.map(e => <EventRow key={e.id} e={e} patientLine={false} />)}</ul>}</section>
        </div>))}
    </>
  );
}

export function OutreachScreen({ wp }: { wp: Workplace }) {
  const qc = useQueryClient();
  const month = new Date().toISOString().slice(0, 7);
  const data = useQuery({ queryKey: ['care', 'outreach', month], queryFn: () => get<Outreach>(`/api/care/outreach/month?month=${month}`) });
  const [f, setF] = useState({ day: '', mahalla: '', staff: '', order: '', reason: 'distance' });
  const [served, setServed] = useState<Record<string, string>>({});
  const node = wp.node?.id ?? '';
  const plan = useMutation({ mutationFn: () => post('/api/care/outreach', { node_id: node, day: f.day, mahalla: f.mahalla, staff: f.staff.split(',').map(x => x.trim()).filter(Boolean), reason: f.reason, order_no: f.order }), onSuccess: () => { setF({ ...f, mahalla: '' }); void qc.invalidateQueries({ queryKey: ['care'] }); } });
  const report = useMutation({ mutationFn: (id: string) => post(`/api/care/outreach/${id}/report`, { served: Number(served[id] ?? 0) }), onSuccess: () => void qc.invalidateQueries({ queryKey: ['care'] }) });
  return (
    <>
      <h1>{t('screen.outreach')}</h1>
      <p className="muted">{t('out.lead')}</p>
      {data.data && <div className="row" id="out-summary"><Status kind={data.data.meets_minimum ? 'ok' : 'warn'}>{t('out.count', { done: data.data.done, min: data.data.min_required })}</Status><span className="small muted">{t('out.served', { n: data.data.served })}</span></div>}
      <section className="card stack stack--tight" aria-label={t('out.plan')}><h3>{t('out.plan')}</h3>
        <div className="row"><Field id="out-day" type="date" label={t('out.day')} value={f.day} onChange={v => setF({ ...f, day: v })} /><Field id="out-mah" label={t('out.mahalla')} value={f.mahalla} onChange={v => setF({ ...f, mahalla: v })} /></div>
        <div className="row"><Field id="out-staff" label={t('out.staff')} value={f.staff} onChange={v => setF({ ...f, staff: v })} /><Field id="out-order" label={t('out.order')} value={f.order} onChange={v => setF({ ...f, order: v })} />
          <Select id="out-reason" label={t('out.reason')} value={f.reason} onChange={v => setF({ ...f, reason: v })} options={[{ v: 'distance', l: t('out.reason.distance') }, { v: 'vacancy', l: t('out.reason.vacancy') }]} /></div>
        {plan.isError && <Note kind="danger" title={errorText(plan.error)} />}
        <div className="row"><Btn level="secondary" id="out-save" icon="plus" busy={plan.isPending} why={[!f.day && t('out.day'), !f.mahalla.trim() && t('out.mahalla'), !f.staff.trim() && t('out.staff'), !node && t('out.node')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => plan.mutate()}>{t('out.add')}</Btn></div></section>
      <ul className="plain-list stack">{(data.data?.items ?? []).map(o => (
        <li key={o.id} className="card stack stack--tight" data-trip={o.id} data-state={o.state}>
          <span className="row row--between"><span className="strong">{fmtDate(o.day)} · {o.mahalla}</span><Status kind={o.state === 'done' ? 'ok' : 'info'}>{t(o.state === 'done' ? 'out.done' : 'out.planned')}</Status></span>
          <span className="small muted">{o.staff.join(', ')}{o.order_no ? ` · ${o.order_no}` : ''}</span>
          {o.state === 'planned' ? <div className="row"><Field id={`sv-${o.id}`} label={t('out.servedField')} value={served[o.id] ?? ''} onChange={v => setServed({ ...served, [o.id]: v })} inputMode="numeric" pattern={/^\d{0,4}$/} />
            <Btn level="secondary" icon="check" busy={report.isPending} why={served[o.id] ? [] : [t('out.servedField')]} whyLead={t('common.because')} onClick={() => report.mutate(o.id)}>{t('out.report')}</Btn></div>
            : <span className="small">{t('out.served', { n: o.report?.served ?? 0 })}</span>}
        </li>))}</ul>
    </>
  );
}
