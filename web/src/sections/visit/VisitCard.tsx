import { PatientResults } from '../lab/Results';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { loc, locAny, t, type Key } from '../../i18n';
import { ApiError, errorText, get, post, put } from '../../lib/api';
import type { Json, Values } from '../../lib/conditions';
import { fmtDate } from '../../lib/format';
import { crossRefs, run as runForm, type Run, type Text } from '../../lib/forms';
import { dur, useFlip } from '../../lib/motion';
import { FILLED, PLAN_KINDS, type Attention, type Card, type Dx, type FormItem, type FormState, type MoveOut, type Order, type RoutingHint, type Rx, type SaveOut, type Signed, type Step, type Track, type VisitSummary, type VisitTrack, type CheckItem } from '../../lib/visits';
import { Icon, type IconName } from '../../ui/Icon';
import { Btn, Confirm, ErrorNote, Note, Seg, Status, Tag, Tick } from '../../ui/kit';
import { useToast } from '../../ui/toast';
import { AdviceBlock, AdviceList, AttentionList, DxBlock, DynamicsBlock, EducationBlock, lookupIn, PlanBlock, RxBlock, SignBlock, SignedView } from './Blocks';
import { BasisInfo } from './BasisInfo';
import { answerLevel, answerText, fieldId, FormRead, FormView, type FieldFlag, type SetAnswer } from './FormView';
import { PassportBox } from './Passport';
import { PatientHead } from './PatientHead';

/* Koʻrik kartasi (hamshira va shifokor uchun bitta): qadamlar — kartadan (steps[]), shakllar — tavsifdan.
   Bir vaqtda bitta qadam ochiq; tayyori bir qatorli yakunga yigʻiladi; ekrandagi yagona asosiy tugma — ochiq qadamniki.
   Javoblar oʻzi saqlanadi (qoralama); qadam tugmasi shaklni yopadi (finish). Koʻrinish va «nima qoldi» mijozda hisoblanadi
   (lib/forms.ts) va har saqlashda server javobi bilan solishtiriladi. */

type Local = { answers: Values; state: FormState };
type Kind = 'ok' | 'warn' | 'danger' | 'info';
const nowHM = () => { const d = new Date(); return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
const sorted = (o: Record<string, number> | undefined) => Object.entries(o ?? {}).sort(([a], [b]) => (a < b ? -1 : 1));
const sameRun = (a: Run, b: Run) => JSON.stringify([a.visible, a.missing, a.abnormal, a.results, a.complete, !!a.waiting, sorted(a.calc)]) === JSON.stringify([b.visible, b.missing, b.abnormal, b.results, b.complete, !!b.waiting, sorted(b.calc)]);

const INFO: Record<string, Key> = { home_bp: 'visit.info.home_bp', meds: 'visit.info.meds', allergy: 'visit.info.allergy' };

/** Primary / repeated visit: the doctor chooses, the system only suggests (the dynamics step appears for a repeated visit). */
function KindChoice({ id, kind, reload }: { id: string; kind: NonNullable<VisitSummary['kind']>; reload: () => void }) {
  const [error, setError] = useState<unknown>(null);
  const [value, setValue] = useState(kind.value ?? '');
  const labels = { first: t('kind.first'), repeated: t('kind.second') };
  const pick = (v: string) => { setValue(v); put(`/api/visits/${id}/kind`, { value: v }).then(() => reload()).catch(e => { setError(e); setValue(kind.value ?? ''); }); };
  return (
    <section className="card stack stack--tight" aria-label={t('kind.title')} data-kind-choice>
      <div className="row row--between"><h3>{t('kind.title')}</h3>{!value && <Tag kind="info" icon="bulb">{t('kind.suggested', { kind: labels[kind.suggested] })}</Tag>}</div>
      <div className="row"><Seg name="kind" label={t('kind.title')} value={value} onChange={pick} options={kind.options.map(o => ({ v: o, l: labels[o] }))} /></div>
      <p className="small muted">{t('kind.hint')}</p>
      {error ? <ErrorNote error={error} /> : null}
    </section>
  );
}

const TRACK: Record<Track, Key> = { acute: 'track.acute', chronic: 'track.chronic', prevent: 'track.prevent' };
const TRACK_HINT: Record<Track, Key> = { acute: 'track.hint.acute', chronic: 'track.hint.chronic', prevent: 'track.hint.prevent' };

/** Murojaat turi: hamshira belgilaydi (tizim maqsad, shikoyat va dispanser hisobidan taklif qiladi), shifokor oʻzgartira oladi.
    Tur soʻrov chuqurligini oʻzgartiradi; xavfli belgilar, skrining, tashxis va retseptlar — har doim. */
function TrackChoice({ id, track, reload }: { id: string; track: VisitTrack; reload: () => void }) {
  const [error, setError] = useState<unknown>(null);
  const [value, setValue] = useState<string>(track.value ?? '');
  const pick = (v: string) => { setValue(v); put(`/api/visits/${id}/track`, { value: v }).then(() => reload()).catch(e => { setError(e); setValue(track.value ?? ''); }); };
  const now = (value || track.suggested) as Track | '';
  const why = track.why === 'purpose' ? t('track.why.purpose') : track.why === 'complaints' ? t('track.why.complaints') : track.why === 'dispensary' ? t('track.why.dispensary', { icd: track.dispensary.join(', ') }) : '';
  return (
    <section className="card stack stack--tight" aria-label={t('track.title')} data-track-choice data-track={now || 'none'}>
      <div className="row row--between"><h3>{t('track.title')}</h3>
        {!value && track.suggested && <Tag kind="info" icon="bulb">{t('track.suggested', { track: t(TRACK[track.suggested]), why })}</Tag>}</div>
      <div className="row"><Seg name="track" label={t('track.title')} value={value} onChange={pick} options={track.options.map(o => ({ v: o, l: t(TRACK[o]) }))} /></div>
      <p className="small muted">{now ? t(TRACK_HINT[now]) : t('track.none')}</p>
      {error ? <ErrorNote error={error} /> : null}
    </section>
  );
}

const CHECK_GROUP: [CheckItem['group'], Key][] = [['measure', 'check.measure'], ['screen', 'check.screen'], ['test', 'check.test'], ['vaccine', 'check.vaccine']];
const CHECK_DONE = new Set(['done', 'fresh', 'ordered']);

/** Profilaktik qabul roʻyxati: oʻlchovlar, skrining soʻrovnomalari, dastur tekshiruvlari, emlash — jinsi va yoshiga koʻra. Oʻzi hech narsa tayinlamaydi. */
function PreventList({ items, steps, goStep }: { items: CheckItem[]; steps: Step[]; goStep: (code: string | null) => void }) {
  const stepOf = new Map(steps.flatMap(s => s.forms.map(f => [f.code, s.code] as const)));
  const done = items.filter(i => CHECK_DONE.has(i.state)).length;
  const state = (i: CheckItem) => {
    const d = i.date ? fmtDate(i.date) : '';
    if (i.state === 'done') return <Status kind="ok">{t('check.done')}</Status>;
    if (i.state === 'fresh') return <Status kind="ok">{t('check.fresh', { date: d })}</Status>;
    if (i.state === 'ordered') return <Status kind="ok">{t('check.ordered')}</Status>;
    if (i.state === 'refused') return <Status kind="warn">{t('check.refused')}</Status>;
    if (i.state === 'overdue') return <Status kind="danger">{t('check.overdue', { date: d })}</Status>;
    if (i.state === 'soon') return <Status kind="info">{t('check.soon', { date: d })}</Status>;
    return <Status kind="warn">{t('check.due')}</Status>;
  };
  return (
    <section className="card card--list" aria-labelledby="h-check" data-checklist>
      <div className="row row--between list-row"><h3 id="h-check">{t('check.title')}</h3><span className="small muted" data-check-count>{t('check.count', { done, n: items.length })}</span></div>
      {CHECK_GROUP.map(([g, label]) => {
        const rows = items.filter(i => i.group === g);
        if (!rows.length) return null;
        return (
          <div key={g} className="stack stack--tight" data-check-group={g}>
            <p className="label-caps list-row">{t(label)}</p>
            {rows.map(i => {
              const step = stepOf.get(i.code);
              const body = <><span className="grow">{loc(i.title)}{i.label ? ` — ${i.label}` : ''}{i.program ? <span className="small muted"> · {loc(i.program)}</span> : null}</span>{state(i)}</>;
              return step && !CHECK_DONE.has(i.state)
                ? <button key={i.code} type="button" className="list-row" data-check={i.code} data-check-state={i.state} onClick={() => goStep(step)}>{body}</button>
                : <div key={i.code} className="list-row" data-check={i.code} data-check-state={i.state}>{body}</div>;
            })}
          </div>
        );
      })}
      {items.some(i => i.group === 'test' && i.state === 'due') && <p className="small muted list-row">{t('check.testHint')}</p>}
    </section>
  );
}

/* inWin — karta tarix ustidagi oʻng panelda: «Nima qoldi» ustuni koʻrsatilmaydi (panel torayadi), qadamlar butun kenglikda. */
export function VisitCard({ card, onLeave, onStep, reload, inWin }: { card: Card; onLeave: () => void; onStep?: (title: string) => void; reload: () => void; inWin?: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const id = card.visit.id, role = card.card.role;
  const patient = card.visit.patient as unknown as Values;
  const hasSign = card.steps.some(s => s.block === 'sign');

  const [local, setLocal] = useState<Record<string, Local>>({});
  const [dx, setDx] = useState<Dx[]>(card.dx);
  const [orders, setOrders] = useState<Order[]>(card.orders);
  const [rx, setRx] = useState<Rx[]>(card.rx ?? []);
  const [titles, setTitles] = useState<Record<string, string>>({});
  const orderTitle = (code: string) => titles[code] ?? code;
  const [blockDone, setBlockDone] = useState<Record<string, boolean>>(() => ({ plan: card.orders.some(o => PLAN_KINDS.includes(o.kind)), dx: card.dx.length > 0, rx: (card.rx ?? []).length > 0, education: card.orders.some(o => o.kind === 'education') }));
  // Saqlashlar hisobi: prognoz (advice) avvalgi qadamlar oʻzgarganda qayta soʻraladi.
  const [version, setVersion] = useState(0);
  // Server hisoblagan qiymatlar (calc) — qaysi javoblar uchun kelgani bilan birga.
  const [serverCalc, setServerCalc] = useState<Record<string, { answers: Values; calc: Record<string, number> }>>({});
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [signed, setSigned] = useState<Signed | null>(null);
  const [mismatch, setMismatch] = useState(0);

  const items = useMemo(() => new Map(card.steps.flatMap(s => s.forms.map(f => [f.code, { item: f, readonly: s.readonly || f.readonly }] as const))), [card.steps]);
  const eff = (f: FormItem): Local => local[f.code] ?? { answers: f.answers, state: f.state };
  const localRef = useRef(local); localRef.current = local;
  const itemsRef = useRef(items); itemsRef.current = items;

  // Shakl holati (run) — javoblar obyekti oʻzgargandagina qayta hisoblanadi.
  const cache = useRef(new Map<string, { answers: Values; ctx: string; run: Run }>());
  /** Ответы других форм, на которые ссылаются условия этой формы («form.doctor.complaints.cough»). */
  const contextOf = (f: FormItem): Values => {
    const out: Values = { ...(f.context ?? {}) };     // serverdan: ctx.vitals (marshrutlash sharti)
    for (const ref of crossRefs(f.form)) {
      const dot = ref.lastIndexOf('.'), other = items.get(ref.slice(0, dot));
      if (!other) continue;
      const e = local[other.item.code] ?? { answers: other.item.answers, state: other.item.state };
      if (e.state !== 'refused' && e.state !== 'prefilled' && e.answers[ref.slice(dot + 1)] !== undefined) out[ref] = e.answers[ref.slice(dot + 1)] as Json;
    }
    return out;
  };
  const runOf = (f: FormItem, readonly: boolean): Run => {
    const answers = eff(f).answers, hit = cache.current.get(f.code), ctx = contextOf(f), key = JSON.stringify(ctx);
    if (hit && hit.answers === answers && hit.ctx === key) return hit.run;
    const r = runForm(f.form, answers, patient, readonly ? null : role, ctx);
    cache.current.set(f.code, { answers, ctx: key, run: r });
    return r;
  };

  /* ── Saqlash: navbat bilan (soʻrovlar ustma-ust tushmaydi); kiritish toʻxtagach — qoralama ── */
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const timers = useRef(new Map<string, number>());
  const save = useCallback((code: string, finish: boolean, refused: boolean): Promise<SaveOut> => {
    window.clearTimeout(timers.current.get(code));
    timers.current.delete(code);
    const job = chain.current.catch(() => undefined).then(async () => {
      const entry = itemsRef.current.get(code);
      if (!entry) throw new ApiError(404, 'visits.form_not_in_card');
      const cur = localRef.current[code] ?? { answers: entry.item.answers, state: entry.item.state };
      const ctxOf = (): Values => { const o: Values = { ...(entry.item.context ?? {}) }; for (const ref of crossRefs(entry.item.form)) { const dot = ref.lastIndexOf('.'), other = itemsRef.current.get(ref.slice(0, dot)); const e = other && (localRef.current[other.item.code] ?? { answers: other.item.answers, state: other.item.state }); if (e && e.state !== 'refused' && e.state !== 'prefilled' && e.answers[ref.slice(dot + 1)] !== undefined) o[ref] = e.answers[ref.slice(dot + 1)] as Json; } return o; };
      const mine = runForm(entry.item.form, cur.answers, patient, role, ctxOf());
      // Hali tugallanmagan kiritish (masalan, eng kichik qiymatdan past son) serverga yuborilmaydi.
      const answers = Object.fromEntries(Object.entries(cur.answers).filter(([k]) => !mine.invalid.includes(k)));
      const out = await put<SaveOut>(`/api/visits/${id}/forms/${encodeURIComponent(code)}`, { answers, finish, refused });
      if (!sameRun(runForm(entry.item.form, answers, patient, role, ctxOf()), out.run)) {
        // Ikki ijrochi kelishmadi: haqiqat — serverniki. Bu holat boʻlmasligi kerak; sinov uni sanaydi.
        console.warn(`forms: mijoz va server hisobi farq qildi — ${code}`);
        setMismatch(n => n + 1);
      }
      setLocal(prev => {
        const now = prev[code];
        const untouched = !now || now.answers === cur.answers;
        return { ...prev, [code]: { answers: (now ?? cur).answers, state: untouched ? out.state : 'draft' } };
      });
      if (out.run.calc) { const calc = out.run.calc; setServerCalc(prev => ({ ...prev, [code]: { answers: cur.answers, calc } })); }
      setVersion(n => n + 1);
      setSavedAt(nowHM());
      setError(null);
      return out;
    });
    chain.current = job;
    return job;
  }, [id, role, patient]);

  const setAnswer = useCallback<SetAnswer>((form, field, value: Json | undefined) => {
    setLocal(prev => {
      const base = prev[form] ?? (() => { const it = itemsRef.current.get(form)!.item; return { answers: it.answers, state: it.state }; })();
      const answers = { ...base.answers };
      if (value === undefined) delete answers[field]; else answers[field] = value;
      return { ...prev, [form]: { answers, state: 'draft' } };
    });
    window.clearTimeout(timers.current.get(form));
    timers.current.set(form, window.setTimeout(() => {
      // Oʻlchov bahosi (flags) serverda hisoblanadi — hamshira kartasi har saqlashdan keyin qayta oʻqiladi.
      save(form, false, false).then(() => { if (!hasSign) reload(); }).catch(e => setError(e));
    }, dur('--dur-screen') * 2));
  }, [save, hasSign, reload]);
  useEffect(() => () => { for (const tm of timers.current.values()) window.clearTimeout(tm); }, []);

  /* ── Qadamlar holati ── */
  const steps = card.steps.filter(s => s.block !== 'attention');
  // Forma yopiq: faqat koʻrish uchun, bemor rad etgan, yoki toʻldirilgan va oʻz savollaridan boʻsh joy yoʻq.
  const formDone = (f: FormItem): boolean => {
    if (f.readonly) return true;
    const st = eff(f).state;
    return st === 'refused' || (FILLED.includes(st) && !runOf(f, false).missing.length);
  };
  const stepDone = (s: Step): boolean => {
    if (s.block === 'sign') return !!signed;
    // Mijoz bilmaydigan blok (kartaga yangi tur qoʻshilsa) ishni toʻxtatmaydi: qadam tayyor hisoblanadi.
    if (s.block && !['dx', 'plan', 'advice', 'education', 'rx', 'dynamics'].includes(s.block)) return true;
    if (s.block) return !!blockDone[s.block] && (s.block !== 'dx' || dx.length > 0);
    if (s.readonly) return true;
    return s.forms.every(formDone);
  };
  const firstTodo = steps.find(s => !stepDone(s))?.code ?? null;
  const [open, setOpen] = useState<string | null>(firstTodo);
  const allDone = steps.every(stepDone);
  const openStep = steps.find(s => s.code === open);
  useEffect(() => { onStep?.(openStep ? loc(openStep.title) : t('visit.allDone')); }, [openStep, onStep]);

  const box = useRef<HTMLDivElement>(null);
  useFlip(box, `${open}|${steps.map(s => (stepDone(s) ? 1 : 0)).join('')}`);
  /* Ochilgan qadam — boshidan: sarlavhasi ekran tepasida, toʻldirish shu yerdan boshlanadi (oldingi qadam yopilib, joy oʻzgargandan keyin). */
  const toStep = useCallback((code: string) => {
    // Karta saqlangandan keyin qayta chiziladi (yuqoridagi qadamlar qisqaradi) — joy bir necha marta oʻzgaradi:
    // birinchi aylantirishdan keyin 1 soniya davomida qadam boshi tepada ushlab turiladi; foydalanuvchi oʻzi aylantirsa — toʻxtaydi.
    let stopped = false;
    const stop = () => { stopped = true; };
    const events = ['wheel', 'touchstart', 'keydown', 'mousedown'] as const;
    events.forEach(e => window.addEventListener(e, stop, { passive: true, once: true }));
    const place = () => {
      const el = document.getElementById(`step-${code}`);
      if (!el || stopped) return;
      const gap = parseFloat(getComputedStyle(el).scrollMarginTop) || 0;
      if (Math.abs(el.getBoundingClientRect().top - gap) > 4) el.scrollIntoView({ block: 'start' });
    };
    window.requestAnimationFrame(() => window.requestAnimationFrame(place));
    for (const ms of [150, 350, 700, 1100]) window.setTimeout(place, ms);
    window.setTimeout(() => events.forEach(e => window.removeEventListener(e, stop)), 1200);
  }, []);
  const goStep = useCallback((code: string | null) => {
    setOpen(code);
    if (code) toStep(code);
  }, [toStep]);
  const opened = useRef(false);
  useEffect(() => {                       // karta ochildi: navbatdagi toʻldiriladigan qadamga (birinchisi boʻlmasa)
    if (opened.current || !firstTodo) return;
    opened.current = true;
    if (steps[0]?.code !== firstTodo) toStep(firstTodo);
  }, [firstTodo, steps, toStep]);
  const focusField = (form: string, field: string) => {
    const el = document.getElementById(fieldId(form, field)) ?? document.getElementById(`${fieldId(form, field)}-0`);
    el?.scrollIntoView({ block: 'center' });
    el?.focus({ preventScroll: true });
  };

  function toggle(s: Step) {
    if (s.code === open) return;
    if (stepDone(s) || s.code === firstTodo) goStep(s.code);
    else toast(t('step.waitWhy', { step: loc(steps.find(x => x.code === firstTodo)?.title) }));
  }

  /** Qadam yakuni: tayyor boʻlmagan har bir shakl yopiladi (finish). */
  async function finishStep(s: Step) {
    setBusy(true); setError(null);
    try {
      for (const f of s.forms) if (!formDone(f)) await save(f.code, true, false);
      await chain.current;
      const next = steps.find(x => x.code !== s.code && !stepDone(x));
      goStep(next?.code ?? null);
      if (!hasSign) reload();
    } catch (e) {
      setError(e);
      const checked = e instanceof ApiError ? (e.details['checks'] as { fields: string[] }[] | undefined) : undefined;
      const fields = e instanceof ApiError ? ((e.details['fields'] as string[] | undefined) ?? checked?.[0]?.fields.slice(-1)) : undefined;
      const form = s.forms.find(f => f.form.fields.some(x => x.code === fields?.[0]));
      if (form && fields?.[0]) focusField(form.code, fields[0]);
    } finally { setBusy(false); }
  }
  async function refuse(code: string) {
    setBusy(true); setError(null);
    try { await save(code, false, true); } catch (e) { setError(e); } finally { setBusy(false); }
  }
  // Surunkali: «Oʻtgan safardagidek» — oʻtgan imzolangan karta javoblari qoralama boʻlib keladi; shifokor tekshiradi va oʻzi yopadi.
  const [repeated, setRepeated] = useState<Record<string, string>>({});
  const repeatLast = (f: FormItem) => post<{ answers: Values; state: FormState; carried_from: string }>(`/api/visits/${id}/forms/${encodeURIComponent(f.code)}/repeat`)
    .then(out => { setLocal(prev => ({ ...prev, [f.code]: { answers: out.answers, state: 'draft' } })); setRepeated(r => ({ ...r, [f.code]: out.carried_from })); setVersion(n => n + 1); })
    .catch(e => setError(e));
  const reopen = (f: FormItem) => setLocal(prev => ({ ...prev, [f.code]: { answers: eff(f).answers, state: 'draft' } }));

  async function send() {
    setBusy(true); setError(null);
    try {
      await chain.current.catch(() => undefined);
      const out = await post<MoveOut>(`/api/visits/${id}/move`, { to: card.next?.find(n => n.to !== 'emergency')?.to ?? 'doctor' });
      await qc.invalidateQueries({ queryKey: ['visits', 'queue'] });
      // Shoshilinch yoʻl: tashrif hamshirada qoladi — 103 chaqiruvi va yopish shu yerda (buyurtmachi qarori, 30.11.2026).
      if (out.branched) { toast(t('visit.branched.toast')); reload(); }
      else { toast(t('visit.sent')); onLeave(); }
    } catch (e) {
      setError(e);
      notReady(e);
    } finally { setBusy(false); }
  }
  /** Shoshilinch chaqiruv: karta toʻldirilishini kutmasdan — xavfli holatda har soniya muhim. */
  async function callEmergency() {
    setBusy(true); setError(null);
    try {
      await chain.current.catch(() => undefined);
      await post<MoveOut>(`/api/visits/${id}/move`, { to: 'emergency' });
      await qc.invalidateQueries({ queryKey: ['visits', 'queue'] });
      toast(t('visit.branched.toast'));
      reload();
    } catch (e) { setError(e); } finally { setBusy(false); }
  }
  function notReady(e: unknown) {
    if (!(e instanceof ApiError) || e.code !== 'visits.not_ready') return;
    const first = (e.details['steps'] as { step: string }[] | undefined)?.[0]?.step;
    // Server boshqacha hisoblasa — uning holati olinadi va birinchi toʻlmagan qadam ochiladi.
    setLocal({}); reload();
    if (first) goStep(first);
  }

  /* ── Yakun satri va belgilar ── */
  function summary(s: Step): { text: string; flag: 'warn' | 'danger' | '' } {
    if (s.block === 'dx') return { text: dx.map(d => d.code).join(', '), flag: '' };
    const named = (list: Order[]) => list.map(o => locAny(o.title) || orderTitle(o.code)).join(', ');
    const plan = orders.filter(o => PLAN_KINDS.includes(o.kind)), edu = orders.filter(o => o.kind === 'education');
    if (s.block === 'plan') return { text: plan.length ? t('order.summary', { n: plan.length, list: named(plan) }) : t('order.none'), flag: '' };
    if (s.block === 'education') return { text: edu.length ? t('edu.summary', { n: edu.length, list: named(edu) }) : t('edu.noneChosen'), flag: '' };
    if (s.block === 'advice') return { text: t('advice.seenSum'), flag: '' };
    if (s.block === 'rx') return { text: rx.length ? rx.map(r => r.line).join('; ') : t('rx.noneSum'), flag: '' };
    if (s.block) return { text: '', flag: '' };
    const parts: string[] = [];
    let flag: 'warn' | 'danger' | '' = '', anyNormal = false, plain: string[] = [];
    for (const f of s.forms) {
      const e = eff(f);
      if (e.state === 'refused') { parts.push(`${loc(f.form.title)}: ${t('visit.refusedSum')}`); continue; }
      const r = runOf(f, s.readonly || f.readonly);
      for (const fl of f.form.fields) {
        const v = e.answers[fl.code];
        if (v == null || !r.visible.includes(fl.code)) continue;
        if (r.abnormal.includes(fl.code)) {
          parts.push(`${loc(fl.label)}: ${answerText(fl, v)}`);
          const lv = answerLevel(fl, v);
          if (lv === 'danger') flag = 'danger'; else if (!flag) flag = 'warn';
        } else if (fl.normal !== undefined) anyNormal = true;
        else if (plain.length < 4 && (fl.type === 'number' || fl.type === 'text' || fl.type === 'choice' || fl.type === 'multi')) plain.push(`${loc(fl.label)} ${answerText(fl, v)}`);
      }
      for (const res of r.results) if (res.level !== 'ok') { parts.push(locAny(res.text)); if (res.level === 'bad') flag = 'danger'; else if (!flag) flag = 'warn'; }
    }
    for (const fg of card.flags ?? []) if (s.forms.some(f => f.code === fg.form)) { if (fg.level === 'danger') flag = 'danger'; else if (!flag) flag = 'warn'; }
    const text = parts.length ? parts.join('; ') : plain.length ? plain.join(', ') : anyNormal ? t('visit.normal') : s.forms.some(f => eff(f).state === 'carried') ? t('visit.carriedSum') : t('visit.nothingEntered');
    return { text, flag };
  }
  const danger = useMemo(() => {
    const out: string[] = [];
    for (const s of card.steps) for (const f of s.forms) {
      const e = local[f.code] ?? { answers: f.answers, state: f.state };
      if (e.state === 'refused') continue;
      for (const fl of f.form.fields) {
        const o = (fl.options ?? []).find(x => x.code === e.answers[fl.code]);
        if (o?.level === 'danger') out.push(`${loc(fl.label)}: ${loc(o.label)}`);
      }
    }
    // Boshqa bosqichda kiritilgan xavfli belgilar (shoshilinch kartada hamshira shakllari yoʻq): serverdan.
    for (const d of card.danger) if (!card.steps.some(s => s.forms.some(f => f.code === d.form))) out.push(`${loc(d.label)}: ${loc(d.value)}`);
    return out;
  }, [card.steps, card.danger, local]);
  const flagsOf = (form: string): Map<string, FieldFlag> | undefined => {
    const list = (card.flags ?? []).filter(f => f.form === form);
    if (!list.length) return undefined;
    return new Map(list.map(f => [f.field, { level: f.level, text: f.field === 'bmi' ? loc(f.label) : `${t(f.level === 'danger' ? 'flag.danger' : 'flag.warn')}${f.norm ? ` · ${t('flag.norm', { norm: f.norm })}` : ''}` }]));
  };
  const flagMaps = useMemo(() => new Map(card.steps.flatMap(s => s.forms.map(f => [f.code, flagsOf(f.code)] as const))), [card.flags, card.steps]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (signed) return <SignedView signed={signed} onLeave={onLeave} />;

  const LABEL = { open: 'step.open', done: 'step.done', wait: 'step.wait' } as const;
  const attentionGo = (a: Attention) => { const s = card.steps.find(x => x.forms.some(f => f.code === a.form)); if (s) goStep(s.code); };

  function body(s: Step) {
    if (s.block === 'dx') return <DxBlock card={card} dx={dx} setDx={setDx} onDone={() => { setBlockDone(b => ({ ...b, dx: true })); goStep(steps.find(x => x.code !== s.code && !stepDone(x))?.code ?? null); }} />;
    if (s.block === 'plan') return <PlanBlock card={card} orders={orders} setOrders={(o, tt) => { setOrders(o); setTitles(prev => ({ ...prev, ...tt })); }} onDone={() => { setBlockDone(b => ({ ...b, plan: true })); goStep(steps.find(x => x.code !== s.code && !stepDone(x))?.code ?? null); }} />;
    const next = () => goStep(steps.find(x => x.code !== s.code && !stepDone(x))?.code ?? null);
    if (s.block === 'advice') return <AdviceBlock id={id} version={version} onDone={() => { setBlockDone(b => ({ ...b, advice: true })); next(); }} />;
    if (s.block === 'education') return <EducationBlock card={card} orders={orders} setOrders={setOrders} onDone={() => { setBlockDone(b => ({ ...b, education: true })); next(); }} />;
    if (s.block === 'dynamics') return <DynamicsBlock id={id} onDone={() => { setBlockDone(b => ({ ...b, dynamics: true })); next(); }} />;
    if (s.block === 'rx') return <RxBlock card={card} rx={rx} setRx={setRx} onDone={() => { setBlockDone(b => ({ ...b, rx: true })); next(); }} />;
    if (s.block && s.block !== 'sign') return <Note kind="info" title={t('visit.unknownBlock')} />;
    if (s.block === 'sign') {
      const blockers = [...(card.visit.kind && !card.visit.kind.value ? [{ text: t('kind.need'), go: () => document.getElementById('kind-0')?.focus() }] : []),
        ...steps.filter(x => x.block !== 'sign' && !stepDone(x)).map(x => ({ text: loc(x.title), go: () => goStep(x.code) }))];
      const findings = steps.filter(x => !x.block && !x.readonly).map(x => ({ x, sum: summary(x) })).filter(y => y.sum.flag).map(y => `${loc(y.x.title)}: ${y.sum.text}`);
      return <SignBlock card={card} dx={dx} orders={orders} rx={rx} orderTitle={orderTitle} findings={findings} blockers={blockers} onSigned={sg => { void qc.invalidateQueries({ queryKey: ['visits', 'queue'] }); setSigned(sg); }} onNotReady={goStep} />;
    }
    const todo = s.forms.filter(f => !FILLED.includes(eff(f).state));
    const links = todo.flatMap(f => {
      const r = runOf(f, false);
      const unconf = (r.checks ?? []).filter(h => r.unconfirmed?.includes(h.code)).map(h => h.fields[h.fields.length - 1]!);
      const ask = new Set(unconf.filter(c => !r.missing.includes(c) && !r.invalid.includes(c)));
      return [...new Set([...r.missing, ...r.invalid, ...unconf])].map(c => ({ form: f, code: c, ask: ask.has(c) }));
    });
    // Toʻldirilgan, lekin gʻayrioddiy qiymat: «tasdiqlang» deb aytiladi (boʻsh emas).
    const whyLinks = [...links.slice(0, 4).map(l => ({ text: `${loc(l.form.form.fields.find(x => x.code === l.code)?.label)}${l.ask ? ` — ${t('check.needOk')}` : ''}`, go: () => focusField(l.form.code, l.code) })),
      ...(links.length > 4 ? [{ text: t('visit.more', { n: links.length - 4 }), go: () => focusField(links[4]!.form.code, links[4]!.code) }] : [])];
    return (
      <>
        {s.forms.map(f => {
          const ro = s.readonly || f.readonly;
          const e = eff(f), r = runOf(f, ro), many = s.forms.length > 1;
          const screening = f.code.startsWith('scr.');
          return (
            <div key={f.code} className={many ? 'card stack' : 'stack'} data-form-box={f.code} data-form-state={e.state}>
              {many && <div className="row row--between"><h3>{loc(f.form.title)}</h3>
                {e.state === 'done' ? <Status kind="ok">{t('step.done')}</Status> : e.state === 'refused' ? <Tag icon="info">{t('visit.refusedSum')}</Tag> : e.state === 'carried' ? <Tag kind="info" icon="clock">{t('visit.carriedTag')}</Tag> : e.state === 'prefilled' ? <Tag kind="warn" icon="user">{t('visit.patientTag')}</Tag> : null}</div>}
              {ro ? <><FormRead item={f} answers={e.answers} run={r} refused={e.state === 'refused'} />{f.role && <p><Tag kind="info" icon="info">{t('common.fromNurse')}</Tag></p>}</>
                : e.state === 'carried' ? <>
                    <Note kind="info" title={t('visit.carried', { date: fmtDate(f.carried_from) })} text={f.valid_until && f.period_months ? `${t('visit.carriedText')} ${t('visit.validUntil', { date: fmtDate(f.valid_until), n: f.period_months })}` : t('visit.carriedText')} />
                    <FormRead item={f} answers={e.answers} run={r} />
                    <div className="row"><Btn level="secondary" icon="refresh" onClick={() => reopen(f)}>{t('visit.remeasure')}</Btn></div>
                  </>
                : e.state === 'refused' ? <>
                    <p className="muted">{t('visit.refusedText')}</p>
                    <div className="row"><Btn level="secondary" icon="refresh" onClick={() => reopen(f)}>{t('visit.reask')}</Btn></div>
                  </>
                : <>
                    {e.state === 'prefilled' && <Note kind="warn" title={t('visit.fromPatient')} text={t('visit.fromPatientText')} />}
                    {f.info && Object.keys(f.info).length > 0 && (
                      <section className="stack stack--tight" data-patient-info aria-label={t('visit.patientInfo')}>
                        <p className="label-caps">{t('visit.patientInfo')}</p>
                        <dl className="kv">{Object.entries(f.info).map(([k, v]) => <div key={k} className="kv__pair" data-info={k}><dt>{INFO[k] ? t(INFO[k]!) : k}</dt><dd>{v}</dd></div>)}</dl>
                      </section>
                    )}
                    {f.hint?.suggest && <RoutingNote hint={f.hint} />}
                    {(() => {
                      const from = repeated[f.code] ?? (f.source === 'last_visit' ? f.carried_from : null);
                      if (from) return <div data-repeated={f.code}><Note kind="info" title={t('visit.repeated', { date: fmtDate(from) })} text={t('visit.repeatedText')} /></div>;
                      return f.last ? (
                        <div className="row" data-repeat-offer={f.code}>
                          <Btn level="secondary" icon="refresh" onClick={() => void repeatLast(f)}>{t('visit.repeat', { date: fmtDate(f.last.date) })}</Btn>
                          <span className="small muted">{t('visit.repeatHint')}</span>
                        </div>
                      ) : null;
                    })()}
                    <BasisInfo form={f.form} />
                    <ControlAware visitId={card.visit.id} item={f} answers={e.answers} set={setAnswer}>
                      {item => <FormView item={item} answers={e.answers} run={r} own={f.own} focus={f.focus} set={setAnswer} flags={flagMaps.get(f.code)} calc={serverCalc[f.code]?.answers === e.answers ? serverCalc[f.code]?.calc : undefined} />}
                    </ControlAware>
                    {(r.complete || r.waiting) && r.results.map((res, i) => <Note key={i} kind={res.level === 'ok' ? 'ok' : res.level === 'bad' ? 'danger' : res.level === 'wait' ? 'info' : 'warn'} title={locAny(res.text)} />)}
                    {screening && <div className="row"><Btn level="text" busy={busy} onClick={() => void refuse(f.code)}>{t('visit.refuse')}</Btn></div>}
                  </>}
              {e.state === 'done' && r.results.map((res, i) => <p key={i} data-result={res.level}><Status kind={res.level === 'ok' ? 'ok' : res.level === 'bad' ? 'danger' : 'warn'}>{locAny(res.text)}</Status></p>)}
            </div>
          );
        })}
        {!s.forms.length && <p className="muted">{t('visit.noForms')}</p>}
        <div className="row row--top" data-slot="action">
          {s.readonly
            ? <Btn level="text" onClick={() => goStep(firstTodo)}>{t('visit.closeStep')}</Btn>
            : <Btn level="primary" id="primary" icon="check" busy={busy} whyLinks={whyLinks} onClick={() => void finishStep(s)}>{t('visit.finishStep', { step: loc(s.title) })}</Btn>}
        </div>
      </>
    );
  }

  return (
    <div className="stack stack--loose" data-visit-card={card.card.code} data-run-mismatch={mismatch}>
      <PatientHead patient={card.visit.patient} stage={card.visit.stage} urgent={card.visit.urgent} />
      {card.passport && <PassportBox p={card.passport} />}
      {card.visit.track && <TrackChoice id={id} track={card.visit.track} reload={reload} />}
      {card.checklist && card.checklist.length > 0 && <PreventList items={card.checklist} steps={card.steps} goStep={goStep} />}
      {hasSign && card.visit.kind && <KindChoice id={id} kind={card.visit.kind} reload={reload} />}
      {hasSign && <PatientResults patientId={card.visit.patient.id} />}
      {danger.length > 0 && <Note kind="danger" title={t('visit.danger.title', { list: danger.join('; ') })} text={t(hasSign ? 'visit.danger.textDoctor' : 'visit.danger.text')} />}
      {card.steps.some(s => s.block === 'attention') && (
        <section className="card card--list" aria-labelledby="h-att" id="attention">
          <p className="label-caps list-row" id="h-att"><Icon name="alert" sm />{loc(card.steps.find(s => s.block === 'attention')?.title)}</p>
          <AttentionList items={card.attention} go={attentionGo} lookup={lookupIn(card.steps.flatMap(x => x.forms))} />
          <div className="stack stack--tight form__rows" id="prognosis"><p className="label-caps">{t('advice.title')}</p><AdviceList id={id} version={0} /></div>
        </section>
      )}
      <div className={inWin ? 'stack' : 'cols'}>
        <div className="stack" ref={box} id="steps">
          {steps.map((s, i) => {
            const done = stepDone(s), state = s.code === open ? 'open' : done ? 'done' : 'wait';
            const sum = state === 'done' ? summary(s) : { text: '', flag: '' as const };
            const kind: Kind | 'accent' | undefined = state === 'done' ? (sum.flag || 'ok') : state === 'open' ? 'accent' : undefined;
            const icon: IconName | undefined = state === 'done' ? (sum.flag === 'danger' ? 'danger' : sum.flag === 'warn' ? 'alert' : 'check') : state === 'wait' ? 'clock' : undefined;
            return (
              <section key={s.code} className="step" data-key={s.code} data-step-block={s.block ?? undefined} data-state={state} data-flag={sum.flag} id={`step-${s.code}`}>
                <button type="button" className="step__head" aria-expanded={state === 'open'} onClick={() => toggle(s)}>
                  <span className="step__num">{state === 'done' && !sum.flag ? <Icon name="check" sm /> : i + 1}</span>
                  <span className="step__title">{loc(s.title)}</span>
                  <span className="step__summary">{sum.text}</span>
                  <Tag kind={kind} icon={icon}>{state === 'done' && s.readonly ? t('common.fromNurse') : t(LABEL[state])}</Tag>
                </button>
                {state === 'open' && <div className="step__body">{body(s)}</div>}
              </section>
            );
          })}
        </div>
        {inWin ? (
          <div className="stack stack--tight">
            {error ? <Note kind="danger" title={errorText(error)} /> : null}
            <p className="small muted" id="autosave">{savedAt ? <Tick>{t('common.draftSaved', { time: savedAt })}</Tick> : t('common.draftHint')}</p>
          </div>
        ) : <aside className="stack" aria-label={t('common.todo')} id="side">
          <div className="card stack">
            <h3>{t('common.todo')}</h3>
            <ul className="todo">
              {steps.map(s => {
                const done = stepDone(s);
                return (
                  <li key={s.code}><a role="link" tabIndex={0} data-done={done} onClick={() => toggle(s)} onKeyDown={e => { if (e.key === 'Enter') toggle(s); }}>
                    <Icon name={done ? 'check' : s.code === open ? 'right' : 'clock'} sm />{loc(s.title)}
                  </a></li>
                );
              })}
            </ul>
          </div>
          {!hasSign && !!card.next?.some(n => n.to === 'emergency') && (
            <Confirm level="danger" id="emergency" icon="alert" label={t('visit.emergency')} question={t('visit.emergency.ask')} yes={t('visit.emergency.yes')} busy={busy} onYes={() => void callEmergency()} />
          )}
          {!hasSign && (allDone && !open
            ? <Btn level="primary" id="primary" icon="right" block busy={busy} onClick={() => void send()}>{t('nurse.send')}</Btn>
            : <Btn level="secondary" id="send" icon="right" block busy={busy} onClick={() => void send()}
                whyLinks={allDone ? [] : steps.filter(s => !stepDone(s)).map(s => ({ text: loc(s.title), go: () => toggle(s) }))} why={allDone ? [t('visit.closeOpenStep')] : []}>{t('nurse.send')}</Btn>)}
          {error ? <Note kind="danger" title={errorText(error)} /> : null}
          <p className="small muted" id="autosave">{savedAt ? <Tick>{t('common.draftSaved', { time: savedAt })}</Tick> : t('common.draftHint')}</p>
        </aside>}
      </div>
    </div>
  );
}

/** Marshrut taklifi: qaysi koʻrsatkich xavfli yoki meʼyordan tashqari va shuning uchun tizim qaysi yordamni taklif qiladi. */
function RoutingNote({ hint }: { hint: RoutingHint }) {
  const val = (v: Text | number | string) => (typeof v === 'object' ? locAny(v) : String(v).replace('.', ','));
  return (
    <Note kind={hint.level === 'danger' ? 'danger' : 'warn'} title={t(hint.suggest === 'emergency' ? 'route.hint.emergency' : 'route.hint.urgent')}
      text={hint.flags.map(f => `${locAny(f.label)}: ${val(f.value)}${f.norm ? ` (${t('route.hint.norm', { norm: f.norm })})` : ''}`).join('; ')} />
  );
}


/** Keyingi koʻrik sanasi tizimdan (from.control): shakl ochilganda soʻraladi — karta ochilgandan keyin bemor dispanser hisobiga
    olingan, retsept oʻzgargan yoki nazoratga yozilgan boʻlishi mumkin. Maydon boʻsh boʻlsa — sana qoʻyiladi; shifokor yozganini tegmaydi. */
function ControlAware({ visitId, item, answers, set, children }: { visitId: string; item: FormItem; answers: Values; set: SetAnswer; children: (item: FormItem) => ReactNode }) {
  const field = item.form.fields.find(x => x.from?.control);
  const own = !!field && !item.readonly && (!item.own || item.own.includes(field.code));
  const q = useQuery({ queryKey: ['visits', visitId, 'control-day'], queryFn: () => get<{ control: Values | null }>(`/api/visits/${visitId}/control-day`), enabled: own, gcTime: 0, staleTime: 0 });
  const ctl = q.data?.control ?? null;
  useEffect(() => {
    if (field && own && ctl && answers[field.code] === undefined) set(item.code, field.code, ctl['day'] as string);
  }, [ctl]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!field) return <>{children(item)}</>;
  return <>{children(q.data ? { ...item, context: { ...(item.context ?? {}), 'ctx.control': ctl as Json } } : item)}</>;
}
