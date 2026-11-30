import { useMutation } from '@tanstack/react-query';
import { t } from '../../i18n';
import { errorText, post } from '../../lib/api';
import { Btn, Note } from '../../ui/kit';

export type RepResult = { code: string; columns: string[]; measure: 'count' | 'share'; rows: { key: (string | number | boolean)[]; n: number; value: number | null; hit?: number }[]; total: number; overall: number | null };
export type RepRequest = { code?: string; definition?: unknown; since?: string; until?: string };
type Rec = { id: string; patient_id: string; day: string; stage: string; kind: string | null; signed: boolean; dx: string | null; sex: string | null; age: number | null };

const fmt = (r: RepResult, v: number | null) => (v === null ? '—' : r.measure === 'share' ? `${Math.round(v * 1000) / 10}%` : String(v));

/* Hisobot jadvali: har katak yozuvlar roʻyxatigacha ochiladi (tekshiriluvchanlik), jadval CSV sifatida yuklanadi (ТЗ 6.2.8). */
export function ReportTable({ result, request }: { result: RepResult; request: RepRequest }) {
  const drill = useMutation({ mutationFn: (key: unknown[]) => post<Rec[]>('/api/reports/drill', { ...request, key }) });
  const download = () => {
    const lines = [[...result.columns, 'n', result.measure].join(','), ...result.rows.map(r => [...r.key, r.n, r.value ?? ''].join(','))];
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' }));
    const a = document.createElement('a'); a.href = url; a.download = `${result.code}.csv`; a.click(); URL.revokeObjectURL(url);
  };
  return (
    <div className="stack" data-report-table={result.code}>
      <p className="small muted">{t('rep.total', { n: result.total })}{result.measure === 'share' ? ` · ${t('rep.overall')}: ${fmt(result, result.overall)}` : ''}</p>
      <div className="scroll-x"><table className="table" id="rep-table"><thead><tr>{result.columns.map(c => <th key={c}>{c}</th>)}<th className="n">n</th><th className="n">{result.measure === 'share' ? '%' : '#'}</th></tr></thead>
        <tbody>{result.rows.map((r, i) => <tr key={i} data-row={r.key.join('|')}>{r.key.map((k, j) => <td key={j}>{String(k)}</td>)}<td className="n">{r.n}</td>
          <td className="n"><button type="button" className="q-text" data-drill onClick={() => drill.mutate(r.key)}>{fmt(result, r.value)}</button></td></tr>)}</tbody></table></div>
      <div className="row"><Btn level="secondary" icon="doc" id="rep-csv" onClick={download}>{t('rep.csv')}</Btn></div>
      {drill.isError && <Note kind="danger" title={errorText(drill.error)} />}
      {drill.data && <section className="card stack stack--tight" data-drill-list aria-label={t('rep.records')}><p className="strong">{t('rep.records')}: {drill.data.length}</p>
        <ul className="plain-list">{drill.data.slice(0, 50).map(x => <li key={x.id} className="small"><code className="mono">{x.id.slice(0, 8)}</code> · {x.day} · {x.stage}{x.dx ? ` · ${x.dx}` : ''}{x.age !== null ? ` · ${x.age}` : ''}</li>)}</ul></section>}
    </div>
  );
}
