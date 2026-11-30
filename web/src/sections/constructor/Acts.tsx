import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { get } from '../../lib/api';
import type { Coverage } from '../../lib/constructor';
import type { Workplace } from '../../lib/types';
import { Sheet, type Rendered } from '../print/Sheet';
import { Btn, ErrorNote, Seg, Skeleton, Status } from '../../ui/kit';

/* Hujjatlar reyestri va qamrov (ТЗ 6.4б): talab → uni bajaradigan elementlar; bajarilmagan talablar va asossiz elementlar — «aktga yetkazish» roʻyxati. */
export function ActsScreen({ wp }: { wp: Workplace }) {
  void wp;
  const cov = useQuery({ queryKey: ['cn', 'coverage'], queryFn: () => get<Coverage>('/api/constructor/coverage') });
  const [show, setShow] = useState('uncovered');
  const [sheet, setSheet] = useState<Rendered | null>(null);
  if (cov.isPending) return <><h1>{t('screen.acts')}</h1><Skeleton rows={6} /></>;
  if (cov.isError) return <><h1>{t('screen.acts')}</h1><ErrorNote error={cov.error} retry={() => void cov.refetch()} /></>;
  const c = cov.data;
  const sheetOf = (): Rendered => ({ code: 'acts.basis', title: t('acts.print.title'), blocks: [
    { type: 'text', text: `${t('acts.total')}: ${c.total} · ${t('acts.covered')}: ${c.total - c.uncovered} · ${t('acts.uncovered')}: ${c.uncovered}` },
    { type: 'section', title: t('acts.req'), lines: c.requirements.map(r => `${r.no ?? ''} ${loc(r.title)} — ${r.covered_by.length ? r.covered_by.join(', ') : t('acts.none')}`) },
    { type: 'section', title: t('acts.elements'), lines: c.elements.map(e => `${e.code} — ${e.state}${e.note ? `: ${e.note}` : ''}`) }] });
  const reqs = c.requirements.filter(r => show === 'all' || (show === 'covered') === r.covered);
  return (
    <>
      <h1>{t('screen.acts')}</h1>
      <p className="muted">{t('acts.lead')}</p>
      <div className="row" id="acts-summary"><Status kind="ok">{t('acts.covered')}: {c.total - c.uncovered}</Status><Status kind="warn">{t('acts.uncovered')}: {c.uncovered}</Status><Status kind="info">{t('acts.total')}: {c.total}</Status></div>
      <div className="row no-print"><Btn level="secondary" icon="print" id="acts-print" onClick={() => setSheet(sheetOf())}>{t('acts.print')}</Btn></div>
      {sheet && <Sheet doc={sheet} onClose={() => setSheet(null)} />}
      <Seg name="acts-show" label={t('links.filter')} value={show} onChange={setShow} options={[{ v: 'uncovered', l: t('acts.uncovered') }, { v: 'covered', l: t('acts.covered') }, { v: 'all', l: t('links.all') }]} />
      <div className="scroll-x"><table className="table" id="acts-table"><thead><tr><th>№</th><th>{t('acts.req')}</th><th>{t('acts.basis')}</th><th>{t('acts.by')}</th></tr></thead>
        <tbody>{reqs.map(r => (
          <tr key={r.code} data-req={r.code} data-covered={r.covered ? 'true' : 'false'}>
            <td className="n">{r.no}</td><td>{loc(r.title)}</td><td className="small muted">{loc(r.basis)}</td>
            <td className="small">{r.covered_by.length ? r.covered_by.map(x => <code key={x} className="mono">{x} </code>) : <Status kind="warn">{t('acts.none')}</Status>}{r.missing.length > 0 && <Status kind="danger">{t('acts.gone')}: {r.missing.join(', ')}</Status>}</td></tr>))}</tbody></table></div>
      <section className="stack" aria-labelledby="h-el"><h2 id="h-el">{t('acts.elements')}</h2>
        <p className="small muted">{Object.entries(c.by_state).map(([k, v]) => `${k}: ${v}`).join(' · ')}</p>
        <ul className="plain-list card card--list" id="acts-elements">{c.elements.slice(0, 120).map(e => <li key={e.code} className="list-row" data-element={e.code}><span className="grow"><code className="mono">{e.code}</code> <span className="small muted">{loc(e.title)}</span></span><Status kind={e.state === 'none' ? 'danger' : 'warn'}>{e.state}</Status></li>)}</ul></section>
    </>
  );
}
