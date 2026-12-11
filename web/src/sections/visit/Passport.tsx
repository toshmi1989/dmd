import { loc, locAny, t, type Key } from '../../i18n';
import { fmtDate } from '../../lib/format';
import type { Text } from '../../lib/forms';
import type { Passport as P } from '../../lib/visits';
import { Icon } from '../../ui/Icon';
import { Status, Tag } from '../../ui/kit';

const OVERDUE: Record<P['overdue'][number]['kind'], Key> = { dispensary: 'passport.over.dispensary', screening: 'passport.over.screening', vaccine: 'passport.over.vaccine' };
const name = (title: Text | null | string | undefined, code: string) => (typeof title === 'string' ? title : title ? locAny(title) : '') || code;

/** Oʻzgarish yoʻnalishi: oxirgi qiymat oldingisidan katta / kichik / teng (birinchi raqam boʻyicha — bosimda sistolik). */
function trend(a?: number, b?: number): string {
  if (a == null || b == null || a === b) return '';
  return a > b ? '↑' : '↓';
}

/**
 * Bemor pasporti — tashrif ustida bitta ixcham blok: shifokor eski kartalarni varaqlamasdan koʻradigan narsa.
 * Shapkani (allergiya, xavf guruhi) va koʻrilmagan natijalarni takrorlamaydi. Hech narsa hal qilmaydi — faqat jamlaydi.
 */
export function PassportBox({ p }: { p: P }) {
  const row = (label: Key, body: React.ReactNode, attr: string) => (
    <div className="list-row passport__row" data-passport-row={attr}><span className="small muted passport__label">{t(label)}</span><span className="grow stack stack--tight">{body}</span></div>
  );
  return (
    <details className="card card--list passport" open data-passport>
      <summary className="row row--between list-row">
        <h3 className="row"><Icon name="doc" sm />{t('passport.title')}</h3>
        <span className="row small muted">
          {p.pregnant && <Tag kind="accent">{t('passport.pregnant')}</Tag>}
          {p.overdue.length > 0 && <Status kind="danger">{t('passport.overdueN', { n: p.overdue.length })}</Status>}
          {p.last_visit ? t('passport.visits', { n: p.visits_year, date: fmtDate(p.last_visit) }) : t('passport.firstVisit')}
        </span>
      </summary>
      {p.dispensary.length > 0 && row('passport.dispensary', p.dispensary.map(d => (
        <span key={d.id} data-passport-disp={d.icd}>
          <b>{d.icd}</b> {name(d.title, d.nosology)} <span className="small muted">· {t('passport.since', { date: fmtDate(d.since) })}{d.last ? ` · ${t('passport.lastExam', { date: fmtDate(d.last) })}` : ''}{d.next ? ` · ${t('passport.nextExam', { date: fmtDate(d.next) })}` : ''}</span>
          {d.overdue > 0 && <> <Status kind="danger">{t('passport.examOverdue', { date: fmtDate(d.overdue_since) })}</Status></>}
        </span>
      )), 'dispensary')}
      {p.chronic.length > 0 && row('passport.chronic', p.chronic.map(c => <span key={c.code}><b>{c.code}</b> {name(c.title, '')}</span>), 'chronic')}
      {p.recent.length > 0 && row('passport.recent', p.recent.map(c => (
        <span key={c.code}><b>{c.code}</b> {name(c.title, '')} <span className="small muted">· {fmtDate(c.last)}{c.n > 1 ? ` · ${t('passport.times', { n: c.n })}` : ''}</span></span>
      )), 'recent')}
      {p.therapy.length > 0 && row('passport.therapy', p.therapy.map(d => (
        <span key={d.code} data-passport-drug={d.code}>{d.latin || name(d.title, d.code)} {d.dose}{d.freq ? ` × ${d.freq}` : ''} <span className="small muted">· {t('passport.prescribed', { date: fmtDate(d.since) })}</span></span>
      )), 'therapy')}
      {p.measures.length > 0 && row('passport.measures', p.measures.map(m => {
        const [cur, prev] = m.series;
        if (!cur) return null;
        return (
          <span key={m.key} data-passport-measure={m.key}>
            {loc(m.title)}: <b>{cur.values.join('/')}</b> {trend(cur.values[0], prev?.values[0])}
            {m.series.slice(1).map((s, i) => <span key={i} className="muted" title={fmtDate(s.date)}> ← {s.values.join('/')}</span>)}
            <span className="small muted"> {m.unit} · {fmtDate(cur.date)}</span>
          </span>
        );
      }), 'measures')}
      {p.labs.length > 0 && row('passport.labs', p.labs.map(l => {
        const [cur, prev] = l.values;
        if (!cur) return null;
        const off = cur.flag && cur.flag !== 'N';
        return (
          <span key={l.key} data-passport-lab={l.key}>
            {loc(l.title)}: {off ? <Status kind="warn">{cur.value}</Status> : <b>{cur.value}</b>} {trend(cur.value, prev?.value)}
            {l.values.slice(1).map((s, i) => <span key={i} className="muted" title={fmtDate(s.date)}> ← {s.value}</span>)}
            <span className="small muted"> {l.unit} · {fmtDate(cur.date)}</span>
          </span>
        );
      }), 'labs')}
      {p.overdue.length > 0 && row('passport.overdue', p.overdue.map(o => (
        <span key={`${o.kind}.${o.code}`} data-passport-over={o.kind}>
          <Status kind={o.kind === 'screening' ? 'warn' : 'danger'}>{t(OVERDUE[o.kind])}</Status> {name(o.title, o.code)}{o.label ? ` — ${o.label}` : ''}
          {o.program ? <span className="small muted"> · {loc(o.program)}</span> : null}
          {o.date ? <span className="small muted"> · {fmtDate(o.date)}{o.n && o.n > 1 ? ` · ${t('passport.times', { n: o.n })}` : ''}</span> : null}
        </span>
      )), 'overdue')}
    </details>
  );
}
