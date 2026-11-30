import { useMutation } from '@tanstack/react-query';
import { t } from '../../i18n';
import { errorText, post } from '../../lib/api';
import { Btn, Note, Select } from '../../ui/kit';
import { ReportTable, type RepResult } from '../reports/Table';
import { ConditionNode } from './RuleEditor';

/* Koʻrsatkich muharriri (ТЗ 6.2.8): nimani sanaymiz (manba), qaysi yozuvlar (filtr), qanday kesamiz, nima bilan oʻlchaymiz (son yoki ulush). Natija shu zahoti hisoblanadi. */

type Json = Record<string, unknown>;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const DIMS = ['', 'day', 'month', 'node_id', 'stage', 'urgent', 'kind', 'signed', 'risk_group', 'sex', 'age_group', 'dx', 'dx_group'];
const ROW_FIELDS = ['day', 'month', 'node_id', 'stage', 'urgent', 'kind', 'signed', 'risk_group', 'sex', 'age', 'age_group', 'dx', 'dx_group', 'purpose'];

export function ReportEditor({ content, onChange }: { content: Json; onChange: (c: Json) => void }) {
  const group = (content['group_by'] as string[] | undefined) ?? [];
  const measure = content['measure'] as Json;
  const filter = content['filter'] as Json | undefined;
  const apply = (fn: (c: Json) => void) => { const c = clone(content); fn(c); onChange(c); };
  const run = useMutation({ mutationFn: () => post<RepResult>('/api/reports/run', { definition: content }) });
  const wrap = (n: Json): Json => (('all' in n || 'any' in n) ? n : { all: [n] });
  return (
    <div className="stack" data-report-editor>
      <p className="small muted">{t('cn.rep.fields')}: <code className="mono">{ROW_FIELDS.join(' ')}</code></p>
      <div className="row">{[0, 1].map(i => <Select key={i} id={`re-g${i}`} label={t('cn.rep.group', { n: i + 1 })} value={group[i] ?? ''} onChange={v => apply(c => { const g = [...group]; if (v) g[i] = v; else g.splice(i, 1); c['group_by'] = g.filter(Boolean); })} options={DIMS.map(d => ({ v: d, l: d || '—' }))} />)}</div>
      <Select id="re-measure" label={t('cn.rep.measure')} value={String(measure['type'])} onChange={v => apply(c => { c['measure'] = v === 'count' ? { type: 'count' } : { type: 'share', where: { field: 'signed', eq: true } }; })} options={[{ v: 'count', l: t('cn.rep.count') }, { v: 'share', l: t('cn.rep.share') }]} />
      {measure['type'] === 'share' && <section className="stack stack--tight"><h4>{t('cn.rep.where')}</h4><ConditionNode c={wrap(measure['where'] as Json)} depth={0} onChange={n => apply(c => { (c['measure'] as Json)['where'] = n; })} /></section>}
      <section className="stack stack--tight"><div className="row row--between"><h4>{t('cn.rep.filter')}</h4>
        {filter ? <Btn level="text" onClick={() => apply(c => { delete c['filter']; })}>{t('cn.remove')}</Btn> : <Btn level="secondary" icon="plus" onClick={() => apply(c => { c['filter'] = { all: [{ field: 'urgent', eq: true }] }; })}>{t('cn.ntf.addWhen')}</Btn>}</div>
        {filter && <ConditionNode c={wrap(filter)} depth={0} onChange={n => apply(c => { c['filter'] = n; })} />}</section>
      <section className="card stack stack--tight" id="report-live" aria-label={t('cn.rep.live')}><h4>{t('cn.rep.live')}</h4>
        {run.isError && <Note kind="danger" title={errorText(run.error)} />}
        <div className="row"><Btn level="secondary" id="re-run" icon="right" busy={run.isPending} onClick={() => run.mutate()}>{t('cn.rep.run')}</Btn></div>
        {run.data && <ReportTable result={run.data} request={{ definition: content }} />}</section>
    </div>
  );
}
