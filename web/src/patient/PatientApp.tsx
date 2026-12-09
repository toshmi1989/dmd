import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { loc, locAny, t, type Key } from '../i18n';
import type { Values } from '../lib/conditions';
import { ApiError, errorText, get, post } from '../lib/api';
import type { CabinetBooking, CabinetConfig, CabinetMe, CabinetNotice, CabinetSlot } from '../lib/cabinet';
import { fmtDateTime, today } from '../lib/format';
import type { PhRx } from '../lib/pharmacy';
import type { OrderDetail } from '../lib/orders';
import { FlagTag, refText } from '../sections/lab/Lab';
import { Application } from '../sections/visit/Registry';
import { ScreeningTab, useScreening } from './Screening';
import type { Patient } from '../lib/visits';
import { Icon, type IconName } from '../ui/Icon';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Select, Skeleton, Status, Tag } from '../ui/kit';

/* Bemor kabineti (mobil): Telegram WebView ichida ham, oddiy brauzerda ham ishlaydi. Faqat oʻylab topilgan maʼlumotlar (sinov konturi). */

type Tab = 'home' | 'screening' | 'book' | 'results' | 'rx' | 'notices';
const TABS: { code: Tab; icon: IconName; label: Key }[] = [
  { code: 'home', icon: 'home', label: 'm.tab.home' }, { code: 'screening', icon: 'heart', label: 'm.tab.screening' }, { code: 'book', icon: 'calendar', label: 'm.tab.book' }, { code: 'results', icon: 'flask', label: 'm.tab.results' },
  { code: 'rx', icon: 'doc', label: 'm.tab.rx' }, { code: 'notices', icon: 'message', label: 'm.tab.notices' },
];
const STATE: Record<string, Key> = { waiting: 'm.book.waiting', taken: 'm.book.taken', cancelled: 'm.book.cancelled', no_show: 'm.book.noShow' };
const RX: Record<string, Key> = { issued: 'ph.rx.state.issued', partial: 'ph.rx.state.partial', dispensed: 'ph.rx.state.dispensed' };

type TgWebApp = { initData: string; ready: () => void; expand: () => void };
const savedHash = () => (window as unknown as { __tgHash?: string }).__tgHash ?? '';
const insideTelegram = () => /Telegram/i.test(navigator.userAgent) || /tgWebAppData/.test(window.location.hash + savedHash());
/** Telegram skripti hashdan oʻqiy olmagan boʻlsa (manzil #/m ga oʻtkazilgan) — saqlangan hashdan. */
const savedInitData = () => new URLSearchParams(savedHash().replace(/^#/, '')).get('tgWebAppData') ?? '';
let tgApp: Promise<TgWebApp | null> | null = null;

/** Telegram WebApp skripti — bir marta yuklanadi; Telegramdan tashqarida — null. */
function telegramApp(): Promise<TgWebApp | null> {
  if (!insideTelegram()) return Promise.resolve(null);
  tgApp ??= new Promise(done => {
    const s = document.createElement('script');
    s.src = 'https://telegram.org/js/telegram-web-app.js';
    s.onload = () => {
      const w = (window as unknown as { Telegram?: { WebApp?: TgWebApp } }).Telegram?.WebApp ?? null;
      if (w) { w.ready(); w.expand(); }
      done(w && !w.initData && savedInitData() ? { ...w, ready: w.ready, expand: w.expand, initData: savedInitData() } : w);
    };
    s.onerror = () => done(null);
    document.head.appendChild(s);
  });
  return tgApp;
}

/** Kabinet ichida: chat hali bogʻlanmagan boʻlsa — imzolangan maʼlumot bilan bogʻlanadi (bildirishnomalar shu chatga keladi). */
function useTelegram(linked: boolean | undefined, enabled: boolean) {
  useEffect(() => {
    if (!enabled || linked) return;
    void telegramApp().then(w => { if (w?.initData) post('/api/m/telegram', { init_data: w.initData }).catch(() => undefined); });
  }, [enabled, linked]);
}

/** Botdan ochilgan va chat avval bogʻlangan boʻlsa — PINFLsiz kirish. */
function useTelegramLogin(need: boolean, onDone: () => void) {
  const [tried, setTried] = useState(false);
  useEffect(() => {
    if (!need || tried) return;
    setTried(true);
    void telegramApp().then(w => { if (w?.initData) post('/api/m/tg-login', { init_data: w.initData }).then(onDone).catch(() => undefined); });
  }, [need, tried, onDone]);
}

function Auth({ cfg, onDone }: { cfg: CabinetConfig; onDone: () => void }) {
  const [mode, setMode] = useState<'login' | 'reg'>('login');
  const [f, setF] = useState({ pinfl: '', birth: '', fam: '', ism: '', sharif: '', phone: '', sex: '', node_id: cfg.orgs[0]?.id ?? '' });
  const set = (k: keyof typeof f) => (v: string) => setF(p => ({ ...p, [k]: v }));
  const go = useMutation({ mutationFn: () => (mode === 'login' ? post('/api/m/login', { pinfl: f.pinfl, birth: f.birth }) : post('/api/m/register', f)), onSuccess: onDone });
  const why = mode === 'login' ? [!f.pinfl && t('m.pinfl'), !f.birth && t('m.birth')] : [!f.pinfl && t('m.pinfl'), !f.birth && t('m.birth'), !f.fam && t('m.fam'), !f.ism && t('m.ism'), !f.sex && t('patient.sex')];
  return (
    <div className="m-card stack" data-m-auth>
      <div className="m-logo" aria-hidden="true">D</div>
      <h1>{t('m.title')}</h1>
      <Note kind="warn" title={t('m.fictional')} />
      {!cfg.enabled ? <Note kind="info" title={t('m.off')} /> : <>
        <Seg name="m-mode" label={t('m.title')} value={mode} onChange={v => setMode(v as 'login' | 'reg')} options={[{ v: 'login', l: t('m.login') }, { v: 'reg', l: t('m.register') }]} />
        <Field id="m-pinfl" label={t('m.pinfl')} hint={mode === 'reg' ? t('m.pinflHint') : undefined} value={f.pinfl} onChange={set('pinfl')} inputMode="numeric" mono />
        <Field id="m-birth" type="date" label={t('m.birth')} value={f.birth} onChange={set('birth')} />
        {mode === 'reg' && <>
          <Field id="m-fam" label={t('m.fam')} value={f.fam} onChange={set('fam')} />
          <Field id="m-ism" label={t('m.ism')} value={f.ism} onChange={set('ism')} />
          <Field id="m-sharif" label={t('m.sharif')} value={f.sharif} onChange={set('sharif')} />
          <div className="field"><span className="field__label">{t('patient.sex')}</span><Seg name="m-sex" label={t('patient.sex')} value={f.sex} onChange={set('sex')} options={[{ v: 'f', l: t('patient.sex.f') }, { v: 'm', l: t('patient.sex.m') }]} /></div>
          <Field id="m-phone" label={t('m.phone')} value={f.phone} onChange={set('phone')} />
          <Select id="m-node" label={t('m.clinic')} value={f.node_id} onChange={set('node_id')} options={cfg.orgs.map(o => ({ v: o.id, l: [...o.path.slice(-1), o.name].join(' · ') }))} />
        </>}
        {go.isError && <Note kind="danger" title={errorText(go.error)} />}
        <Btn level="primary" id="m-go" icon="check" busy={go.isPending} why={why.filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => go.mutate()}>{mode === 'login' ? t('m.login') : t('m.register')}</Btn>
      </>}
      <a className="small" href="#/login">{t('m.staff')}</a>
    </div>
  );
}

function Home({ me, go }: { me: CabinetMe; go: (t: Tab) => void }) {
  const bookings = useQuery({ queryKey: ['m', 'bookings'], queryFn: () => get<CabinetBooking[]>('/api/m/bookings') });
  const next = bookings.data?.find(b => b.state === 'waiting');
  const scr = useScreening();
  const scrOpen = scr.data && scr.data.forms.length > 0 && scr.data.survey?.state !== 'done';
  return (
    <div className="stack" data-m-home>
      <section className="m-card stack stack--tight"><h2>{me.patient.full_name}</h2>
        <p className="muted">{t('patient.ageValue', { n: me.patient.age })} · {me.node}</p>
        {me.patient.allergies.length > 0 && <Status kind="danger">{me.patient.allergies.join(', ')}</Status>}</section>
      {scrOpen && <section className="m-card stack stack--tight" data-m-scr-due>
        <p className="label-caps">{t('m.tab.screening')}</p>
        <p>{t('m.scr.due', { programs: scr.data.due.map(d => loc(d.title)).join(', ') })}</p>
        <div className="row"><Btn level="primary" icon="heart" onClick={() => go('screening')}>{scr.data.survey ? t('m.scr.continue') : t('m.scr.start')}</Btn></div>
      </section>}
      <section className="m-card stack stack--tight" aria-label={t('m.next')}>
        <p className="label-caps">{t('m.next')}</p>
        {next ? <p className="strong" data-next>{next.date} · {next.time}{next.urgent ? ' · ' + t('queue.urgent') : ''}</p> : <p className="muted">{t('m.noNext')}</p>}
        <div className="row"><Btn level="primary" icon="calendar" onClick={() => go('book')}>{t('m.tab.book')}</Btn>{me.unread > 0 && <Btn level="secondary" icon="message" onClick={() => go('notices')}>{t('m.unread', { n: me.unread })}</Btn>}</div>
      </section>
    </div>
  );
}

function Book({ me }: { me: CabinetMe }) {
  const qc = useQueryClient();
  const [date, setDate] = useState(today());
  const [time, setTime] = useState('');
  const [app, setApp] = useState<Values>({});
  const slots = useQuery({ queryKey: ['m', 'slots', date], queryFn: () => get<CabinetSlot[]>(`/api/m/slots?date=${date}`), enabled: !!date });
  const mine = useQuery({ queryKey: ['m', 'bookings'], queryFn: () => get<CabinetBooking[]>('/api/m/bookings') });
  const done = () => { void qc.invalidateQueries({ queryKey: ['m'] }); };
  const book = useMutation({ mutationFn: () => post<CabinetBooking>('/api/m/bookings', { date, time, application: app }), onSuccess: () => { setTime(''); setApp({}); done(); } });
  const cancel = useMutation({ mutationFn: (id: string) => post(`/api/m/bookings/${id}/cancel`), onSuccess: done });
  const patient = useMemo(() => me.patient as unknown as Patient, [me.patient]);
  const why = [!time && t('reg.slot'), !String(app['problem'] ?? '').trim() && t('m.problem')].filter((x): x is string => !!x);
  const urgent = Object.keys(app).some(k => k.startsWith('rf_') && app[k] === 'yes');
  return (
    <div className="stack" data-m-book>
      <section className="m-card stack">
        <h2>{t('m.tab.book')}</h2>
        <Field id="m-date" type="date" label={t('reg.date')} value={date} onChange={v => { setDate(v); setTime(''); }} />
        {slots.isPending ? <Skeleton rows={1} /> : slots.isError ? <ErrorNote error={slots.error} retry={() => void slots.refetch()} />
          : !slots.data.length ? <p className="muted">{t('reg.slots.none')}</p>
          : <Seg name="m-slot" label={t('reg.slot')} value={time} onChange={setTime} options={slots.data.filter(s => s.free).map(s => ({ v: s.time, l: s.time }))} />}
        <Application answers={app} setAnswers={setApp} patient={patient} />
        {urgent && <Note kind="danger" title={t('m.call103')} />}
        {book.isError && <Note kind="danger" title={errorText(book.error)} />}
        <Btn level="primary" id="m-book" icon="check" busy={book.isPending} why={why} whyLead={t('common.because')} onClick={() => book.mutate()}>{t('reg.book')}</Btn>
      </section>
      <section className="stack" aria-labelledby="h-mine"><h2 id="h-mine">{t('m.mine')}</h2>
        {!mine.data?.length ? <p className="muted">{t('m.noBookings')}</p>
          : <ul className="plain-list m-card card--list">{mine.data.map(b => (
              <li key={b.id} className="list-row" data-booking={b.id} data-state={b.state}><span className="grow strong">{b.date} · {b.time}</span><Status kind={b.state === 'taken' ? 'ok' : b.state === 'waiting' ? 'info' : 'warn'}>{t(STATE[b.state] ?? 'm.book.waiting')}</Status>
                {b.state === 'waiting' && <Btn level="text" busy={cancel.isPending} onClick={() => cancel.mutate(b.id)}>{t('reg.cancel')}</Btn>}</li>))}</ul>}
        {cancel.isError && <Note kind="danger" title={errorText(cancel.error)} />}
      </section>
    </div>
  );
}

function Results() {
  const q = useQuery({ queryKey: ['m', 'results'], queryFn: () => get<OrderDetail[]>('/api/m/results') });
  return (
    <div className="stack" data-m-results>
      <h2>{t('m.tab.results')}</h2>
      {q.isPending ? <Skeleton rows={3} /> : q.isError ? <ErrorNote error={q.error} retry={() => void q.refetch()} />
        : !q.data.length ? <Empty icon="flask" title={t('m.results.empty')} text={t('m.results.hint')} />
        : q.data.map(o => (
          <article key={o.id} className="m-card stack stack--tight" data-result={o.code}>
            <h3>{o.titles.map(x => locAny(x)).join(', ') || o.code}</h3>
            {o.protocol && <p>{o.protocol.conclusion}</p>}
            {o.tests.map(tt => (
              <table key={tt.code} className="table"><caption className="small muted">{locAny(tt.title)}</caption><tbody>{tt.params.map(p => (
                <tr key={p.code}><td>{locAny(p.title)}</td><td>{p.value === 'TG' ? '—' : p.value === null ? '' : `${String(p.value).replace('.', ',')} ${p.unit}`}</td><td className="small muted">{refText(p)}</td><td><FlagTag flag={p.flag} /></td></tr>))}</tbody></table>
            ))}
          </article>
        ))}
    </div>
  );
}

function Rx() {
  const q = useQuery({ queryKey: ['m', 'rx'], queryFn: () => get<PhRx[]>('/api/m/prescriptions') });
  return (
    <div className="stack" data-m-rx>
      <h2>{t('m.tab.rx')}</h2>
      {q.isPending ? <Skeleton rows={2} /> : !q.data?.length ? <Empty icon="doc" title={t('m.rx.empty')} text={t('m.rx.hint')} />
        : <ul className="plain-list m-card card--list">{q.data.map(r => (
            <li key={r.id} className="list-row" data-rx={r.drug} data-state={r.state}><span className="grow stack stack--tight"><span className="strong">{r.title ? locAny(r.title) : r.drug}</span><span className="small" lang="la">{r.line}</span></span>
              <Status kind={r.state === 'dispensed' ? 'ok' : r.state === 'partial' ? 'warn' : 'info'}>{t(RX[r.state] ?? 'ph.rx.state.issued')}</Status>{r.reimb && <Tag kind="ok" icon="check">{t('ph.reimb')}</Tag>}</li>))}</ul>}
    </div>
  );
}

function Notices() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['m', 'notices'], queryFn: () => get<CabinetNotice[]>('/api/m/notices') });
  useEffect(() => { if (q.data?.some(n => !n.read)) post('/api/m/notices/read').then(() => qc.invalidateQueries({ queryKey: ['m', 'me'] })).catch(() => undefined); }, [q.data, qc]);
  return (
    <div className="stack" data-m-notices>
      <h2>{t('m.tab.notices')}</h2>
      {q.isPending ? <Skeleton rows={3} /> : !q.data?.length ? <Empty icon="message" title={t('m.notices.empty')} text={t('m.notices.hint')} />
        : <ul className="plain-list stack stack--tight">{q.data.map(n => (
            <li key={n.id} className="m-card stack stack--tight" data-notice={n.kind} data-unread={n.read ? undefined : ''}><p>{locAny(n.text)}</p><p className="small muted">{fmtDateTime(n.at)}</p></li>))}</ul>}
    </div>
  );
}

export function PatientApp() {
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ['m', 'config'], queryFn: () => get<CabinetConfig>('/api/m/config') });
  const me = useQuery({ queryKey: ['m', 'me'], queryFn: () => get<CabinetMe>('/api/m/me'), retry: false });
  const [tab, setTab] = useState<Tab>('home');
  useTelegram(me.data?.telegram, !!me.data);
  const refresh = useCallback(() => { void qc.invalidateQueries({ queryKey: ['m'] }); }, [qc]);
  useTelegramLogin(me.isError, refresh);
  const out = useMutation({ mutationFn: () => post('/api/auth/logout'), onSuccess: () => { qc.clear(); window.location.hash = '#/m'; window.location.reload(); } });
  if (cfg.isPending || me.isPending) return <div className="m-root"><Skeleton rows={4} /></div>;
  const notPatient = me.error instanceof ApiError && me.error.code === 'cabinet.not_patient';
  if (me.data) {
    return (
      <div className="m-root" data-m-app>
        <header className="m-head"><span className="strong">{t('m.title')}</span><Btn level="text" icon="lock" id="m-logout" busy={out.isPending} onClick={() => out.mutate()}>{t('common.logout')}</Btn></header>
        <main className="m-main screen-enter" key={tab}>
          {tab === 'home' && <Home me={me.data} go={setTab} />}{tab === 'screening' && <ScreeningTab me={me.data} />}{tab === 'book' && <Book me={me.data} />}{tab === 'results' && <Results />}{tab === 'rx' && <Rx />}{tab === 'notices' && <Notices />}
        </main>
        <nav className="m-tabs" aria-label={t('m.title')}>
          {TABS.map(x => <button key={x.code} type="button" className="m-tab" aria-current={tab === x.code ? 'page' : undefined} data-tab={x.code} onClick={() => setTab(x.code)}>
            <Icon name={x.icon} sm />{t(x.label)}{x.code === 'notices' && me.data.unread > 0 && <span className="m-badge">{me.data.unread}</span>}</button>)}
        </nav>
      </div>
    );
  }
  return (
    <div className="m-root">
      {notPatient && <Note kind="info" title={t('m.notPatient')} />}
      {cfg.data ? <Auth cfg={cfg.data} onDone={refresh} /> : <ErrorNote error={cfg.error} retry={() => void cfg.refetch()} />}
    </div>
  );
}
