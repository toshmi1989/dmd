import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { loc, t, tMaybe } from '../i18n';
import { errorText, get, patch, post, put } from '../lib/api';
import { fmtDate, fmtInt, fmtRate } from '../lib/format';
import type { Dependents, NodeType, NodeTypes, NodeWarning, OrgNode, Position, ProposalRow, Rule, StaffNode, Workplace } from '../lib/types';
import { Icon } from '../ui/Icon';
import { Btn, Confirm, Count, Empty, ErrorNote, Field, Flash, Form, Note, Seg, Select, Skeleton, Status, Tag } from '../ui/kit';
import { useToast } from '../ui/toast';
import { useTree, useTypes } from './shared';

/* C. Tuzilma va shtat (TZ 5.2–5.4). Koʻrinishi va xatti-harakati — design/js/screens/staff.js maketi boʻyicha:
   chapda daraxt, oʻngda tanlangan tugun: aholi soni, brigadalar, lavozimlar jadvali (meʼyor, tasdiqlangan, stavkalar holati).
   Shtatni meʼyor boʻyicha server hisoblaydi; mijoz faqat koʻrsatadi va rahbar qarorini yuboradi. */

const INT = /^\d{0,7}$/;

/** Meʼyor matni — qoidaning oʻzidan (dict.staff.norms dagi rule). */
export function normText(rule: Rule): string {
  const parts: string[] = [];
  const n = (x: number | undefined) => fmtInt(x ?? 0);
  switch (rule.type) {
    case 'per_institution': parts.push(t('norm.perInstitution', { n: fmtRate(rule.n ?? 1) })); break;
    case 'fixed': parts.push(t('norm.fixed', { n: fmtRate(rule.n ?? 0) })); break;
    case 'per_population': parts.push(t('norm.perPopulation', { n: n(rule.per) })); break;
    case 'per_10000': parts.push(t('norm.per10000', { n: fmtRate(rule.rate ?? 0) })); break;
    case 'per_equipped_room':
      parts.push(t('norm.perRoom', { what: tMaybe(`norm.equipment.${rule.equipment ?? ''}`) ?? rule.equipment ?? '' }));
      if (rule.per_population) parts.push(t('norm.perPopulation', { n: n(rule.per_population) }));
      break;
    case 'per_beds': parts.push(rule.more_than != null ? t('norm.bedsMoreThan', { beds: n(rule.more_than), n: fmtRate(rule.n ?? 0) }) : t('norm.perBeds', { n: n(rule.per) })); break;
    case 'per_area': parts.push(t('norm.perArea', { n: n(rule.per_m2) })); break;
    case 'by_doctor_rate': parts.push(t('norm.byDoctor')); break;
    case 'round_the_clock': parts.push(t('norm.roundTheClock', { n: fmtRate(rule.rates ?? 0) })); break;
    case 'manual': parts.push(t('norm.manual')); break;
    default: parts.push(t('norm.other'));
  }
  if (rule.type === 'per_beds' && rule.profile) parts.push(t('norm.profile', { p: rule.profile }));
  if (rule.with_attached) parts.push(t('norm.withAttached'));
  if (rule.if_population_gt != null) parts.push(t('norm.ifPopulationGt', { n: n(rule.if_population_gt) }));
  if (rule.if_building) parts.push(t('norm.ifBuilding'));
  if (rule.min != null) parts.push(t('norm.min', { n: fmtRate(rule.min) }));
  if (rule.max != null) parts.push(t('norm.max', { n: fmtRate(rule.max) }));
  return parts.join(', ');
}

type TreeItem = OrgNode & { kids: TreeItem[] };
function buildTree(nodes: OrgNode[]): TreeItem[] {
  const map = new Map<string, TreeItem>(nodes.map(n => [n.id, { ...n, kids: [] }]));
  const roots: TreeItem[] = [];
  for (const n of map.values()) {
    const parent = n.parent_id ? map.get(n.parent_id) : undefined;   // ota tugun koʻrinmasa (boshqa hudud) — bu tugun ildiz
    (parent ? parent.kids : roots).push(n);
  }
  return roots;
}

function TreeList({ items, selected, onSelect }: { items: TreeItem[]; selected: string | null; onSelect: (id: string) => void }) {
  return (
    <ul>
      {items.map(n => (
        <li key={n.id}>
          <button type="button" aria-current={n.id === selected ? 'true' : undefined} data-node={n.name} onClick={() => onSelect(n.id)}>
            <Icon name={n.type === 'team' ? 'users' : 'building'} sm /><span className="grow">{n.name}</span>
            {n.status !== 'active' && <Tag>{t(n.status === 'archived' ? 'node.status.archived' : 'node.status.suspended')}</Tag>}
          </button>
          {n.kids.length > 0 && <TreeList items={n.kids} selected={selected} onSelect={onSelect} />}
        </li>
      ))}
    </ul>
  );
}

function populationHint(ty: NodeType | undefined): string | undefined {
  if (!ty || ty.population_min == null) return undefined;
  return ty.population_max != null ? t('node.popRange', { min: fmtInt(ty.population_min), max: fmtInt(ty.population_max) }) : t('node.popFrom', { min: fmtInt(ty.population_min) });
}

/** Yangi tugun shakli. parent = null — ildiz tugun (viloyat). */
function CreateNode({ parent, types, primary, onDone, onCancel }: { parent: OrgNode | null; types: NodeTypes; primary: boolean; onDone: (n: OrgNode) => void; onCancel?: () => void }) {
  const qc = useQueryClient();
  const allowed = useMemo(() => Object.entries(types).filter(([, ty]) => ty.parents.includes(parent ? parent.type : null)), [types, parent]);
  const [type, setType] = useState(allowed[0]?.[0] ?? '');
  const [name, setName] = useState('');
  const [pop, setPop] = useState('');
  const ty = types[type];
  const needsPop = ty?.population_min != null;
  const create = useMutation({
    mutationFn: () => post<OrgNode>('/api/org/nodes', { parent_id: parent?.id ?? null, type, name: name.trim(), params: needsPop && pop ? { population: Number(pop) } : {} }),
    onSuccess: async n => { await qc.invalidateQueries({ queryKey: ['org', 'tree'] }); onDone(n); },
  });
  const why = [!name.trim() && t('node.name'), needsPop && !pop && t('staff.pop')].filter((x): x is string => !!x);
  if (!allowed.length) return <Note kind="info" title={t('node.noChildTypes')} />;
  return (
    <Form onSubmit={() => { if (!why.length) create.mutate(); }} className="card stack enter" label={t('node.create')}>
      <h2>{parent ? t('node.createIn', { name: parent.name }) : t('node.createRoot')}</h2>
      <div className="fields">
        {allowed.length > 1
          ? <Select id="node-type" label={t('node.type')} value={type} onChange={setType} options={allowed.map(([code, x]) => ({ v: code, l: loc(x.title) }))} />
          : <div className="field"><span className="field__label">{t('node.type')}</span><span className="row field__static"><Tag kind="accent">{loc(ty?.title)}</Tag></span></div>}
        <div className="grow"><Field id="node-name" label={t('node.name')} value={name} onChange={setName} autoFocus /></div>
        {needsPop && <Field id="node-pop" label={t('staff.pop')} hint={populationHint(ty)} value={pop} onChange={setPop} inputMode="numeric" pattern={INT} />}
      </div>
      {create.isError && <Note kind="danger" title={errorText(create.error)} />}
      <div className="row row--top">
        <Btn level={primary ? 'primary' : 'secondary'} icon="plus" submit busy={create.isPending} why={why} id="node-create">{t('node.createGo')}</Btn>
        {onCancel && <Btn level="text" onClick={onCancel}>{t('common.back')}</Btn>}
      </div>
    </Form>
  );
}

function Rename({ node, primary, onDone }: { node: OrgNode; primary: boolean; onDone: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState(node.name);
  const save = useMutation({
    mutationFn: () => patch<OrgNode>(`/api/org/nodes/${node.id}`, { name: name.trim() }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['org', 'tree'] }); await qc.invalidateQueries({ queryKey: ['staff', 'node', node.id] }); onDone(); },
  });
  const why = !name.trim() ? [t('node.name')] : [];
  const same = name.trim() === node.name;
  return (
    <Form onSubmit={() => { if (!why.length && !same) save.mutate(); }} className="card stack enter" label={t('node.rename')}>
      <Field id="node-rename" label={t('node.newName')} value={name} onChange={setName} autoFocus />
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      <div className="row row--top">
        <Btn level={primary ? 'primary' : 'secondary'} submit busy={save.isPending} why={same ? [t('node.sameName')] : why} whyLead={same ? t('common.because') : undefined}>{t('node.renameGo')}</Btn>
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </Form>
  );
}

/** Arxivlash — qaytarib boʻlmaydi: avval tugunga nima tayanishi koʻrsatiladi, keyin joyida tasdiqlash. */
function Archive({ node, onDone }: { node: OrgNode; onDone: () => void }) {
  const qc = useQueryClient();
  const deps = useQuery({ queryKey: ['org', 'dependents', node.id], queryFn: () => get<Dependents>(`/api/org/nodes/${node.id}/dependents`), gcTime: 0 });
  const archive = useMutation({
    mutationFn: () => post<OrgNode>(`/api/org/nodes/${node.id}/status`, { status: 'archived' }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['org'] }); await qc.invalidateQueries({ queryKey: ['staff'] }); onDone(); },
  });
  if (deps.isPending) return <Skeleton rows={1} />;
  if (deps.isError) return <ErrorNote error={deps.error} retry={() => void deps.refetch()} />;
  const blocked = deps.data.staff > 0 || deps.data.children > 0;
  return (
    <div className="card stack enter" role="group" aria-label={t('node.archive')}>
      <h2>{t('node.archiveTitle', { name: node.name })}</h2>
      <dl className="kv">
        <dt>{t('node.dep.staff')}</dt><dd>{fmtInt(deps.data.staff)}</dd>
        <dt>{t('node.dep.children')}</dt><dd>{fmtInt(deps.data.children)}</dd>
      </dl>
      <p className="muted">{blocked ? t('node.archiveBlocked') : t('node.archiveFree')}</p>
      {archive.isError && <Note kind="danger" title={errorText(archive.error)} />}
      <div className="row row--top">
        {blocked
          ? <Btn level="danger" why={[t('node.archiveWhy')]} whyLead={t('common.because')}>{t('node.archiveGo')}</Btn>
          : <Confirm label={t('node.archiveGo')} question={t('node.archiveQuestion')} yes={t('node.archiveYes')} busy={archive.isPending} onYes={() => archive.mutate()} />}
        <Btn level="text" onClick={onDone}>{t('common.back')}</Btn>
      </div>
    </div>
  );
}

function Slots({ p, norm }: { p: Position | undefined; norm: number | null }) {
  if (!p || (!p.rates && !p.occupied && !p.proposed)) return <span className="muted small">{t('staff.notApproved')}</span>;
  const over = norm != null ? p.rates - norm : 0;
  return (
    <span className="slots">
      {p.occupied > 0 && <Status kind="ok">{t('staff.busy', { n: fmtRate(p.occupied) })}</Status>}
      {p.proposed > 0 && <Status kind="info">{t('staff.cand', { n: fmtRate(p.proposed) })}</Status>}
      {p.free > 0 && <Status kind="warn">{t('staff.free', { n: fmtRate(p.free) })}</Status>}
      {over > 0 && <Status kind="danger">{t('staff.over', { n: fmtRate(over) })}</Status>}
    </span>
  );
}

type Row = { post: string; title: string; rule: Rule | null; norm: number | null; position: Position | undefined };
const toDraft = (rows: Row[]): Record<string, string> => Object.fromEntries(rows.map(r => [r.post, r.position && r.position.rates > 0 ? String(r.position.rates) : '']));
const num = (s: string | undefined) => (s ? Number(s.replace(',', '.')) : 0);

function StaffTable({ data, canManage, whole }: { data: StaffNode; canManage: boolean; whole: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const rows = useMemo<Row[]>(() => {
    const byPost = new Map(data.positions.map(p => [p.post, p]));
    const out: Row[] = data.proposal.rows.map((r: ProposalRow) => ({ post: r.post, title: loc(r.title), rule: r.rule, norm: r.rates, position: byPost.get(r.post) }));
    const seen = new Set(out.map(r => r.post));
    for (const p of data.positions) if (!seen.has(p.post) && (p.rates > 0 || p.occupied > 0 || p.proposed > 0)) out.push({ post: p.post, title: loc(p.title), rule: null, norm: p.norm_rates, position: p });
    return out;
  }, [data]);
  const saved = useMemo(() => toDraft(rows), [rows]);
  const [draft, setDraft] = useState(saved);
  const savedKey = JSON.stringify(saved);
  // Server holati oʻzgargandagina qoralama yangilanadi; bir xil maʼlumot qayta kelsa, kiritilgan narsa joyida qoladi.
  useEffect(() => setDraft(JSON.parse(savedKey) as Record<string, string>), [savedKey]);

  const dirty = rows.some(r => num(draft[r.post]) !== num(saved[r.post]));
  const differs = rows.some(r => r.norm != null && r.norm !== num(saved[r.post]));
  const mode: 'save' | 'apply' | 'none' = dirty ? 'save' : differs ? 'apply' : 'none';
  const active = data.node.status === 'active';

  const save = useMutation({
    mutationFn: (rates: Record<string, number>) => put<{ version: number; effective_from: string }>(`/api/staff/nodes/${data.node.id}/positions`,
      { positions: rows.filter(r => (rates[r.post] ?? 0) > 0).map(r => ({ post: r.post, rates: rates[r.post] })) }),
    onSuccess: async v => { await qc.invalidateQueries({ queryKey: ['staff', 'node', data.node.id] }); toast(t('staff.saved', { n: v.version })); },
  });
  function go() {
    // «Taklifni qoʻllash»: meʼyor boʻyicha son; meʼyor son bermagan lavozim (rahbar kiritadi) — saqlangani qoladi.
    const rates = Object.fromEntries(rows.map(r => [r.post, mode === 'apply' ? r.norm ?? num(saved[r.post]) : num(draft[r.post])]));
    save.mutate(rates);
  }
  const rateOk = whole ? /^\d{0,3}$/ : /^\d{0,3}([.,]\d{0,2})?$/;
  const version = data.versions[0];

  return (
    <>
      <div className="scroll-x">
        <table className="table" id="staff-table">
          <thead><tr>
            <th>{t('staff.col.post')}</th><th>{t('staff.col.norm')}</th><th className="n">{t('staff.col.need')}</th><th className="n">{t('staff.col.approved')}</th><th>{t('staff.col.state')}</th>
          </tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.post} data-post={r.post}>
                <td>{r.title}</td>
                <td className="muted">{r.rule ? normText(r.rule) : t('norm.none')}</td>
                <td className="n"><b>{r.norm == null ? '—' : <Count value={fmtRate(r.norm)} />}</b></td>
                <td className="n">
                  {canManage && active
                    ? <input className="input input--rate" inputMode={whole ? 'numeric' : 'decimal'} autoComplete="off" aria-label={t('staff.rateFor', { post: r.title })} value={draft[r.post] ?? ''}
                        data-flag={r.norm != null && draft[r.post] && num(draft[r.post]) !== r.norm ? 'warn' : undefined}
                        onChange={e => { if (rateOk.test(e.target.value)) setDraft(d => ({ ...d, [r.post]: e.target.value })); }} />
                    : <Flash watch={r.position?.rates ?? 0}>{r.position && r.position.rates > 0 ? fmtRate(r.position.rates) : '—'}</Flash>}
                </td>
                <td><Flash watch={`${r.position?.occupied}/${r.position?.proposed}/${r.position?.free}`}><Slots p={r.position} norm={r.norm} /></Flash></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted" id="staff-version">{version ? t('staff.version', { n: version.number, date: fmtDate(version.effective_from) }) : t('staff.noVersion')}{whole ? ` ${t('staff.wholeOnly')}` : ''}</p>
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {canManage && active && (
        <div className="row row--top">
          <Btn level="primary" id="primary" icon="check" busy={save.isPending} onClick={go}
            why={mode === 'none' ? [t('staff.nothingToSave')] : []} whyLead={t('common.because')}>
            {mode === 'save' ? t('staff.save') : t('staff.apply')}
          </Btn>
          {dirty && <Btn level="text" icon="undo" onClick={() => setDraft(saved)}>{t('staff.revert')}</Btn>}
        </div>
      )}
    </>
  );
}

/* Muassasa modeli (yagona standart 2026): amaldagi yoki yangi — shtat normalari va turni aniqlash shunga bogʻliq. */
function ModelPick({ node }: { node: OrgNode }) {
  const qc = useQueryClient();
  const model = typeof node.params['model'] === 'string' ? (node.params['model'] as string) : 'new';
  const save = useMutation({ mutationFn: (v: string) => patch<OrgNode>(`/api/org/nodes/${node.id}`, { params: { model: v } }), onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['staff', 'node', node.id] }); await qc.invalidateQueries({ queryKey: ['org', 'tree'] }); } });
  return (
    <div className="stack stack--tight" data-model={model}>
      <Seg name="node-model" label={t('model.label')} value={model} onChange={v => save.mutate(v)} options={[{ v: 'new', l: t('model.new') }, { v: 'current', l: t('model.current') }]} />
      <p className="small muted">{t(model === 'new' ? 'model.newHint' : 'model.currentHint')}</p>
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
    </div>
  );
}

function Population({ data, canManage, types }: { data: StaffNode; canManage: boolean; types: NodeTypes }) {
  const qc = useQueryClient();
  const saved = data.node.params['population'];
  const savedText = typeof saved === 'number' ? String(saved) : '';
  const [pop, setPop] = useState(savedText);
  const [warnings, setWarnings] = useState<NodeWarning[]>([]);
  useEffect(() => setPop(savedText), [savedText]);
  const save = useMutation({
    mutationFn: () => patch<OrgNode & { warnings: NodeWarning[] }>(`/api/org/nodes/${data.node.id}`, { params: { population: Number(pop) } }),
    onSuccess: async r => { setWarnings(r.warnings ?? []); await qc.invalidateQueries({ queryKey: ['staff', 'node', data.node.id] }); await qc.invalidateQueries({ queryKey: ['org', 'tree'] }); },
  });
  const dirty = pop !== savedText && pop !== '';
  const teams = data.proposal.teams;
  const editable = canManage && data.node.status === 'active';
  return (
    <div className="stack">
      <div className="row row--top">
        <label className="field" htmlFor="pop">
          <span className="field__label">{t('staff.pop')}</span>
          <span className="num">
            <input className="input" id="pop" inputMode="numeric" autoComplete="off" readOnly={!editable} value={pop}
              onChange={e => { if (INT.test(e.target.value)) setPop(e.target.value); }}
              onKeyDown={e => { if (e.key === 'Enter' && dirty) { e.preventDefault(); save.mutate(); } }} />
            <span className="num__unit">{t('staff.pop.unit')}</span>
          </span>
          <span className="field__hint">{populationHint(types[data.node.type]) ?? ''}</span>
        </label>
        {editable && dirty && <div className="field field--action enter"><Btn level="secondary" id="pop-save" busy={save.isPending} onClick={() => save.mutate()}>{t('staff.popSave')}</Btn></div>}
        {teams && <p className="grow field--action">{t('staff.teams')}: <b id="teams"><Count value={fmtInt(teams.count)} /></b> <span className="muted small">{t('staff.teams.rule', { n: fmtInt(teams.per_team) })}</span></p>}
      </div>
      {editable && <ModelPick node={data.node} />}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {warnings.map(w => (
        <Note key={w.code} kind="warn"
          title={w.code === 'org.node.type_threshold' ? t('staff.type.changed', { type: loc(types[w.suggested_type ?? '']?.title) }) : t('staff.warning', { code: w.code })}
          text={w.code === 'org.node.type_threshold' ? t('staff.type.changedText') : undefined} />
      ))}
    </div>
  );
}

function Detail({ node, types, wp, onSelect }: { node: OrgNode; types: NodeTypes; wp: Workplace; onSelect: (id: string) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const canOrg = wp.permissions.includes('org.manage');
  const canStaff = wp.permissions.includes('staff.manage');
  const canView = wp.permissions.includes('staff.view');
  const [panel, setPanel] = useState<'none' | 'create' | 'rename' | 'archive'>('none');
  const staff = useQuery({ queryKey: ['staff', 'node', node.id], queryFn: () => get<StaffNode>(`/api/staff/nodes/${node.id}`), enabled: canView });
  const status = useMutation({
    mutationFn: (s: 'active' | 'suspended') => post<OrgNode>(`/api/org/nodes/${node.id}/status`, { status: s }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['org', 'tree'] }); await qc.invalidateQueries({ queryKey: ['staff', 'node', node.id] }); },
  });
  const ty = types[node.type];
  const hasRows = !!staff.data && (staff.data.proposal.rows.length > 0 || staff.data.positions.some(p => p.rates > 0 || p.occupied > 0 || p.proposed > 0));
  const staffPrimary = hasRows && canStaff && node.status === 'active';
  const childTypes = Object.values(types).some(x => x.parents.includes(node.type));

  return (
    <div className="stack stack--loose screen-enter">
      <div className="row row--between">
        <h2 id="node-title">{node.name}</h2>
        <span className="row">
          {node.status !== 'active' && <Status kind={node.status === 'archived' ? 'danger' : 'warn'}>{t(node.status === 'archived' ? 'node.status.archived' : 'node.status.suspended')}</Status>}
          <Tag kind="accent">{loc(ty?.title) || node.type}</Tag>
        </span>
      </div>

      {canOrg && node.status !== 'archived' && panel === 'none' && (
        <div className="row" role="group" aria-label={t('node.actions')}>
          {childTypes && node.status === 'active' && <Btn level="secondary" icon="plus" id="add-child" onClick={() => setPanel('create')}>{t('node.create')}</Btn>}
          <Btn level="text" icon="edit" onClick={() => setPanel('rename')}>{t('node.rename')}</Btn>
          {node.status === 'active'
            // Toʻxtatish qaytariladi — oyna soʻralmaydi, xabar ichida «Bekor qilish» bor.
            ? <Btn level="text" icon="clock" busy={status.isPending} onClick={() => status.mutate('suspended', { onSuccess: () => toast(t('node.suspended'), () => status.mutate('active')) })}>{t('node.suspend')}</Btn>
            : <Btn level="text" icon="refresh" busy={status.isPending} onClick={() => status.mutate('active', { onSuccess: () => toast(t('node.resumed'), () => status.mutate('suspended')) })}>{t('node.resume')}</Btn>}
          <Btn level="danger" onClick={() => setPanel('archive')}>{t('node.archive')}</Btn>
        </div>
      )}
      {status.isError && <Note kind="danger" title={errorText(status.error)} />}
      {panel === 'create' && <CreateNode parent={node} types={types} primary={!staffPrimary} onCancel={() => setPanel('none')} onDone={n => { setPanel('none'); onSelect(n.id); }} />}
      {panel === 'rename' && <Rename node={node} primary={!staffPrimary} onDone={() => setPanel('none')} />}
      {panel === 'archive' && <Archive node={node} onDone={() => setPanel('none')} />}

      {!canView ? <Note kind="info" title={t('err.deniedTitle')} text={t('staff.noView')} />
        : staff.isPending ? <Skeleton rows={5} />
        : staff.isError ? <ErrorNote error={staff.error} retry={() => void staff.refetch()} />
        : <>
            {(ty?.population_min != null || staff.data.proposal.teams) && <Population data={staff.data} canManage={canOrg} types={types} />}
            {hasRows
              ? <StaffTable data={staff.data} canManage={canStaff} whole={!!ty?.whole_rates_only} />
              : <Empty icon="users" title={t('staff.empty.title')} text={canOrg && childTypes ? t('staff.empty.textManage') : t('staff.empty.text')} />}
          </>}
    </div>
  );
}

export function Structure({ wp }: { wp: Workplace }) {
  const tree = useTree();
  const types = useTypes();
  const [selected, setSelected] = useState<string | null>(null);
  const canOrg = wp.permissions.includes('org.manage');
  const canRoot = canOrg && !wp.node;   // ildiz tugunni faqat butun platforma boʻyicha huquqi bor xodim yaratadi
  const [addRoot, setAddRoot] = useState(false);
  const roots = useMemo(() => buildTree(tree.data ?? []), [tree.data]);
  const node = tree.data?.find(n => n.id === selected) ?? null;
  useEffect(() => {
    // Birinchi ochilishda: xodimning oʻz tuguni, boʻlmasa — daraxtning birinchi tuguni.
    if (!node && tree.data?.length) setSelected(tree.data.find(n => n.id === wp.node?.id)?.id ?? roots[0]?.id ?? null);
  }, [node, tree.data, roots, wp.node]);

  const title = <h1>{t('screen.structure')}</h1>;
  if (tree.isPending || types.isPending) return <>{title}<Skeleton rows={5} /></>;
  if (tree.isError) return <>{title}<ErrorNote error={tree.error} retry={() => void tree.refetch()} /></>;
  if (types.isError) return <>{title}<ErrorNote error={types.error} retry={() => void types.refetch()} /></>;

  if (!tree.data.length) return (
    <>{title}
      <Empty icon="building" title={t('tree.empty.title')} text={canRoot ? t('tree.empty.textAdmin') : t('tree.empty.text')} />
      {canRoot && <CreateNode parent={null} types={types.data} primary onDone={n => setSelected(n.id)} />}
    </>
  );
  return (
    <>{title}
      <div className="cols cols--tree">
        <nav className="card stack" aria-label={t('staff.tree')}>
          <div className="tree"><TreeList items={roots} selected={selected} onSelect={id => { setAddRoot(false); setSelected(id); }} /></div>
          {canRoot && !addRoot && <Btn level="text" icon="plus" onClick={() => setAddRoot(true)}>{t('node.addRoot')}</Btn>}
        </nav>
        <div className="stack stack--loose" id="detail">
          {addRoot
            ? <CreateNode parent={null} types={types.data} primary onCancel={() => setAddRoot(false)} onDone={n => { setAddRoot(false); setSelected(n.id); }} />
            : node && <Detail key={node.id} node={node} types={types.data} wp={wp} onSelect={setSelected} />}
        </div>
      </div>
    </>
  );
}
