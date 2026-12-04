import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { loc, t } from '../../i18n';
import { get } from '../../lib/api';
import type { Text } from '../../lib/forms';
import { fmtDate } from '../../lib/format';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Skeleton, Status } from '../../ui/kit';

/* «Mening uchastkam»: menga biriktirilgan aholi (oilaviy shifokor yoki oilaviy hamshira), reja va koʻrsatkichlar.
   Har bir raqam — odamlar roʻyxati: bosilsa, kimlar ekani va nega shu yerda ekani chiqadi; bemor kartasiga oʻtish mumkin.
   Koʻrsatkichlar va chegaralar — 175-son buyruq, 12-ilova; hisoblash serverda (care/district.py). */

type Member = { id: string; full_name: string; sex: string; age: number; age_months: number; why: string; last: string | null };
type Segment = { id: string; section: string; title: Text; of: string | null; tone: '' | 'warn' | 'bad'; count: number; members: Member[] };
type Kpi = { code: string; title: Text; target: number; penalty: number | null; low: 'penalty' | 'zero' | null; done: number; of: number; pct: number | null; state: 'ok' | 'warn' | 'bad' | 'none' | 'no_calendar' | 'draft'; ref: string };
type Week = { week: number; patronage: number; dispensary: number; vaccination: number };
type Board = { date: string; who: 'doctor' | 'nurse'; total: number; kpis: Kpi[]; weeks: Week[]; segments: Segment[] };

const SECTION = { base: 'district.sec.base', risk: 'district.sec.risk', preg: 'district.sec.preg', disp: 'district.sec.disp', scr: 'district.sec.scr', plan: 'district.sec.plan', work: 'district.sec.work', vac: 'district.sec.vac' } as const;
type Sec = keyof typeof SECTION;
const ORDER: Record<'doctor' | 'nurse', Sec[]> = {
  doctor: ['plan', 'preg', 'disp', 'scr', 'work', 'vac'],
  nurse: ['plan', 'work', 'preg', 'vac', 'scr', 'disp'],
};
const KPI_KIND = { ok: 'ok', warn: 'warn', bad: 'danger', none: 'info', no_calendar: 'info', draft: 'info' } as const;
const KPI_STATE = { ok: 'district.kpi.ok', warn: 'district.kpi.warn', bad: 'district.kpi.bad', none: 'district.kpi.none', no_calendar: 'district.kpi.noCalendar', draft: 'district.kpi.draft' } as const;
const stateKey = (k: Kpi) => (k.state === 'bad' && k.low === 'zero' ? 'district.kpi.badZero' : KPI_STATE[k.state]);
const KINDS = ['patronage', 'dispensary', 'vaccination'] as const;
const KIND_K = { patronage: 'care.kind.patronage', dispensary: 'care.kind.dispensary', vaccination: 'care.kind.vaccination' } as const;

function ageText(m: Member) {
  return m.age >= 1 ? t('patient.ageValue', { n: m.age }) : t('district.months', { n: m.age_months });
}

function KpiCard({ k }: { k: Kpi }) {
  return (
    <li className="card stack stack--tight district-kpi" data-kpi={k.code} data-state={k.state}>
      <span className="strong">{loc(k.title)}</span>
      <span className="district-kpi__value">{k.pct === null ? '—' : `${k.pct} %`}</span>
      <span className="small muted">{k.state === 'no_calendar' ? t('district.kpi.noCalendarText') : k.state === 'draft' ? t('district.kpi.draftText') : t('district.kpi.of', { done: k.done, of: k.of })}</span>
      <span className="row"><Status kind={KPI_KIND[k.state]}>{t(stateKey(k))}</Status>
        <span className="small muted">{t('district.kpi.target', { n: k.target })}{k.penalty !== null ? ` · ${t(k.low === 'zero' ? 'district.kpi.zero' : 'district.kpi.penalty', { n: k.penalty })}` : ''}</span></span>
      <span className="small muted">{k.ref}</span>
    </li>
  );
}

function SegButton({ s, on, pick, total }: { s: Segment; on: boolean; pick: (id: string) => void; total?: number }) {
  return (
    <button type="button" className="district-seg" data-seg={s.id} data-tone={s.tone || 'plain'} data-empty={s.count === 0 ? 'true' : 'false'} aria-pressed={on} onClick={() => pick(s.id)}>
      <span className="district-seg__count">{s.count}</span>
      <span className="district-seg__title">{loc(s.title)}{total ? <span className="muted small"> · {Math.round((s.count * 100) / total)} %</span> : null}</span>
      {total ? <meter className="district-meter" min={0} max={total} value={s.count} aria-hidden="true" /> : null}
    </button>
  );
}

function Members({ s, close }: { s: Segment; close: () => void }) {
  const navigate = useNavigate();
  return (
    <section className="card stack stack--tight" id="district-members" data-members={s.id} aria-label={loc(s.title)}>
      <div className="row row--between"><h3>{loc(s.title)} · {s.count}</h3><Btn level="text" onClick={close}>{t('district.close')}</Btn></div>
      {s.members.length === 0 ? <p className="muted small">{t('district.nobody')}</p> : (
        <ul className="plain-list card--list">
          {s.members.map(m => (
            <li key={m.id} className="list-row" data-member={m.id}>
              <span className="grow stack stack--tight">
                <span className="strong">{m.full_name} · {ageText(m)}</span>
                <span className="small muted">{m.why ? `${m.why} · ` : ''}{t('district.last', { d: m.last ? fmtDate(m.last) : '—' })}</span>
              </span>
              <Btn level="secondary" icon="right" onClick={() => navigate(`/s/care_patient?p=${m.id}`)}>{t('district.card')}</Btn>
            </li>))}
        </ul>)}
    </section>
  );
}

export function District({ wp }: { wp: Workplace }) {
  const who = wp.role === 'role.patronage_nurse' ? 'nurse' : 'doctor';
  const data = useQuery({ queryKey: ['care', 'district', who], queryFn: () => get<Board>(`/api/care/district?who=${who}`) });
  const [sel, setSel] = useState<string | null>(null);
  if (data.isPending) return <><h1>{t('screen.district')}</h1><Skeleton rows={6} /></>;
  if (data.isError) return <><h1>{t('screen.district')}</h1><ErrorNote error={data.error} retry={() => void data.refetch()} /></>;
  const b = data.data;
  if (!b.total) return <><h1>{t('screen.district')}</h1><Empty icon="users" title={t('district.empty.title')} text={t('district.empty.text')} /></>;
  const by = (sec: Sec) => b.segments.filter(s => s.section === sec);
  const seg = b.segments.find(s => s.id === sel);
  const pick = (id: string) => setSel(sel === id ? null : id);
  const adults = b.segments.find(s => s.id === 'adults')?.count ?? 0;
  const risk = by('risk');
  const peak = Math.max(1, ...b.weeks.map(w => w.patronage + w.dispensary + w.vaccination));
  const members = (sec: Sec) => seg && seg.section === sec ? <Members s={seg} close={() => setSel(null)} /> : null;
  return (
    <>
      <h1>{t('screen.district')}</h1>
      <p className="muted" id="district-lead">{t(who === 'nurse' ? 'district.lead.nurse' : 'district.lead.doctor', { n: b.total, d: fmtDate(b.date) })}</p>

      <section className="stack stack--tight" aria-label={t('district.kpis')}>
        <h2>{t('district.kpis')}</h2>
        <ul className="plain-list district-kpis" id="district-kpis">{b.kpis.map(k => <KpiCard key={k.code} k={k} />)}</ul>
      </section>

      <section className="stack stack--tight" aria-label={t(SECTION.base)}>
        <h2>{t(SECTION.base)}</h2>
        <div className="district-segs" id="district-base">{by('base').map(s => <SegButton key={s.id} s={s} on={sel === s.id} pick={pick} total={s.id === 'all' ? undefined : b.total} />)}</div>
        {members('base')}
      </section>

      <section className="stack stack--tight" aria-label={t(SECTION.risk)}>
        <h2>{t(SECTION.risk)}</h2>
        <p className="small muted">{t('district.riskLead', { n: adults })}</p>
        <div className="district-segs" id="district-risk">{risk.map(s => <SegButton key={s.id} s={s} on={sel === s.id} pick={pick} total={adults} />)}</div>
        {members('risk')}
      </section>

      <section className="stack stack--tight" aria-label={t('district.weeks')}>
        <h2>{t('district.weeks')}</h2>
        <table className="table district-weeks" id="district-weeks">
          <thead><tr><th scope="col">{t('district.week')}</th>{KINDS.map(k => <th key={k} scope="col">{t(KIND_K[k])}</th>)}<th scope="col">{t('district.load')}</th></tr></thead>
          <tbody>{b.weeks.map(w => {
            const sum = w.patronage + w.dispensary + w.vaccination;
            return (
              <tr key={w.week} data-week={w.week}>
                <th scope="row">{t('district.weekN', { n: w.week })}</th>
                {KINDS.map(k => <td key={k}>{w[k]}</td>)}
                <td><span className="row"><meter className="district-meter" min={0} max={peak} value={sum} aria-hidden="true" /><span>{sum}</span></span></td>
              </tr>);
          })}</tbody>
        </table>
      </section>

      {ORDER[who].map(sec => (
        <section key={sec} className="stack stack--tight" aria-label={t(SECTION[sec])} data-section={sec}>
          <h2>{t(SECTION[sec])}</h2>
          <div className="district-segs">{by(sec).map(s => <SegButton key={s.id} s={s} on={sel === s.id} pick={pick} />)}</div>
          {members(sec)}
        </section>))}
    </>
  );
}
