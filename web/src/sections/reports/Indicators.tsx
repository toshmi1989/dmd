import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import type { Workplace } from '../../lib/types';
import { Btn, ErrorNote, Field, Note, Select, Skeleton } from '../../ui/kit';
import { ReportTable, type RepRequest, type RepResult } from './Table';

/* Hisobotlar va koʻrsatkichlar: tayyor hisobotlar, davr, katakni yozuvlargacha ochish, CSV. */
export function Indicators({ wp }: { wp: Workplace }) {
  void wp;
  const list = useQuery({ queryKey: ['reports', 'list'], queryFn: () => get<{ code: string; title: { ru?: string; uz?: string } }[]>('/api/reports') });
  const [code, setCode] = useState('');
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const [req, setReq] = useState<RepRequest | null>(null);
  const run = useMutation({ mutationFn: (r: RepRequest) => post<RepResult>('/api/reports/run', r) });
  if (list.isPending) return <><h1>{t('screen.indicators')}</h1><Skeleton rows={4} /></>;
  if (list.isError) return <><h1>{t('screen.indicators')}</h1><ErrorNote error={list.error} retry={() => void list.refetch()} /></>;
  const go = () => { const r: RepRequest = { code, ...(since ? { since } : {}), ...(until ? { until } : {}) }; setReq(r); run.mutate(r); };
  return (
    <>
      <h1>{t('screen.indicators')}</h1>
      <p className="muted">{t('rep.lead')}</p>
      <div className="row">
        <Select id="rep-code" label={t('rep.pick')} value={code} onChange={setCode} options={[{ v: '', l: '—' }, ...list.data.map(r => ({ v: r.code, l: loc(r.title) }))]} />
        <Field id="rep-since" type="date" label={t('rep.since')} value={since} onChange={setSince} /><Field id="rep-until" type="date" label={t('rep.until')} value={until} onChange={setUntil} />
      </div>
      <div className="row"><Btn level="primary" id="rep-run" icon="right" busy={run.isPending} why={code ? [] : [t('rep.pick')]} whyLead={t('common.because')} onClick={go}>{t('rep.run')}</Btn></div>
      {run.isError && <Note kind="danger" title={errorText(run.error)} />}
      {run.data && req && <ReportTable result={run.data} request={req} />}
    </>
  );
}
