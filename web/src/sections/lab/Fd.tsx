import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { loc, locAny, t, type Key, type Title } from '../../i18n';
import type { Values } from '../../lib/conditions';
import { errorText, get, post, put } from '../../lib/api';
import { run as runForm } from '../../lib/forms';
import { ORDER_POLL_SECONDS, type OrderBrief, type OrderDetail } from '../../lib/orders';
import type { Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Note, Select, Skeleton, Status, Tag } from '../../ui/kit';
import { FormView } from '../visit/FormView';
import { RefContextCard } from './Lab';
import { FdTool } from './FdTool';
import { useAuth } from '../../auth/AuthContext';

/* Funksional diagnostika stoli: navbat → bayonnoma (shakl tavsifdan) → imzo. «Bajarilgan» — faqat bayonnoma imzolangandan keyin. */

const STATE: Record<string, Key> = { ordered: 'fd.state.ordered', draft: 'fd.state.draft' };

function Detail({ id, base, back }: { id: string; base: string; back: () => void }) {
  const auth = useAuth();
  const doctor = auth.state.phase === 'ready' ? auth.state.me.account.display_name : '';
  const qc = useQueryClient();
  const q = useQuery({ queryKey: [base, 'order', id], queryFn: () => get<OrderDetail>(`${base}/orders/${id}`) });
  const [answers, setAnswers] = useState<Values | null>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const save = useMutation({ mutationFn: (a: Values) => put<OrderDetail>(`${base}/orders/${id}/protocol`, { answers: a }) });
  const sign = useMutation({ mutationFn: () => post<OrderDetail>(`${base}/orders/${id}/sign`), onSuccess: d => { qc.setQueryData([base, 'order', id], d); void qc.invalidateQueries({ queryKey: [base, 'worklist'] }); } });
  const o = q.data;
  const cur = answers ?? (o?.protocol?.answers as Values | undefined) ?? {};
  const run = useMemo(() => (o?.protocol ? runForm(o.protocol.form, cur, o.patient as unknown as Values, null) : null), [o, cur]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (q.isPending) return <Skeleton rows={4} />;
  if (q.isError || !o?.protocol || !run) return <ErrorNote error={q.error ?? new Error('no protocol')} retry={() => void q.refetch()} />;
  const p = o.protocol, signed = o.confirmed;
  const set = (_f: string, field: string, value: unknown) => {
    const next = Object.fromEntries(Object.entries({ ...cur, [field]: value }).filter(([, v]) => v !== undefined)) as Values;
    setAnswers(next);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => save.mutate(next), 700);
  };
  const why = run.missing.map(c => loc(p.form.fields.find(f => f.code === c)?.label));
  return (
    <div className="stack" data-fd-order={o.id}>
      <div className="row"><Btn level="text" icon="list" id="fd-back" onClick={back}>{t('fd.back')}</Btn></div>
      <div className="row row--between"><h2>{o.patient.full_name}</h2><Tag kind="info">{p.code}</Tag></div>
      <p className="muted">{locAny(p.title)} · {t('fd.done')}</p>
      <RefContextCard o={o} />
      {o.prior && o.prior.length > 0 && (
        <section className="card stack stack--tight" aria-label={t('fd.prior')}><p className="label-caps">{t('fd.prior')}</p>
          {o.prior.map(x => <p key={x.id} className="small" data-prior>{x.date}: {x.conclusion}</p>)}</section>
      )}
      {p.tool
        ? <FdTool order={o} base={base} doctor={doctor} />
        : signed
        ? <>
            <Note kind="ok" title={t('fd.signed')} text={t('fd.trial')} />
            <dl className="kv"><div className="kv__pair"><dt>{t('res.protocol')}</dt><dd>{p.conclusion}</dd></div>{p.rec && <div className="kv__pair"><dt>{t('res.rec')}</dt><dd>{p.rec}</dd></div>}</dl>
          </>
        : <>
            <FormView item={{ code: p.form.code, form: p.form }} answers={cur} run={run} set={set} />
            {(save.isError || sign.isError) && <Note kind="danger" title={errorText(save.error ?? sign.error)} />}
            <div className="row row--top"><Btn level="primary" id="primary" icon="check" busy={sign.isPending} why={why} whyLead={t('common.because')}
              onClick={() => { window.clearTimeout(timer.current); save.mutateAsync(cur).then(() => sign.mutate()).catch(() => undefined); }}>{t('fd.sign')}</Btn></div>
          </>}
    </div>
  );
}

type DemoOpts = { enabled: boolean; items: { code: string; title: Title; cabinet: string }[] };

/* Namuna tekshiruv: faqat sinov rejimida (rol tanlab kirish yoqilgan) — diagnost oʻz kabinetini toʻqima bemorda sinab koʻradi. */
function Demo({ nodeId, open }: { nodeId: string; open: (id: string) => void }) {
  const qc = useQueryClient();
  const opts = useQuery({ queryKey: ['/api/fd', 'demo'], queryFn: () => get<DemoOpts>('/api/fd/demo') });
  const [code, setCode] = useState('');
  const make = useMutation({ mutationFn: (c: string) => post<OrderDetail>('/api/fd/demo', { code: c, node_id: nodeId }),
    onSuccess: d => { qc.setQueryData(['/api/fd', 'order', d.id], d); void qc.invalidateQueries({ queryKey: ['/api/fd', 'worklist'] }); open(d.id); } });
  if (!opts.data?.enabled || !opts.data.items.length) return null;
  const pick = code || (opts.data.items[0]?.code ?? '');
  return (
    <section className="card stack" id="fd-demo" aria-label={t('fd.demo.title')}>
      <h2>{t('fd.demo.title')}</h2>
      <p className="small muted">{t('fd.demo.text')}</p>
      <div className="row">
        <Select id="fd-demo-code" label={t('fd.demo.study')} value={pick} onChange={setCode} options={opts.data.items.map(i => ({ v: i.code, l: loc(i.title) || i.code }))} />
        <Btn icon="plus" busy={make.isPending} onClick={() => make.mutate(pick)}>{t('fd.demo.create')}</Btn>
      </div>
      {make.isError && <ErrorNote error={make.error} />}
    </section>
  );
}

function Desk({ base, title, nodeId }: { base: string; title: string; nodeId?: string }) {
  const [sel, setSel] = useState<string | null>(null);
  const list = useQuery({ queryKey: [base, 'worklist'], queryFn: () => get<OrderBrief[]>(`${base}/worklist`), refetchInterval: ORDER_POLL_SECONDS * 1000 });
  return (
    <>
      <h1>{title}</h1>
      {sel ? <section className="stack" aria-live="polite"><Detail key={sel} id={sel} base={base} back={() => setSel(null)} /></section> : <div className="stack">
        <section className="stack" aria-label={t('fd.queue')}>
          <h2>{t('fd.queue')}</h2>
          {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
            : !list.data.length ? <Empty icon="heart" title={t('fd.empty.title')} text={t('fd.empty.text')} />
            : <ul className="plain-list card card--list" id="fd-worklist">
                {list.data.map(o => (
                  <li key={o.id} className="list-row" data-order={o.code} data-patient={o.patient.full_name} data-state={o.state}>
                    <span className="grow stack stack--tight">
                      <span className="strong">{o.patient.full_name}</span>
                      <span className="small muted">{o.titles.map(x => loc(x)).join(', ') || o.code}</span>
                      <span className="row"><Status kind={o.state === 'draft' ? 'warn' : 'info'}>{t(STATE[o.state] ?? 'fd.state.ordered')}</Status>
                        <Btn level="secondary" icon="right" onClick={() => setSel(o.id)}>{t('queue.openVisit')}</Btn></span>
                    </span>
                  </li>
                ))}
              </ul>}
        </section>
        {nodeId && <Demo nodeId={nodeId} open={setSel} />}
      </div>}
    </>
  );
}

// Kabinet nomi ish joyidan (EKG va ExoKG / UTT / rentgen): uchala kabinet bitta ekranda, navbat — kabinet boʻyicha.
export const Fd = ({ wp }: { wp: Workplace }) => <Desk base="/api/fd" title={loc(wp.workplace?.sections.find(s => s.code === 'fd')?.title) || t('screen.fd')} nodeId={wp.node?.id} />;
export const Specialist = ({ wp }: { wp: Workplace }) => { void wp; return <Desk base="/api/specialist" title={t('screen.specialist')} />; };
