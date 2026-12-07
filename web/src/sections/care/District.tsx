import { useQuery } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { loc, t } from '../../i18n';
import { get } from '../../lib/api';
import type { Text } from '../../lib/forms';
import { fmtDate } from '../../lib/format';
import type { Workplace } from '../../lib/types';
import { Icon } from '../../ui/Icon';
import { Btn, Empty, ErrorNote, Skeleton, Status } from '../../ui/kit';
import { CallPlan } from './CallSim';
import { RemoteActions, SurveyList } from './RemoteSurvey';

/* «Mening uchastkam» — boshqaruv paneli: menga biriktirilgan aholi (oilaviy shifokor yoki oilaviy hamshira), reja va koʻrsatkichlar.
   Tuzilishi: yorliqlar (Umumiy · Reja · Homiladorlar · Dispanser · Skrining · Emlash). «Umumiy»da — koʻrsatkichlar (12-ilova) chiziqli
   indikator bilan, «Eʼtibor talab qiladi» roʻyxati, aholi tarkibi va xavf guruhlari grafiklari, 4 haftalik yuklama.
   Har bir raqam — odamlar roʻyxati: bosilsa, oʻng panelda kimlar va nega ekani chiqadi; bemor kartasiga oʻtish mumkin.
   Hisoblash serverda (care/district.py); grafiklar — SVG, ranglar tokenlardan (--chart-*), qiymatlar doim yozuv bilan. */

type Member = { id: string; full_name: string; sex: string; age: number; age_months: number; why: string; last: string | null };
type Segment = { id: string; section: string; title: Text; of: string | null; tone: '' | 'warn' | 'bad'; count: number; members: Member[] };
type Kpi = { code: string; title: Text; target: number; penalty: number | null; low: 'penalty' | 'zero' | null; done: number; of: number; pct: number | null; state: 'ok' | 'warn' | 'bad' | 'none' | 'no_calendar' | 'draft'; ref: string };
type Week = { week: number; patronage: number; dispensary: number; vaccination: number };
type Board = { date: string; who: 'doctor' | 'nurse'; total: number; kpis: Kpi[]; weeks: Week[]; segments: Segment[] };

const TABS = ['overview', 'plan', 'preg', 'disp', 'scr', 'remote', 'vac'] as const;
type Tab = (typeof TABS)[number];
const TAB_K = { overview: 'district.tab.overview', plan: 'district.tab.plan', preg: 'district.tab.preg', disp: 'district.tab.disp', scr: 'district.tab.scr', remote: 'district.tab.remote', vac: 'district.tab.vac' } as const;
const TAB_SECTIONS: Record<Exclude<Tab, 'overview'>, Sec[]> = { plan: ['plan', 'work'], preg: ['preg'], disp: ['disp'], scr: ['scr'], remote: ['remote'], vac: ['vac'] };
const SEC_K = { plan: 'district.sec.plan', work: 'district.sec.work', preg: 'district.sec.preg', disp: 'district.sec.disp', scr: 'district.sec.scr', remote: 'district.sec.remote', vac: 'district.sec.vac' } as const;
type Sec = keyof typeof SEC_K;
const ATTENTION = ['ev_over', 'inf_nov', 'vac_over', 'd_over', 'pg_late', 'pg_edd', 'ev_today', 'd_gap', 'scr_any', 'novisit', 'vac_review', 'vac_soon'];
const KPI_KIND = { ok: 'ok', warn: 'warn', bad: 'danger', none: 'info', no_calendar: 'info', draft: 'info' } as const;
const KPI_STATE = { ok: 'district.kpi.ok', warn: 'district.kpi.warn', bad: 'district.kpi.bad', none: 'district.kpi.none', no_calendar: 'district.kpi.noCalendar', draft: 'district.kpi.draft' } as const;
const stateKey = (k: Kpi) => (k.state === 'bad' && k.low === 'zero' ? 'district.kpi.badZero' : KPI_STATE[k.state]);
const KINDS = ['patronage', 'dispensary', 'vaccination'] as const;
const KIND_K = { patronage: 'care.kind.patronage', dispensary: 'care.kind.dispensary', vaccination: 'care.kind.vaccination' } as const;
const RISK_TONE: Record<string, string> = { rg1: 'r1', rg2: 'r2', rg3: 'r3', rg4: 'r4', rg0: 'r0' };

const ageText = (m: Member) => (m.age >= 1 ? t('patient.ageValue', { n: m.age }) : t('district.months', { n: m.age_months }));
const pct = (n: number, of: number) => (of ? Math.round((n * 100) / of) : 0);

/* Chiziqli indikator: kulrang yoʻlak, jarima zonasi (0…penalty), maqsad belgisi, qiymat. Matn — HTML'da, SVG faqat shakl. */
function Bullet({ k }: { k: Kpi }) {
  const v = k.pct ?? 0;
  return (
    <svg className="dash-bullet" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
      <rect className="dash-bullet__track" x="0" y="2" width="100" height="6" rx="1" />
      {k.penalty !== null && <rect className={`dash-bullet__zone dash-bullet__zone--${k.low ?? 'penalty'}`} x="0" y="2" width={k.penalty} height="6" />}
      {k.pct !== null && <rect className={`dash-bullet__bar dash-bullet__bar--${k.state}`} x="0" y="3" width={v} height="4" />}
      <rect className="dash-bullet__target" x={k.target - 0.5} y="0" width="1" height="10" />
    </svg>
  );
}

function KpiTile({ k }: { k: Kpi }) {
  return (
    <li className="dash-kpi" data-kpi={k.code} data-state={k.state}>
      <span className="dash-kpi__title">{loc(k.title)}</span>
      <span className="dash-kpi__row">
        <span className="dash-kpi__value">{k.pct === null ? '—' : `${k.pct} %`}</span>
        <Status kind={KPI_KIND[k.state]}>{t(stateKey(k))}</Status>
      </span>
      <Bullet k={k} />
      <span className="dash-kpi__meta">
        {k.state === 'no_calendar' ? t('district.kpi.noCalendarText') : k.state === 'draft' ? t('district.kpi.draftText') : t('district.kpi.of', { done: k.done, of: k.of })}
        {' · '}{t('district.kpi.target', { n: k.target })}{k.penalty !== null ? ` · ${t(k.low === 'zero' ? 'district.kpi.zero' : 'district.kpi.penalty', { n: k.penalty })}` : ''}
      </span>
      <details className="dash-ref"><summary>{t('district.ref')}</summary><p>{k.ref}</p></details>
    </li>
  );
}

/* Segmentlar roʻyxati: nom, ulush chizigʻi, son. Bosilsa — oʻng panelda odamlar. */
function SegList({ segs, sel, pick, total, label }: { segs: Segment[]; sel: string | null; pick: (id: string) => void; total?: number; label: string }) {
  return (
    <ul className="dash-segs" aria-label={label}>
      {segs.map(s => (
        <li key={s.id}>
          <button type="button" className="dash-seg" data-seg={s.id} data-count={s.count} data-tone={s.tone || 'plain'} data-empty={s.count === 0 ? 'true' : 'false'} aria-pressed={sel === s.id} onClick={() => pick(s.id)}>
            <span className="dash-seg__dot" aria-hidden="true" />
            <span className="dash-seg__title">{loc(s.title)}</span>
            {total ? <svg className="dash-seg__share" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true"><rect className="dash-share__track" width="100" height="6" rx="1" /><rect className="dash-share__bar" width={pct(s.count, total)} height="6" rx="1" /></svg> : <span />}
            <span className="dash-seg__count">{s.count}</span>
            <Icon name="right" sm />
          </button>
        </li>))}
    </ul>
  );
}

function Members({ s, close, who }: { s: Segment | undefined; close: () => void; who: string }) {
  const navigate = useNavigate();
  const ref = useRef<HTMLElement>(null);
  useEffect(() => { if (s && window.matchMedia('(max-width: 60rem)').matches) ref.current?.scrollIntoView({ block: 'start' }); }, [s]);
  if (!s) return <aside className="dash-panel dash-panel--empty"><Icon name="users" /><p className="muted small">{t('district.pick')}</p></aside>;
  return (
    <aside ref={ref} className="dash-panel" id="district-members" data-members={s.id} aria-label={loc(s.title)}>
      <div className="dash-panel__head">
        <span className="stack stack--tight"><span className="label-caps">{t('district.list')}</span><h3>{loc(s.title)}</h3></span>
        <span className="row"><span className="dash-panel__count">{s.count}</span><Btn level="text" onClick={close}>{t('district.close')}</Btn></span>
      </div>
      {s.members.length === 0 ? <p className="muted small">{t('district.nobody')}</p> : (
        <ul className="plain-list dash-people">
          {s.members.map(m => (
            <li key={m.id} className="dash-person" data-member={m.id}>
              <span className="dash-person__avatar" aria-hidden="true">{m.full_name.slice(0, 1)}</span>
              <span className="dash-person__main">
                <span className="strong">{m.full_name}</span>
                <span className="small muted">{ageText(m)} · {t('district.last', { d: m.last ? fmtDate(m.last) : '—' })}</span>
                {m.why && <span className="small dash-person__why">{m.why}</span>}
                {s.section === 'remote' && s.id !== 'rm_excluded' && <RemoteActions patientId={m.id} who={who} />}
              </span>
              <Btn level="secondary" icon="right" onClick={() => navigate(`/s/care_patient?p=${m.id}`)}>{t('district.card')}</Btn>
            </li>))}
        </ul>)}
    </aside>
  );
}

/* Aholi tarkibi: gorizontal ustunlar (yosh guruhlari), son va ulush yozuv bilan. */
function AgeBars({ segs, total, sel, pick }: { segs: Segment[]; total: number; sel: string | null; pick: (id: string) => void }) {
  return (
    <ul className="dash-bars" aria-label={t('district.sec.base')}>
      {segs.map(s => (
        <li key={s.id}>
          <button type="button" className="dash-bar" data-seg={s.id} data-count={s.count} aria-pressed={sel === s.id} onClick={() => pick(s.id)}>
            <span className="dash-bar__label">{loc(s.title)}</span>
            <svg className="dash-bar__plot" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
              <rect className="dash-share__track" width="100" height="10" rx="1" />
              <rect className="dash-bar__fill" width={Math.max(pct(s.count, total), s.count ? 1 : 0)} height="10" rx="1"><title>{`${loc(s.title)}: ${s.count}`}</title></rect>
            </svg>
            <span className="dash-bar__value"><span className="strong">{s.count}</span> <span className="muted small">{pct(s.count, total)} %</span></span>
          </button>
        </li>))}
    </ul>
  );
}

/* Xavf guruhlari: bitta yigʻma chiziq + izoh (rang, nom, son). */
function RiskBar({ segs, adults, sel, pick }: { segs: Segment[]; adults: number; sel: string | null; pick: (id: string) => void }) {
  let x = 0;
  return (
    <div className="stack stack--tight">
      <svg className="dash-stack" viewBox="0 0 100 10" preserveAspectRatio="none" role="img" aria-label={segs.map(s => `${loc(s.title)}: ${s.count}`).join(', ')}>
        {segs.filter(s => s.count > 0).map(s => {
          const w = (s.count * 100) / Math.max(1, adults);
          const r = <rect key={s.id} className={`dash-stack__part dash-tone--${RISK_TONE[s.id]}`} x={x} width={Math.max(0, w - 0.6)} height="10"><title>{`${loc(s.title)}: ${s.count}`}</title></rect>;
          x += w;
          return r;
        })}
      </svg>
      <ul className="dash-legend">
        {segs.map(s => (
          <li key={s.id}>
            <button type="button" className="dash-legend__item" data-seg={s.id} data-count={s.count} aria-pressed={sel === s.id} onClick={() => pick(s.id)}>
              <span className={`dash-legend__swatch dash-tone--${RISK_TONE[s.id]}`} aria-hidden="true" />
              <span>{loc(s.title)}</span><span className="strong">{s.count}</span>
            </button>
          </li>))}
      </ul>
    </div>
  );
}

/* 4 haftalik yuklama: yigʻma ustunli grafik (patronaj, dispanser, emlash), ustida jami; izoh va jadval. */
function WeekChart({ weeks }: { weeks: Week[] }) {
  const peak = Math.max(1, ...weeks.map(w => w.patronage + w.dispensary + w.vaccination));
  const H = 100, T = 22, W = 360, bw = 44, gap = (W - bw * weeks.length) / weeks.length;
  return (
    <div className="stack stack--tight">
      <ul className="dash-legend" aria-hidden="true">{KINDS.map((k, i) => <li key={k} className="dash-legend__item"><span className={`dash-legend__swatch dash-series--${i + 1}`} /><span>{t(KIND_K[k])}</span></li>)}</ul>
      <svg className="dash-weeks" viewBox={`0 0 ${W} ${T + H + 24}`} role="img" aria-label={weeks.map(w => `${t('district.weekN', { n: w.week })}: ${w.patronage + w.dispensary + w.vaccination}`).join(', ')}>
        <line className="dash-axis" x1="0" x2={W} y1={T + H} y2={T + H} />
        {weeks.map((w, i) => {
          const x = gap / 2 + i * (bw + gap);
          let y = T + H;
          const sum = w.patronage + w.dispensary + w.vaccination;
          return (
            <g key={w.week} data-week={w.week}>
              {KINDS.map((k, j) => {
                const h = (w[k] / peak) * H;
                if (!h) return null;
                y -= h;
                return <rect key={k} className={`dash-series--${j + 1}`} x={x} y={y + 1} width={bw} height={Math.max(0, h - 2)} rx="2"><title>{`${t('district.weekN', { n: w.week })} · ${t(KIND_K[k])}: ${w[k]}`}</title></rect>;
              })}
              <text className="dash-weeks__sum" x={x + bw / 2} y={y - 4} textAnchor="middle">{sum}</text>
              <text className="dash-weeks__label" x={x + bw / 2} y={T + H + 18} textAnchor="middle">{t('district.weekN', { n: w.week })}</text>
            </g>);
        })}
      </svg>
      <table className="table dash-weeks-table visually-hidden">
        <thead><tr><th scope="col">{t('district.week')}</th>{KINDS.map(k => <th key={k} scope="col">{t(KIND_K[k])}</th>)}</tr></thead>
        <tbody>{weeks.map(w => <tr key={w.week}><th scope="row">{t('district.weekN', { n: w.week })}</th>{KINDS.map(k => <td key={k}>{w[k]}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

export function District({ wp }: { wp: Workplace }) {
  const who = wp.role === 'role.patronage_nurse' ? 'nurse' : 'doctor';
  const data = useQuery({ queryKey: ['care', 'district', who], queryFn: () => get<Board>(`/api/care/district?who=${who}`) });
  const [tab, setTab] = useState<Tab>('overview');
  const [sel, setSel] = useState<string | null>(null);
  if (data.isPending) return <><h1>{t('screen.district')}</h1><Skeleton rows={6} /></>;
  if (data.isError) return <><h1>{t('screen.district')}</h1><ErrorNote error={data.error} retry={() => void data.refetch()} /></>;
  const b = data.data;
  if (!b.total) return <><h1>{t('screen.district')}</h1><Empty icon="users" title={t('district.empty.title')} text={t('district.empty.text')} /></>;
  const by = (sec: string) => b.segments.filter(s => s.section === sec);
  const segById = new Map(b.segments.map(s => [s.id, s]));
  const seg = sel ? segById.get(sel) : undefined;
  const pick = (id: string) => setSel(sel === id ? null : id);
  const adults = segById.get('adults')?.count ?? 0;
  const attention = ATTENTION.map(id => segById.get(id)).filter((s): s is Segment => !!s && s.count > 0);
  const badIn = (tb: Tab) => tb === 'overview' ? 0 : b.segments.filter(s => (TAB_SECTIONS[tb] as string[]).includes(s.section) && s.tone === 'bad').reduce((n, s) => n + s.count, 0);
  const go = (tb: Tab) => { setTab(tb); setSel(null); };
  const kpiOrder = [...b.kpis].sort((x, y) => Number(x.state === 'no_calendar' || x.state === 'draft') - Number(y.state === 'no_calendar' || y.state === 'draft'));

  return (
    <div className="dash">
      <header className="dash-head">
        <div className="stack stack--tight">
          <span className="label-caps">{t(who === 'nurse' ? 'district.role.nurse' : 'district.role.doctor')}</span>
          <h1>{t('screen.district')}</h1>
          <p className="muted small" id="district-lead">{t(who === 'nurse' ? 'district.lead.nurse' : 'district.lead.doctor', { n: b.total, d: fmtDate(b.date) })}</p>
        </div>
        <dl className="dash-facts">
          {(['all', 'kids', 'adults', 'pg_all', 'd_reg'] as const).map(id => segById.get(id) && (
            <div key={id} className="dash-fact"><dt>{loc(segById.get(id)!.title)}</dt><dd>{segById.get(id)!.count}</dd></div>))}
        </dl>
      </header>

      <div className="dash-tabs" role="tablist" aria-label={t('screen.district')}>
        {TABS.map(tb => (
          <button key={tb} type="button" role="tab" id={`dtab-${tb}`} aria-selected={tab === tb} className="dash-tab" onClick={() => go(tb)}>
            {t(TAB_K[tb])}{badIn(tb) > 0 && <span className="dash-tab__badge" aria-label={t('district.badCount', { n: badIn(tb) })}>{badIn(tb)}</span>}
          </button>))}
      </div>

      {tab === 'overview' ? (
        <div className="stack" role="tabpanel" aria-labelledby="dtab-overview">
          <section aria-label={t('district.kpis')} className="stack stack--tight">
            <h2 className="dash-h2">{t('district.kpis')}</h2>
            <ul className="plain-list dash-kpis" id="district-kpis">{kpiOrder.map(k => <KpiTile key={k.code} k={k} />)}</ul>
          </section>

          <div className="dash-grid">
            <section className="dash-card" aria-label={t('district.sec.work')}>
              <div className="dash-card__head"><h2 className="dash-h2">{t('district.attention')}</h2><span className="muted small">{t('district.attentionLead')}</span></div>
              {attention.length === 0 ? <p className="muted small">{t('district.nobody')}</p> : <SegList segs={attention} sel={sel} pick={pick} label={t('district.attention')} />}
            </section>
            <Members s={seg} close={() => setSel(null)} who={who} />
          </div>

          <div className="dash-grid dash-grid--even">
            <section className="dash-card" aria-label={t('district.sec.base')}>
              <div className="dash-card__head"><h2 className="dash-h2">{t('district.sec.base')}</h2><span className="muted small">{t('district.people', { n: b.total })}</span></div>
              <AgeBars segs={by('base').filter(s => s.id !== 'all')} total={b.total} sel={sel} pick={pick} />
            </section>
            <section className="dash-card" aria-label={t('district.sec.risk')}>
              <div className="dash-card__head"><h2 className="dash-h2">{t('district.sec.risk')}</h2><span className="muted small">{t('district.riskLead', { n: adults })}</span></div>
              <RiskBar segs={by('risk')} adults={adults} sel={sel} pick={pick} />
              <div className="dash-card__head"><h2 className="dash-h2">{t('district.weeks')}</h2></div>
              <WeekChart weeks={b.weeks} />
            </section>
          </div>
        </div>
      ) : (
        <div className="dash-grid" role="tabpanel" aria-labelledby={`dtab-${tab}`}>
          <div className="stack">
            {tab === 'remote' && <CallPlan who={who} />}
            {TAB_SECTIONS[tab].map(sec => (
              <section key={sec} className="dash-card" data-section={sec} aria-label={t(SEC_K[sec])}>
                <div className="dash-card__head"><h2 className="dash-h2">{t(SEC_K[sec])}</h2></div>
                {sec === 'remote' && <p className="muted small" id="remote-note">{t('district.remote.note')}</p>}
                <SegList segs={by(sec)} sel={sel} pick={pick} label={t(SEC_K[sec])} />
              </section>))}
            {tab === 'remote' && <SurveyList who={who} />}
            {tab === 'plan' && <section className="dash-card" aria-label={t('district.weeks')}><div className="dash-card__head"><h2 className="dash-h2">{t('district.weeks')}</h2></div><WeekChart weeks={b.weeks} /></section>}
          </div>
          <Members s={seg} close={() => setSel(null)} who={who} />
        </div>
      )}
    </div>
  );
}
