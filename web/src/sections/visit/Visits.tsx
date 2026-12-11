import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { locAny, t, type Key } from '../../i18n';
import { ApiError, errorCode, errorText, get, post } from '../../lib/api';
import { fmtDate, fmtDateTime } from '../../lib/format';
import { useFlip } from '../../lib/motion';
import type { Workplace } from '../../lib/types';
import { QUEUE_POLL_SECONDS, type Card, type History, type HistoryItem, type QueueItem, type Track, type VisitSummary } from '../../lib/visits';
import { Icon } from '../../ui/Icon';
import { Btn, Count, Empty, ErrorNote, Note, Skeleton, Status, Tag } from '../../ui/kit';
import { attentionText, lookupIn } from './Blocks';

/** Karta oxiri ekranda shuncha turgach «koʻrilgan» sanaladi. Bu xulq-atvor chegarasi, animatsiya davomiyligi emas — shuning uchun token emas. */
const HISTORY_DWELL_MS = 400;
import { PatientHead } from './PatientHead';
import { VisitCard } from './VisitCard';

/* Rol ish joyining birinchi sahifasi — navbat: kim kutmoqda, qancha, nima shoshilinch. Qatordan koʻrik ochiladi.
   Hamshira: karta darhol. Shifokor: avval ambulator kartalar tarixi (TZ 7.1 A), yangi karta — tarix ustidagi oynada. */

const Q_TRACK: Record<Track, Key> = { acute: 'track.acute', chronic: 'track.chronic', prevent: 'track.prevent' };
const PRIO: Record<string, Key> = { disabled: 'queue.prio.disabled', limited_mobility: 'queue.prio.limited_mobility', elderly: 'queue.prio.elderly', pregnant: 'queue.prio.pregnant', digital_help: 'queue.prio.digital_help' };

export function Visits(_: { wp: Workplace }) {
  const { code, id } = useParams();
  const navigate = useNavigate();
  const back = useCallback(() => navigate(`/s/${code}`), [navigate, code]);
  if (!id) return <Queue open={v => navigate(`/s/${code}/${v}`)} doctor={code === 'visit'} />;
  return code === 'visit' ? <DoctorVisit key={id} id={id} onLeave={back} /> : <NurseVisit key={id} id={id} onLeave={back} />;
}

/* ───────── Navbat ───────── */
function Queue({ open, doctor }: { open: (id: string) => void; doctor: boolean }) {
  const q = useQuery({ queryKey: ['visits', 'queue'], queryFn: () => get<QueueItem[]>(doctor ? '/api/visits/queue?with=nurse' : '/api/visits/queue'), refetchInterval: QUEUE_POLL_SECONDS * 1000 });
  const [manual, setManual] = useState(false);
  const list = q.data ?? [];
  const box = useRef<HTMLOListElement>(null);
  // Soʻrov natijasi oʻzgarmasa hech narsa qimirlamaydi; tartib oʻzgarsa — qatorlar joyiga koʻchadi (FLIP).
  useFlip(box, list.map(x => x.id).join('|'));
  // Yangi kelgan shoshilinch bemor — foydalanuvchi harakatisiz boshlanadigan yagona harakat (TZ 8.2v).
  const known = useRef<Set<string> | null>(null);
  const fresh = useMemo(() => new Set(known.current ? list.filter(x => x.urgent && !known.current!.has(x.id)).map(x => x.id) : []), [list]);
  useEffect(() => { if (q.data) known.current = new Set(q.data.map(x => x.id)); }, [q.data]);

  const urgent = list.filter(x => x.urgent).length;
  const avg = list.length ? Math.round(list.reduce((a, x) => a + x.wait_minutes, 0) / list.length) : 0;
  const first = list.find(x => !(doctor && (x.booking_id || x.can_take)));
  // Onlayn yozilgan bemorni hamshira shu yerdan qabul qiladi: yozuv qabulga aylanadi, ariza kartaga tushadi.
  const start = useMutation({ mutationFn: (bookingId: string) => post<VisitSummary>(`/api/bookings/${bookingId}/start`), onSuccess: v => { void q.refetch(); open(v.id); } });
  const take = useMutation({ mutationFn: (visitId: string) => post<VisitSummary>(`/api/visits/${visitId}/take`), onSuccess: v => { void q.refetch(); open(v.id); } });
  const openItem = (x: QueueItem) => (x.booking_id ? start.mutate(x.booking_id) : x.can_take ? take.mutate(x.id) : open(x.id));
  const short = (name: string) => name.split(' ').slice(0, 2).join(' ');
  return (
    <>
      <div className="page__actions">
        <div className="stack stack--tight">
          <h1>{t('screen.queue')}</h1>
          <p className="muted" id="queue-stats">{t('queue.stat.waiting')}: <b id="c-wait"><Count value={list.length} /></b> · {t('queue.stat.urgent')}: <b id="c-urgent"><Count value={urgent} /></b> · {t('queue.stat.avg')}: <b id="c-avg"><Count value={avg} /></b> {t('common.min')}</p>
        </div>
        <Btn level="primary" id="primary" icon="right" why={first ? [] : [t('queue.why.empty')]} whyLead={t('common.because')} onClick={() => first && openItem(first)}>
          {first ? t('queue.openName', { name: short(first.patient.full_name) }) : t('queue.openVisit')}
        </Btn>
      </div>
      <section className="stack" aria-labelledby="h-wait">
        <div className="row row--between">
          <h2 id="h-wait">{t('queue.waiting')}</h2>
          <Btn level="text" icon="refresh" id="queue-refresh" onClick={() => { setManual(true); void q.refetch().finally(() => setManual(false)); }}>{t('common.refresh')}</Btn>
        </div>
        {start.isError && <Note kind="danger" title={errorText(start.error)} />}
        {take.isError && <Note kind="danger" title={errorText(take.error)} />}
        {doctor && list.some(x => x.can_take) && <p className="small muted">{t('queue.takeHint')}</p>}
        {q.isPending || manual ? <Skeleton rows={Math.max(list.length, 2)} />
          : q.isError ? <ErrorNote error={q.error} retry={() => void q.refetch()} />
          : !list.length ? <Empty icon="check" title={t('queue.empty.title')} text={t('queue.empty.text')} />
          : <ol className="stack plain-list" id="waiting" ref={box}>
              {list.map((x, i) => (
                <li key={x.id} className={`q-row${x.urgent ? ' q-row--urgent' : ''}${fresh.has(x.id) ? ' enter' : ''}`} data-key={x.id} data-patient={x.patient.full_name}>
                  <span className="q-row__pos" aria-hidden="true">{i + 1}</span>
                  <div className="stack stack--tight">
                    <div className="row"><span className="strong">{x.patient.full_name}</span><span className="muted">{t('patient.ageValue', { n: x.patient.age })}</span>{x.urgent && <Status kind="danger">{t('queue.urgent')}</Status>}{(x.priority ?? []).map(c => <Tag key={c} kind="info" icon="users">{t(PRIO[c] ?? 'queue.prio.other')}</Tag>)}{x.wait_exceeded && <Status kind="warn">{t('queue.waitExceeded', { n: x.sla_minutes ?? 0 })}</Status>}{x.track && <span data-q-track={x.track}><Tag kind="info" icon="bulb">{x.track_set ? t(Q_TRACK[x.track]) : t('queue.trackSuggested', { track: t(Q_TRACK[x.track]) })}</Tag></span>}{x.can_take && <Tag kind="info" icon="clock">{t('queue.atNurse')}</Tag>}{x.booked === 'online' && <Tag kind="info" icon="calendar">{t('queue.online')}{x.time ? ` · ${t('queue.bookedAt', { time: x.time })}` : ''}</Tag>}</div>
                    <span className="small muted">{t('queue.purpose')}: {x.purpose || t('queue.noPurpose')}</span>
                  </div>
                  <span className="q-row__wait"><Icon name="clock" sm />{t('queue.waitMin', { n: x.wait_minutes })}</span>
                  <Btn level="secondary" icon="right" busy={start.isPending && start.variables === x.booking_id} why={doctor && x.booking_id ? [t('queue.why.onlyNurse')] : []} whyLead={t('common.because')} onClick={() => openItem(x)}>{x.booking_id && !doctor ? t('queue.start') : x.can_take ? t('queue.take') : t('queue.openVisit')}</Btn>
                </li>
              ))}
            </ol>}
      </section>
    </>
  );
}

/* ───────── Kartani oʻqish; ochilmasa — nega va nima qilish kerak ───────── */
const CLOSED: Record<string, { title: Key; text: Key }> = {
  'visits.not_your_stage': { title: 'visit.closed.stage.title', text: 'visit.closed.stage.text' },
  'visits.signed': { title: 'visit.closed.signed.title', text: 'visit.closed.signed.text' },
  'visits.not_found': { title: 'visit.closed.notFound.title', text: 'visit.closed.notFound.text' },
};
function CardGate({ id, onLeave, children, enabled = true }: { id: string; onLeave: () => void; enabled?: boolean; children: (card: Card, reload: () => void) => JSX.Element }) {
  const card = useQuery({ queryKey: ['visits', id, 'card'], queryFn: () => get<Card>(`/api/visits/${id}/card`), enabled, staleTime: Infinity, gcTime: 0 });
  const reload = useCallback(() => { void card.refetch(); }, [card.refetch]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (card.isPending) return <Skeleton rows={6} />;
  if (card.isError) {
    const known = CLOSED[errorCode(card.error)];
    return (
      <div className="stack">
        {known ? <Note kind="info" title={t(known.title)} text={t(known.text)} /> : <ErrorNote error={card.error} retry={() => void card.refetch()} />}
        <div className="row"><Btn level="primary" id="primary" icon="right" onClick={onLeave}>{t('visit.backToQueue')}</Btn></div>
      </div>
    );
  }
  return children(card.data, reload);
}

function NurseVisit({ id, onLeave }: { id: string; onLeave: () => void }) {
  return (
    <>
      <div className="row row--between"><h1>{t('screen.nurseVisit')}</h1><Btn level="text" icon="list" onClick={onLeave}>{t('visit.backToQueue')}</Btn></div>
      <CardGate id={id} onLeave={onLeave}>{(card, reload) => <VisitCard key={card.card.code} card={card} onLeave={onLeave} reload={reload} />}</CardGate>
    </>
  );
}

/* ───────── Shifokor: tarix → oyna ───────── */
const NARROW = '(max-width: 68.75em)';   // = app.css dagi panel chegarasi
function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW).matches);
  useEffect(() => {
    const mq = window.matchMedia(NARROW);
    const on = () => setNarrow(mq.matches);
    mq.addEventListener('change', on);
    return () => mq.removeEventListener('change', on);
  }, []);
  return narrow;
}
// Panelning chiqib ketish vaqti — tokendan (--dur-drawer-out); harakat oʻchirilganda 0.
function leaveMs(): number {
  const v = getComputedStyle(document.documentElement).getPropertyValue('--dur-drawer-out').trim();
  const n = parseFloat(v);
  return Number.isFinite(n) ? (v.endsWith('ms') ? n : n * 1000) : 0;
}
const MONTHS: Key[] = ['month.1', 'month.2', 'month.3', 'month.4', 'month.5', 'month.6', 'month.7', 'month.8', 'month.9', 'month.10', 'month.11', 'month.12'];

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

/* Bitta ambulator karta — Prototipdagidek: chapda ekran bilan birga suriladigan qisqa maʼlumot (kim koʻrgan, shikoyat, tashxis,
   tayinlov), oʻngda kartaning oʻzi varaq koʻrinishida (muassasa, sarlavha, raqamlangan boʻlimlar, imzo). */
function HistoryCard({ item, last, n, total, onPick }: { item: HistoryItem; last?: boolean; n: number; total: number; onPick?: (id: string) => void }) {
  const c = item.content;
  const text = c.text?.uz ?? c.text?.ru ?? [];
  const complaintsTitle = locAny(c.forms?.find(f => f.code === 'form.doctor.complaints')?.form?.title ?? null);
  const complaints = complaintsTitle ? (text.find(sec => sec.title === complaintsTitle)?.lines ?? []).join(' ') : '';
  const kind = c.visit?.kind === 'first' ? t('kind.first') : c.visit?.kind === 'repeated' ? t('kind.second') : '';
  const plan = (c.orders ?? []).filter(o => o.kind !== 'education').map(o => (o.title ? locAny(o.title) : o.code)).join(', ');
  const edu = (c.orders ?? []).filter(o => o.kind === 'education').map(o => (o.title ? locAny(o.title) : o.code)).join(', ');
  return (
    <article className="hrow" data-history={item.id}>
      {/* Yangi karta ochiq paytda chapda faqat qisqacha qoladi: bosilsa karta yigʻiladi va shu kartaning varagʻi ochiladi. */}
      <aside className="hsum stack stack--tight" aria-label={t('hist.summary')} {...(onPick ? { role: 'button', tabIndex: 0, title: t('hist.pick'),
        onClick: () => onPick(item.id), onKeyDown: (e: React.KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick(item.id); } } } : {})}>
        <div className="row row--between"><strong>{fmtDate(item.signed_at)}</strong><span className="hsum__n">{n} / {total}</span></div>
        <div className="row">
          {kind && <Tag>{kind}</Tag>}
          {item.signature.trial && <Tag kind="warn" icon="alert">{t('hist.trial')}</Tag>}
          {!item.intact && <Status kind="danger">{t('hist.broken')}</Status>}
        </div>
        <dl className="hsum__kv">
          <dt>{t('hist.who')}</dt><dd>{item.signature.signer_name || '—'}</dd>
          {item.org && <><dt>{t('hist.org')}</dt><dd>{item.org}</dd></>}
          <dt>{t('queue.purpose')}</dt><dd>{c.visit?.purpose || t('queue.noPurpose')}</dd>
          {complaints && <><dt>{t('hist.complaints')}</dt><dd>{clip(complaints, 180)}</dd></>}
          <dt>{t('dx.s1')}</dt><dd>{(c.dx ?? []).map(d => `${d.code} ${locAny(d.title)}`).join('; ') || '—'}</dd>
          <dt>{t('hist.orders')}</dt><dd data-hist="orders">{plan || t('order.none')}</dd>
          {edu && <><dt>{t('hist.education')}</dt><dd data-hist="education">{edu}</dd></>}
        </dl>
        {(c.attention ?? []).length > 0
          ? <ul className="plain-list stack stack--tight">{(c.attention ?? []).map((a, i) => <li key={i}><Status kind={a.level === 'danger' ? 'danger' : 'warn'}>{attentionText(a, lookupIn(c.forms ?? []))}</Status></li>)}</ul>
          : <p className="small muted">{t('visit.attention.none')}</p>}
      </aside>
      <div className="hsheet" data-hist="text">
        <header className="hsheet__head">
          {item.org && <p className="hsheet__org">{item.org}</p>}
          <h3 className="hsheet__title">{t('hist.sheet.title')}</h3>
          <p className="hsheet__sub">{[t('hist.sheet.record'), fmtDateTime(item.signed_at), kind].filter(Boolean).join(' · ')}</p>
        </header>
        {text.map((sec, i) => (
          <section key={i} className="hsheet__sec" data-record={sec.title}>
            <h4>{i + 1}. {sec.title}</h4>
            {sec.lines.map((ln, j) => <p key={j} lang={/^Rp\.:/.test(ln) ? 'la' : undefined}>{ln}</p>)}
          </section>
        ))}
        <footer className="hsheet__sign">
          <span>{t('hist.sheet.doctor')}: <strong>{item.signature.signer_name}</strong> <span className="hsheet__line" aria-hidden="true" /> <span className="small muted">({t('hist.sheet.signature')})</span></span>
          <span>{t('hist.sheet.date')}: {fmtDate(item.signed_at)}</span>
        </footer>
        <p className="hsheet__note small muted">{item.signature.trial ? t('hist.sheet.trial') : t('hist.sheet.signed')}</p>
        {/* Karta «koʻrilgan» — uning oxiri ekranda yoki ekrandan yuqorida (varaqlab oʻtilgan). */}
        <span className="hist__end" data-seen={item.id} data-last={last ? '' : undefined} />
      </div>
    </article>
  );
}

function DoctorVisit({ id, onLeave }: { id: string; onLeave: () => void }) {
  const qc = useQueryClient();
  const visit = useQuery({ queryKey: ['visits', id, 'summary'], queryFn: () => get<VisitSummary>(`/api/visits/${id}`), staleTime: Infinity });
  const hist = useQuery({ queryKey: ['visits', id, 'history'], queryFn: () => get<History>(`/api/visits/${id}/history`), staleTime: Infinity, gcTime: 0 });
  const [win, setWin] = useState<'none' | 'open' | 'leaving' | 'min'>('none');
  // Keng ekranda karta oʻngdan chiqadigan panel: tarix chapda koʻrinib, varaqlanib turadi. Tor ekranda panel butun ekranni egallaydi.
  const narrow = useNarrow();
  const [groups, setGroups] = useState<Record<string, boolean>>({});
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [step, setStep] = useState('');
  const [error, setError] = useState<unknown>(null);
  const marking = useRef(false);
  const page = useRef<HTMLDivElement>(null);

  const items = hist.data?.items ?? [];
  const full = items.filter(x => x.full), old = items.filter(x => !x.full);
  const left = hist.data?.required && !hist.data.seen ? full.filter(x => !seen.has(x.id)).length : 0;
  // Tarixsiz bemor yoki koʻrib chiqish talab qilinmaydigan karta (shoshilinch yoʻl) — karta darhol ochiladi.
  useEffect(() => { if (hist.data && win === 'none' && (!hist.data.items.length || !hist.data.required)) setWin('open'); }, [hist.data]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!hist.data?.required || hist.data.seen) return;
    const marks = Array.from(document.querySelectorAll<HTMLElement>('[data-seen]'));
    // «Koʻrilgan» — karta oxiri ekranda (yoki ekrandan yuqorida) HISTORY_DWELL_MS davomida turgan boʻlsa.
    // Bir lahzalik koʻrinish hisobga olinmaydi: sahifa hali chizilayotganda karta oxiri bir zum ekranga tushib, tarix varaqlanmasdan «koʻrilgan» boʻlib qolardi.
    const since = new Map<HTMLElement, number>();
    let timer = 0;
    const measure = () => {
      const now = performance.now();
      let pending = false;
      const done: string[] = [];
      for (const el of marks) {
        if (el.getBoundingClientRect().top < window.innerHeight) {
          const t0 = since.get(el) ?? now;
          since.set(el, t0);
          if (now - t0 >= HISTORY_DWELL_MS) done.push(el.dataset['seen'] ?? ''); else pending = true;
        } else since.delete(el);
      }
      if (done.length) setSeen(prev => { const next = new Set(prev); done.forEach(x => next.add(x)); return next.size === prev.size ? prev : next; });
      window.clearTimeout(timer);
      if (pending) timer = window.setTimeout(measure, HISTORY_DWELL_MS / 2);
    };
    const io = new IntersectionObserver(measure);
    marks.forEach(el => io.observe(el));
    window.addEventListener('scroll', measure, { passive: true });
    return () => { io.disconnect(); window.removeEventListener('scroll', measure); window.clearTimeout(timer); };
  }, [hist.data, visit.data, groups]);
  // Oxirigacha koʻrildi — serverga yoziladi (kim, qachon); shundan keyin karta ochilishi mumkin.
  useEffect(() => {
    if (!hist.data?.required || hist.data.seen || left > 0 || !full.length || marking.current) return;
    marking.current = true;
    post<History>(`/api/visits/${id}/history/seen`).then(h => qc.setQueryData(['visits', id, 'history'], h)).catch(setError).finally(() => { marking.current = false; });
  }, [hist.data, left, full.length, id, qc]);
  // Oyna ochiq paytda orqadagi tarixga klaviatura bilan oʻtilmaydi.
  useLayoutEffect(() => { page.current?.toggleAttribute('inert', narrow && win === 'open'); }, [win, narrow]);
  // Yigʻish: panel oʻngga suriladi, harakat tugagach yashiriladi (harakat oʻchirilgan boʻlsa — darhol).
  const target = useRef<string | null>(null);
  const minimize = () => setWin('leaving');
  // Chap chetdagi tutqich: oʻngga tortilsa panel barmoq bilan birga suriladi; kengligining choragidan oshsa — yigʻiladi,
  // aks holda joyiga qaytadi. Shunchaki bosish ham yigʻadi.
  const winRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; dx: number } | null>(null);
  const setShift = (dx: number) => winRef.current?.style.setProperty('--drag', `${dx}px`);
  const grip = {
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => { drag.current = { x: e.clientX, dx: 0 }; e.currentTarget.setPointerCapture(e.pointerId); winRef.current?.setAttribute('data-dragging', ''); },
    onPointerMove: (e: React.PointerEvent<HTMLButtonElement>) => { if (!drag.current) return; drag.current.dx = Math.max(0, e.clientX - drag.current.x); setShift(drag.current.dx); },
    onPointerUp: () => {
      const d = drag.current; drag.current = null;
      winRef.current?.removeAttribute('data-dragging');
      if (!d) return;
      const width = winRef.current?.getBoundingClientRect().width ?? 1;
      if (d.dx < 4 || d.dx > width / 4) minimize(); else setShift(0);
    },
  };
  // Qisqachaga bosildi: karta yigʻiladi, tarix varaqlari qaytadi va shu karta ekranga keltiriladi.
  const pick = (cardId: string) => { target.current = cardId; minimize(); };
  useEffect(() => {
    if (win !== 'min' || !target.current) return;
    document.querySelector(`[data-history="${target.current}"]`)?.scrollIntoView({ block: 'start' });
    target.current = null;
  }, [win]);
  useEffect(() => {
    if (win !== 'leaving') return;
    const timer = window.setTimeout(() => setWin('min'), leaveMs());
    return () => window.clearTimeout(timer);
  }, [win]);

  if (visit.isPending || hist.isPending) return <><h1>{t('hist.title')}</h1><Skeleton rows={5} /></>;
  const failed = visit.error ?? hist.error;
  if (failed) {
    const known = failed instanceof ApiError ? CLOSED[failed.code] : undefined;
    return (
      <><h1>{t('hist.title')}</h1>
        {known ? <Note kind="info" title={t(known.title)} text={t(known.text)} /> : <ErrorNote error={failed} retry={() => { void visit.refetch(); void hist.refetch(); }} />}
        <div className="row"><Btn level="primary" id="primary" icon="right" onClick={onLeave}>{t('visit.backToQueue')}</Btn></div>
      </>
    );
  }
  const v = visit.data!, h = hist.data!;
  // Keng ekranda yangi karta ochiq: tarixdan faqat qisqacha qoladi, karta keng ochiladi.
  const brief = win === 'open' && !narrow && items.length > 0;
  const byGroup = new Map<string, HistoryItem[]>();
  for (const x of old) byGroup.set(x.group, [...(byGroup.get(x.group) ?? []), x]);

  return (
    <>
      <div ref={page} className={`stack stack--loose${brief ? ' hist--brief' : ''}`} id="history">
        <PatientHead patient={v.patient} stage={v.stage} urgent={v.urgent} />
        <div className="row row--between">
          <div className="stack stack--tight"><h1>{t('hist.title')}</h1>
            <p className="muted">{items.length ? t('hist.lead', { n: items.length, full: Math.min(h.full, items.length) }) : t('hist.none')}</p></div>
          <Btn level="text" icon="list" onClick={onLeave}>{t('visit.backToQueue')}</Btn>
        </div>
        {!items.length && <Empty icon="doc" title={t('hist.empty.title')} text={t('hist.empty.text')} />}
        <div className="stack" id="hist-old">
          {[...byGroup.keys()].sort().map(g => {
            const isOpen = !!groups[g], list = byGroup.get(g) ?? [];
            return (
              <div key={g} className="stack stack--tight" data-group={g}>
                <button type="button" className="list-row card" aria-expanded={isOpen} onClick={() => setGroups(o => ({ ...o, [g]: !o[g] }))}>
                  <Icon name={isOpen ? 'down' : 'right'} sm />
                  <span className="grow strong">{t('hist.group', { year: g.slice(0, 4), month: t(MONTHS[Number(g.slice(5, 7)) - 1] ?? 'month.1') })}</span>
                  <span className="muted small">{t('hist.count', { n: list.length })}</span>
                </button>
                {isOpen && list.map(x => <HistoryCard key={x.id} item={x} n={items.indexOf(x) + 1} total={items.length} onPick={brief ? pick : undefined} />)}
              </div>
            );
          })}
        </div>
        <div className="stack" id="hist-full">{full.map((x, i) => <HistoryCard key={x.id} item={x} last={i === full.length - 1} n={items.indexOf(x) + 1} total={items.length} onPick={brief ? pick : undefined} />)}</div>
        {error ? <ErrorNote error={error} /> : null}
        <div className="dock" id="dock">
          {win === 'min'
            ? <div className="row row--between"><span className="row"><Icon name="doc" sm /><span id="dock-step">{t('hist.minimized', { step })}</span></span>
                <Btn level="primary" id="primary" onClick={() => setWin('open')}>{t('hist.restore')}</Btn></div>
            : win === 'none'
              ? <Btn level="primary" id="primary" icon="plus" why={h.can_open ? [] : [t('hist.why', { n: Math.max(left, 1) })]} whyLead={t('common.because')} onClick={() => setWin('open')}>{t('hist.open')}</Btn>
              : null}
        </div>
      </div>
      {win === 'min' && (
        <button type="button" className="win-edge" id="win-edge" onClick={() => { setShift(0); setWin('open'); }} aria-label={t('hist.restore')} title={t('hist.restore')}>
          <Icon name="right" sm className="win-edge__arrow" /><span className="win-edge__text">{t('hist.edge')}</span><span className="win-edge__step">{step}</span>
        </button>
      )}
      {win !== 'none' && (
        <div ref={winRef} className={`win${items.length ? ' win--wide' : ''}`} id="win" hidden={win === 'min'} data-leaving={win === 'leaving' ? '' : undefined}>
          {narrow && <div className="win__scrim" />}
          {!narrow && (
            <button type="button" className="win__grip" id="win-grip" aria-label={t('hist.grip')} title={t('hist.grip')} {...grip}>
              <span className="win__dots" aria-hidden="true" /><Icon name="right" sm />
            </button>
          )}
          <div className="win__body">
          <section className="win__panel stack stack--loose" role="dialog" aria-modal={narrow} aria-label={t('hist.new')}>
            <div className="row row--between">
              <h1>{v.stage === 'emergency' ? t('hist.newEmergency') : t('hist.new')}</h1>
              <Btn level="secondary" icon="down" id="win-min" onClick={minimize}>{items.length ? t('hist.minimize') : t('hist.minimizeNoHistory')}</Btn>
            </div>
            <CardGate id={id} onLeave={onLeave}>{(card, reload) => <VisitCard card={card} onLeave={onLeave} onStep={setStep} reload={reload} inWin />}</CardGate>
          </section>
          </div>
        </div>
      )}
    </>
  );
}
