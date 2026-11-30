import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t, type Key } from '../../i18n';
import { del, errorText, get, post, put } from '../../lib/api';
import type { CnDraft, CnPackage, CnPackageFull, CnReport } from '../../lib/constructor';
import { fmtDateTime } from '../../lib/format';
import type { DescriptionRow, Workplace } from '../../lib/types';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Select, Skeleton, Status, Tag } from '../../ui/kit';
import { ReportEditor } from './ReportEditor';
import { DocEditor } from './DocEditor';
import { NoticeEditor } from './NoticeEditor';
import { RuleEditor } from './RuleEditor';
import { RoleMap } from './RoleMap';
import { forget, recall, remember } from '../../lib/storage';
import { BasisEditor, DictEditor, FormEditor, JsonEditor, RouteEditor, TextsEditor, WorkplaceEditor } from './Editors';

/* Konstruktor: oʻzgarishlar paketi — qoralama → bogʻlanishlarni tekshirish → eʼlon (izoh majburiy) → bir tugma bilan qaytarish. Qoralama ish joylariga koʻrinmaydi. */

const STATE: Record<CnPackage['state'], Key> = { draft: 'cn.state.draft', published: 'cn.state.published', rolled_back: 'cn.state.rolled_back' };
type Json = Record<string, unknown>;

export function DraftCard({ pkgId, d, open }: { pkgId: string; d: CnDraft; open: boolean }) {
  const qc = useQueryClient();
  const [content, setContent] = useState<Json>(d.content);
  const [dirty, setDirty] = useState(false);
  const save = useMutation({ mutationFn: () => put(`/api/constructor/packages/${pkgId}/drafts/${encodeURIComponent(d.code)}`, { content }), onSuccess: () => { setDirty(false); void qc.invalidateQueries({ queryKey: ['cn'] }); } });
  const remove = useMutation({ mutationFn: () => del(`/api/constructor/packages/${pkgId}/drafts/${encodeURIComponent(d.code)}`), onSuccess: () => { void qc.invalidateQueries({ queryKey: ['cn'] }); } });
  const change = (c: Json) => { setContent(c); setDirty(true); };
  const [view, setView] = useState('edit');
  const roles = useQuery({ queryKey: ['cn', 'roles'], queryFn: () => get<DescriptionRow[]>('/api/descriptions?kind=role'), enabled: d.code.startsWith('route.'), staleTime: 600_000 });
  const basisKind = /^(form|scr|rule|dict|route|card|doc|ntf|rep)\./.test(d.code) && d.code !== 'dict.acts';
  const main = d.code.startsWith('form.') || d.code.startsWith('scr.') ? <FormEditor content={content} onChange={change} /> : d.code.startsWith('dict.') ? <DictEditor content={content} onChange={change} /> : d.code.startsWith('wp.') ? <WorkplaceEditor content={content} onChange={change} /> : d.code.startsWith('rep.') ? <ReportEditor content={content} onChange={change} /> : d.code.startsWith('doc.') ? <DocEditor content={content} onChange={change} pkgId={pkgId} /> : d.code.startsWith('ntf.') ? <NoticeEditor content={content} onChange={change} pkgId={pkgId} /> : d.code.startsWith('rule.') ? <RuleEditor content={content} onChange={change} pkgId={pkgId} /> : d.code.startsWith('route.') ? <RouteEditor content={content} onChange={change} roles={(roles.data ?? []).map(r => r.code)} /> : <JsonEditor content={content} onChange={change} />;
  const editor = (
    <div className="stack">
      <Seg name={`view-${d.code}`} label={t('cn.view')} value={view} onChange={setView} options={[{ v: 'edit', l: t('cn.view.edit') }, { v: 'texts', l: t('cn.view.texts') }, { v: 'json', l: t('cn.view.json') }]} />
      {view === 'texts' ? <TextsEditor key="tx" content={content} onChange={change} /> : view === 'json' ? <JsonEditor key={`js${dirty}`} content={content} onChange={change} /> : main}
      {basisKind && <BasisEditor content={content} onChange={change} />}
    </div>);
  return (
    <article className="card stack" data-draft={d.code}>
      <div className="row row--between"><h3><code className="mono">{d.code}</code></h3><Tag kind="info">{t('cn.version', { from: d.base_version ?? '—', to: d.version })}</Tag></div>
      {open ? editor : null}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {open && <div className="row"><Btn level="primary" icon="check" busy={save.isPending} why={dirty ? [] : [t('cn.saved')]} whyLead={t('common.because')} onClick={() => save.mutate()}>{t('cn.save')}</Btn>
        <Btn level="text" busy={remove.isPending} onClick={() => remove.mutate()}>{t('cn.remove')}</Btn></div>}
    </article>
  );
}

function Report({ r }: { r: CnReport }) {
  return (
    <section className="stack" aria-label={t('cn.check')} data-report={r.ok ? 'ok' : 'fail'}>
      <Note kind={r.empty ? 'info' : r.ok ? 'ok' : 'danger'} title={r.empty ? t('cn.check.empty') : r.ok ? t('cn.check.ok') : t('cn.check.fail')} />
      {r.items.map(i => (
        <article key={i.code} className="card stack stack--tight" data-report-item={i.code}>
          <p className="strong"><code className="mono">{i.code}</code></p>
          {i.errors.map((e, k) => <p key={k} className="small" data-error><Status kind="danger">{e}</Status></p>)}
          {i.affected.length > 0 && <p className="small muted" data-affected>{t('cn.affected', { n: new Set(i.affected.map(a => a.code)).size })}: {[...new Set(i.affected.map(a => a.code))].slice(0, 12).join(', ')}</p>}
        </article>
      ))}
      {r.scenarios_run ? <p className="small muted" data-scenarios-run>{t('cn.scenarios.run', { n: r.scenarios_run })}</p> : null}
      {(r.scenarios ?? []).filter(x => x.errors.length).map(x => <article key={x.code} className="card stack stack--tight" data-scenario={x.code}><p className="strong"><code className="mono">{x.code}</code> · {t('cn.scenario')}</p>{x.errors.map((e, k) => <p key={k} className="small" data-error><Status kind="danger">{e}</Status></p>)}</article>)}
      {r.broken_dependents.length > 0 && <Note kind="danger" title={t('cn.broken')}>{r.broken_dependents.map((b, k) => <p key={k} className="small"><code className="mono">{b.code}</code> → {b.target}</p>)}</Note>}
    </section>
  );
}

function PackageView({ id, back }: { id: string; back: () => void }) {
  const qc = useQueryClient();
  const pkg = useQuery({ queryKey: ['cn', 'pkg', id], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${id}`) });
  const list = useQuery({ queryKey: ['descriptions'], queryFn: () => get<DescriptionRow[]>('/api/descriptions') });
  const [pick, setPick] = useState('');
  const [report, setReport] = useState<CnReport | null>(null);
  const [comment, setComment] = useState('');
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['cn'] }); void qc.invalidateQueries({ queryKey: ['descriptions'] }); };
  const add = useMutation({ mutationFn: async () => { const cur = await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(pick)}`); return put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(pick)}`, { content: cur.content }); }, onSuccess: () => { setPick(''); setReport(null); refresh(); } });
  const check = useMutation({ mutationFn: () => post<CnReport>(`/api/constructor/packages/${id}/check`), onSuccess: setReport });
  const publish = useMutation({ mutationFn: () => post(`/api/constructor/packages/${id}/publish`, { comment }), onSuccess: () => { setComment(''); refresh(); } });
  const [at, setAt] = useState('');
  const [notice, setNotice] = useState('10');
  const schedule = useMutation({ mutationFn: () => post(`/api/constructor/packages/${id}/schedule`, { at: new Date(at).toISOString(), notice_minutes: Number(notice) || 0, comment }), onSuccess: () => { setComment(''); refresh(); } });
  const unschedule = useMutation({ mutationFn: () => del(`/api/constructor/packages/${id}/schedule`), onSuccess: refresh });
  const rollback = useMutation({ mutationFn: () => post(`/api/constructor/packages/${id}/rollback`, { comment }), onSuccess: () => { setComment(''); refresh(); } });
  if (pkg.isPending) return <Skeleton rows={4} />;
  if (pkg.isError) return <ErrorNote error={pkg.error} retry={() => void pkg.refetch()} />;
  const p = pkg.data, editable = p.state === 'draft';
  const failed = publish.error && (publish.error as { details?: { report?: CnReport } }).details?.report;
  return (
    <div className="stack" data-package={p.id} data-state={p.state}>
      <div className="row row--between"><h2>{p.title}</h2><Status kind={p.state === 'published' ? 'ok' : p.state === 'rolled_back' ? 'warn' : 'info'}>{t(STATE[p.state])}</Status></div>
      <Btn level="text" icon="list" onClick={back}>{t('cn.back')}</Btn>
      {p.result && <p className="small muted">{t('cn.result', { list: Object.entries(p.result).map(([c, [a, b]]) => `${c} ${a ?? '—'}→${b}`).join('; ') })}{p.comment ? ` · ${p.comment}` : ''}</p>}
      {editable && <section className="card stack" aria-label={t('cn.add')}>
        <Select id="cn-add" label={t('cn.add.pick')} value={pick} onChange={setPick} options={[{ v: '', l: '—' }, ...(list.data ?? []).filter(d => !p.drafts.some(x => x.code === d.code)).map(d => ({ v: d.code, l: d.code }))]} />
        <div className="row"><Btn level="secondary" id="cn-add-do" icon="plus" busy={add.isPending} why={pick ? [] : [t('cn.add.pick')]} whyLead={t('common.because')} onClick={() => add.mutate()}>{t('cn.add.do')}</Btn></div>
        {add.isError && <Note kind="danger" title={errorText(add.error)} />}
      </section>}
      <section className="stack" aria-labelledby="h-drafts"><h3 id="h-drafts">{t('cn.drafts')}</h3>
        {!p.drafts.length ? <Empty icon="doc" title={t('cn.check.empty')} text={t('cn.add')} /> : p.drafts.map(d => <DraftCard key={`${d.code}:${d.version}`} pkgId={id} d={d} open={editable} />)}</section>
      {editable && <section className="card stack" aria-label={t('cn.publish')}>
        <div className="row"><Btn level="secondary" id="cn-check" icon="check" busy={check.isPending} onClick={() => check.mutate()}>{t('cn.check')}</Btn></div>
        {check.isError && <Note kind="danger" title={errorText(check.error)} />}
        {(report ?? (failed as CnReport | undefined)) && <Report r={(report ?? failed) as CnReport} />}
        <Field id="cn-comment" label={t('cn.publish.comment')} value={comment} onChange={setComment} />
        {publish.isError && !failed && <Note kind="danger" title={errorText(publish.error)} />}
        {p.scheduled_at ? <div className="stack stack--tight" data-scheduled><Note kind="info" title={t('cn.scheduled', { at: fmtDateTime(p.scheduled_at), n: p.notice_minutes })} /><div className="row"><Btn level="secondary" id="cn-unschedule" icon="undo" busy={unschedule.isPending} onClick={() => unschedule.mutate()}>{t('cn.unschedule')}</Btn></div></div>
          : <div className="stack stack--tight" data-schedule><div className="row"><Field id="cn-at" type="datetime-local" label={t('cn.schedule.at')} value={at} onChange={setAt} /><Field id="cn-notice" label={t('cn.schedule.notice')} value={notice} onChange={setNotice} inputMode="numeric" pattern={/^\d{0,3}$/} /></div>
            {p.schedule_error && <Note kind="danger" title={t('cn.schedule.failed', { msg: p.schedule_error })} />}
            {schedule.isError && !schedule.error?.toString().includes('check_failed') && <Note kind="danger" title={errorText(schedule.error)} />}
            <div className="row"><Btn level="secondary" id="cn-schedule" icon="clock" busy={schedule.isPending} why={[!report?.ok && t('cn.publish.why'), !at && t('cn.schedule.at'), !comment.trim() && t('cn.publish.comment')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => schedule.mutate()}>{t('cn.schedule')}</Btn></div></div>}
        <div className="row"><Btn level="primary" id="cn-publish" icon="check" busy={publish.isPending} why={[!report?.ok && t('cn.publish.why'), !comment.trim() && t('cn.publish.comment')].filter((x): x is string => !!x)} whyLead={t('common.because')} onClick={() => publish.mutate()}>{t('cn.publish')}</Btn></div>
      </section>}
      {p.state === 'published' && <section className="card stack" aria-label={t('cn.rollback')}>
        <Field id="cn-rb-comment" label={t('cn.rollback.comment')} value={comment} onChange={setComment} />
        {rollback.isError && <Note kind="danger" title={errorText(rollback.error)} />}
        <div className="row"><Btn level="secondary" id="cn-rollback" icon="undo" busy={rollback.isPending} why={comment.trim() ? [] : [t('cn.rollback.comment')]} whyLead={t('common.because')} onClick={() => rollback.mutate()}>{t('cn.rollback')}</Btn></div>
      </section>}
    </div>
  );
}

function Packages({ open, setOpen }: { open: string | null; setOpen: (id: string | null) => void }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ['cn', 'list'], queryFn: () => get<CnPackage[]>('/api/constructor/packages') });
  const [title, setTitle] = useState('');
  const [fix, setFix] = useState(false);
  const create = useMutation({ mutationFn: () => post<CnPackage>('/api/constructor/packages', { title, fix }), onSuccess: p => { setTitle(''); void qc.invalidateQueries({ queryKey: ['cn'] }); setOpen(p.id); } });
  return (
    <>
      {open ? <PackageView id={open} back={() => setOpen(null)} /> : (
        <div className="cols">
          <section className="stack" aria-labelledby="h-pk"><h2 id="h-pk">{t('cn.packages')}</h2>
            {list.isPending ? <Skeleton rows={3} /> : list.isError ? <ErrorNote error={list.error} retry={() => void list.refetch()} />
              : !list.data.length ? <Empty icon="doc" title={t('cn.packages')} text={t('cn.new.title')} />
              : <ul className="plain-list card card--list" id="cn-packages">{list.data.map(p => (
                  <li key={p.id} className="list-row" data-package-row={p.id} data-state={p.state}><span className="grow stack stack--tight"><span className="strong">{p.title}</span><span className="small muted">{p.drafts.map(d => d.code).join(', ')}{p.published_at ? ` · ${fmtDateTime(p.published_at)}` : ''}</span></span>
                    <Status kind={p.state === 'published' ? 'ok' : p.state === 'rolled_back' ? 'warn' : 'info'}>{t(STATE[p.state])}</Status><Btn level="secondary" icon="right" onClick={() => setOpen(p.id)}>{t('cn.open')}</Btn></li>))}</ul>}
          </section>
          <section className="card stack" aria-label={t('cn.new')}>
            <h2>{t('cn.new')}</h2>
            <Field id="cn-title" label={t('cn.new.title')} value={title} onChange={setTitle} />
            <label className="row" htmlFor="cn-fix"><input type="checkbox" id="cn-fix" checked={fix} onChange={e => setFix(e.target.checked)} /><span>{t('cn.new.fix')}</span></label>
            {create.isError && <Note kind="danger" title={errorText(create.error)} />}
            <div className="row"><Btn level="primary" id="cn-create" icon="plus" busy={create.isPending} why={title.trim() ? [] : [t('cn.new.title')]} whyLead={t('common.because')} onClick={() => create.mutate()}>{t('cn.create')}</Btn></div>
          </section>
        </div>
      )}
    </>
  );
}


const same = (a: Json, b: Json) => { const x = clone(a), y = clone(b); delete x['version']; delete y['version']; return JSON.stringify(x) === JSON.stringify(y); };
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

export function Constructor({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const [tab, setTab] = useState('map');
  const [open, setOpen] = useState<string | null>(null);
  const [working, setWorkingRaw] = useState<string | null>(() => recall('cn.working'));
  const [focus, setFocus] = useState<string | null>(null);
  const setWorking = (id: string | null) => { setWorkingRaw(id); if (id) remember('cn.working', id); else forget('cn.working'); };
  /* Ishchi paket: birinchi oʻzgarishda oʻzi ochiladi, keyingilari shu paketga tushadi; eʼlon qilingan boʻlsa yangisi ochiladi. */
  const ensure = async (): Promise<string> => {
    if (working) { try { const p = await get<CnPackageFull>(`/api/constructor/packages/${working}`); if (p.state === 'draft' && !p.scheduled_at) return working; } catch { /* paket yoʻq */ } }
    const p = await post<CnPackage>('/api/constructor/packages', { title: t('map.autoTitle', { date: fmtDateTime(new Date().toISOString()) }) });
    setWorking(p.id);
    void qc.invalidateQueries({ queryKey: ['cn'] });
    return p.id;
  };
  const openEditor = async (code: string) => {
    const id = await ensure();
    const pk = await get<CnPackageFull>(`/api/constructor/packages/${id}`);
    if (!pk.drafts.some(d => d.code === code)) await put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(code)}`, { content: (await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(code)}`)).content });
    await qc.invalidateQueries({ queryKey: ['cn'] });
    setFocus(code);
    setTab('map');
  };
  const pkg = useQuery({ queryKey: ['cn', 'pkg', working], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
  const draft = focus ? pkg.data?.drafts.find(d => d.code === focus) : undefined;
  /* Yopishda oʻzgarmagan qoralama oʻchiriladi: aks holda paket keraksiz versiyalar bilan toʻlib ketadi. */
  const closeEditor = async () => {
    if (focus && working && draft) {
      const cur = (await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(focus)}`)).content;
      if (same(cur, draft.content)) await del(`/api/constructor/packages/${working}/drafts/${encodeURIComponent(focus)}`);
      await qc.invalidateQueries({ queryKey: ['cn'] });
    }
    setFocus(null);
  };
  return (
    <>
      <h1>{t('screen.constructor')}</h1>
      <Seg name="cn-tab" label={t('screen.constructor')} value={tab} onChange={setTab} options={[{ v: 'map', l: t('map.tab.map') }, { v: 'packages', l: t('map.tab.packages') }]} />
      {tab === 'map' ? <>
        {focus && draft && working && (
          <section className="card stack" id="map-editor" aria-label={focus} data-editing={focus}>
            <div className="row row--between"><h2><code className="mono">{focus}</code></h2><Btn level="secondary" id="map-editor-close" icon="check" onClick={() => void closeEditor()}>{t('map.closeEditor')}</Btn></div>
            <DraftCard key={`${focus}:${draft.version}`} pkgId={working} d={draft} open />
          </section>)}
        <RoleMap working={working} ensure={ensure} openEditor={c => void openEditor(c)} openPackage={() => { setOpen(working); setTab('packages'); }} />
      </> : <Packages open={open} setOpen={setOpen} />}
    </>
  );
}
