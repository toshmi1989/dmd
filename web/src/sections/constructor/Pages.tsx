import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { loc, locAny, t, type Key } from '../../i18n';
import { del, errorText, get, post, put } from '../../lib/api';
import type { CnPackageFull, CnReport, MapRole, MapStage, RoleMapData } from '../../lib/constructor';
import type { Field as FieldDesc, FieldType, FormDesc, Option, Text } from '../../lib/forms';
import { Icon } from '../../ui/Icon';
import { Btn, ErrorNote, Field, Note, Select, Skeleton, Status, Tag } from '../../ui/kit';
import { CondEdit, condText, fieldSources, patientSources } from './CondEdit';
import { FieldPicker, FormPicker, StepPicker } from './Bricks';

/* Konstruktor — «sahifalar»: tanlangan lavozim ekranining nusxasi. Menyu, sahifa nomlari, bemor kartasining bosqichlari, savolnomalar
   va savollar xuddi ish joyidagidek koʻrinadi; istalgan joyni bossangiz — oʻng tomonda oʻsha narsani tahrirlash ochiladi
   (nomini oʻzgartirish, qoʻshish, olib tashlash, tartibini almashtirish). Har bir oʻzgarish qoralamaga tushadi: ish joylari
   «Eʼlon qilish»dan keyingina koʻradi. Kodlar foydalanuvchiga koʻrsatilmaydi — ular avtomatik tuziladi. */

type Json = Record<string, unknown>;
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

type Sel =
  | { kind: 'section'; i: number }
  | { kind: 'newSection' }
  | { kind: 'card'; card: string }
  | { kind: 'step'; card: string; i: number }
  | { kind: 'newStep'; card: string; at?: number }
  | { kind: 'form'; card: string; step: number; form: string }
  | { kind: 'newForm'; card: string; step: number; mode?: 'existing' | 'new' }
  | { kind: 'field'; form: string; code: string }
  | { kind: 'newField'; form: string; after: number; type?: FieldType };
/** «+» bosilganda ochiladigan oyna: nima qoʻshamiz. */
type Dlg = { kind: 'step'; card: string } | { kind: 'form'; card: string; step: number } | { kind: 'field'; form: string; after: number; name?: string } | null;
type View = { kind: 'section'; i: number } | { kind: 'card'; card: string };

const TYPES: { v: FieldType; l: Key }[] = [
  { v: 'yesno', l: 'pg.type.yesno' }, { v: 'choice', l: 'pg.type.choice' }, { v: 'multi', l: 'pg.type.multi' }, { v: 'number', l: 'pg.type.number' },
  { v: 'text', l: 'pg.type.text' }, { v: 'date', l: 'pg.type.date' }, { v: 'section', l: 'pg.type.section' }, { v: 'note', l: 'pg.type.note' },
];
const GROUPS: { v: string; l: Key }[] = [{ v: '', l: 'pg.group.none' }, { v: 'start', l: 'nav.group.start' }, { v: 'org', l: 'nav.group.org' }, { v: 'work', l: 'nav.group.work' },
  { v: 'access', l: 'nav.group.access' }, { v: 'ops', l: 'nav.group.ops' }, { v: 'expert', l: 'nav.group.expert' }];
const BLOCKS = new Set(['attention', 'dynamics', 'dx', 'plan', 'rx', 'sign', 'advice', 'education']);

/** Matndan kod: lotin harflari, raqam va «_»; band boʻlsa — raqam qoʻshiladi. Foydalanuvchi kodni koʻrmaydi. */
export function makeCode(text: string, taken: string[], prefix = ''): string {
  const base = (prefix + text.toLowerCase().replace(/[ʻʼ'`’]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')).slice(0, 24).replace(/_+$/, '') || `${prefix}q`;
  const start = /^[a-z]/.test(base) ? base : `q_${base}`;
  let code = start, n = 2;
  while (taken.includes(code)) code = `${start}_${n++}`;
  return code;
}

/* ───────── Tahrirlash: ishchi paket, qoralama, eʼlon ───────── */

/** Bitta oʻzgarish: ishchi paket boʻlmasa ochiladi, tavsifning joriy matni olinadi, oʻzgartiriladi va qoralamaga yoziladi. create — yangi tavsif. */
export function useEdit(ensure: () => Promise<string>) {
  const qc = useQueryClient();
  const [err, setErr] = useState('');
  const edit = useMutation({
    mutationFn: async ({ code, fn, create }: { code: string; fn: (c: Json) => void; create?: Json }) => {
      const id = await ensure();
      const draft = (await get<CnPackageFull>(`/api/constructor/packages/${id}`)).drafts.find(d => d.code === code)?.content;
      const cur = create ?? (draft as Json | undefined) ?? (await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(code)}`)).content;
      const c = clone(cur);
      fn(c);
      await put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(code)}`, { content: c });
    },
    onSuccess: () => { setErr(''); void qc.invalidateQueries({ queryKey: ['cn'] }); },
    onError: e => setErr(errorText(e)),
  });
  return { run: (code: string, fn: (c: Json) => void, create?: Json) => edit.mutateAsync({ code, fn, create }).catch(() => undefined), busy: edit.isPending, err };
}

function useDrafts(working: string | null) {
  return useQuery({ queryKey: ['cn', 'pkg', working], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
}

/** Tavsifning hozirgi matni: ishchi paketdagi qoralama boʻlsa — u, aks holda eʼlon qilingani. */
export function useContents(codes: string[], working: string | null) {
  const pkg = useDrafts(working);
  const drafts = pkg.data?.state === 'draft' ? pkg.data.drafts : [];
  // Qoralamasi bor tavsif eʼlon qilinganidan soʻralmaydi: yangi (hali eʼlon qilinmagan) tavsif boʻlsa, soʻrov 404 qaytarardi.
  const ready = !working || pkg.isSuccess || pkg.isError;
  const res = useQueries({ queries: codes.map(code => ({ queryKey: ['cn', 'desc', code], queryFn: () => get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(code)}`).then(r => r.content), staleTime: 60_000,
    enabled: ready && !drafts.some(d => d.code === code) })) });
  const out: Record<string, Json | undefined> = {};
  codes.forEach((c, i) => { out[c] = (drafts.find(d => d.code === c)?.content as Json | undefined) ?? res[i]?.data; });
  return out;
}

export function Pages({ working, ensure, openHistory }: { working: string | null; ensure: () => Promise<string>; openHistory: () => void }) {
  const map = useQuery({ queryKey: ['cn', 'map', working], queryFn: () => get<RoleMapData>(`/api/constructor/map${working ? `?package_id=${working}` : ''}`) });
  const pkg = useDrafts(working);
  const [roleCode, setRoleCode] = useState('role.nurse');
  const [view, setView] = useState<View>({ kind: 'section', i: 0 });
  const [sel, setSel] = useState<Sel | null>(null);
  const [dlg, setDlg] = useState<Dlg>(null);
  const { run, busy, err } = useEdit(ensure);

  const roles = map.data?.roles ?? [];
  const role: MapRole | undefined = roles.find(r => r.code === roleCode) ?? roles[0];
  const wpCode = role?.workplace?.code ?? '';
  const cards = role?.stages ?? [];
  const contents = useContents([wpCode, ...cards.map(c => c.card)].filter(Boolean), working);
  if (map.isPending) return <Skeleton rows={6} />;
  if (map.isError) return <ErrorNote error={map.error} retry={() => void map.refetch()} />;
  const data = map.data;
  const wp = contents[wpCode];
  const sections = ((wp?.['sections'] as Json[] | undefined) ?? role?.workplace?.sections ?? []) as { code: string; title?: Text; hint?: Text; group?: string }[];
  const changes = pkg.data?.state === 'draft' ? pkg.data.drafts.length : 0;     // eʼlon qilingan paket — oʻzgarish emas
  const pickRole = (code: string) => { setRoleCode(code); setView({ kind: 'section', i: 0 }); setSel(null); };
  const allSections = new Map<string, Text | undefined>();
  for (const r of data.roles) for (const s of r.workplace?.sections ?? []) if (!allSections.has(s.code)) allSections.set(s.code, s.title);
  const clinical = data.roles.filter(r => r.stages.length > 0 || r.moves.length > 0);
  const other = data.roles.filter(r => !clinical.includes(r));
  const shared = role?.workplace ? (data.workplace_users[role.workplace.code] ?? []).filter(x => x !== role.code) : [];
  const sortRoles = (rs: MapRole[]) => [...rs].sort((a, b) => loc(a.title).localeCompare(loc(b.title)));
  const changed = (r: MapRole) => r.draft || !!r.workplace?.draft || r.stages.some(s => s.draft);

  return (
    <div className="stack" id="pages">
      <PublishBar working={working} changes={changes} openHistory={openHistory} />
      {err && <Note kind="danger" title={err} />}
      <section className="stack stack--tight" aria-label={t('pg.roles')} id="pg-roles">
        <p className="label-caps">{t('pg.roles')}</p>
        {/* Bemor bilan ishlaydiganlar — tugmalar (koʻp sozlanadi); qolganlari — bitta roʻyxatda. */}
        <div className="pg-roles" aria-label={t('pg.roles.clinical')}>
          {sortRoles(clinical).map(r => (
            <button key={r.code} type="button" className="chip" aria-pressed={r.code === role?.code} data-role-pick={r.code} onClick={() => pickRole(r.code)}>
              {loc(r.title)}{changed(r) && <span className="chip__dot" aria-label={t('map.changed')} />}
            </button>))}
          <span className="pg-roles__other">
            <Select id="pg-role-other" label={t('pg.roles.other')} value={other.some(r => r.code === role?.code) ? role!.code : ''} onChange={v => v && pickRole(v)}
              options={[{ v: '', l: t('pg.roles.pick') }, ...sortRoles(other).map(r => ({ v: r.code, l: loc(r.title) + (changed(r) ? ' •' : '') }))]} />
          </span>
        </div>
      </section>
      {role && (
        <div className="pg" data-role={role.code}>
          <div className="pg-frame" aria-label={t('pg.preview', { role: loc(role.title) })}>
            <div className="pg-frame__bar"><Icon name="user" sm /><span className="strong">{loc(role.title)}</span><span className="small muted">{t('pg.previewHint')}</span></div>
            <div className="pg-frame__body">
              <nav className="pg-side" aria-label={t('pg.menu')}>
                <p className="label-caps">{t('pg.menu')}</p>
                {!role.workplace && <p className="small muted">{t('map.noWorkplace')}</p>}
                {sections.map((s, i) => (
                  <Pick key={`${s.code}${i}`} id={`pg-sec-${i}`} on={sel?.kind === 'section' && sel.i === i} current={view.kind === 'section' && view.i === i}
                    onPick={() => { setView({ kind: 'section', i }); setSel({ kind: 'section', i }); }} className="pg-side__item">
                    <Icon name="right" sm /><span>{loc(s.title)}</span>
                  </Pick>))}
                {role.workplace && <button type="button" className="pg-add" id="pg-add-section" onClick={() => setSel({ kind: 'newSection' })}><Icon name="plus" sm />{t('pg.addSection')}</button>}
                {cards.length > 0 && <p className="label-caps pg-side__sep">{t('pg.cards')}</p>}
                {cards.map(c => (
                  <Pick key={c.card} id={`pg-card-${c.card.replace(/\./g, '-')}`} on={sel?.kind === 'card' && sel.card === c.card} current={view.kind === 'card' && view.card === c.card}
                    onPick={() => { setView({ kind: 'card', card: c.card }); setSel({ kind: 'card', card: c.card }); }} className="pg-side__item">
                    <Icon name="doc" sm /><span>{locAny((contents[c.card]?.['title'] as Text | undefined) ?? c.title)}</span>
                  </Pick>))}
              </nav>
              <div className="pg-main">
                {view.kind === 'section'
                  ? <SectionPreview s={sections[view.i]} i={view.i} sel={sel} setSel={setSel} />
                  : <CardPreview stage={cards.find(c => c.card === view.card)} content={contents[view.card]} working={working} sel={sel} setSel={setSel} setDlg={setDlg} />}
              </div>
            </div>
          </div>
          <aside className="pg-edit card stack" id="pg-edit" aria-label={t('pg.edit')}>
            {shared.length > 0 && <Note kind="info" title={t('pg.shared', { list: shared.map(c => loc(data.roles.find(r => r.code === c)?.title)).join(', ') })} />}
            <EditPanel sel={sel} setSel={setSel} setView={setView} run={run} busy={busy} role={role} sections={sections} wpCode={wpCode}
              allSections={allSections} cards={cards} contents={contents} working={working} forms={data.forms} />
          </aside>
          <Pickers dlg={dlg} setDlg={setDlg} setSel={setSel} run={run} contents={contents} forms={data.forms} />
        </div>)}
    </div>
  );
}

/** Bosiladigan element: tanlanganda chegarasi koʻk; klaviaturadan Enter bilan ham tanlanadi. */
function Pick({ id, on, current, onPick, className, children }: { id?: string; on: boolean; current?: boolean; onPick: () => void; className?: string; children: ReactNode }) {
  return (
    <div id={id} role="button" tabIndex={0} className={`pick ${className ?? ''}`} aria-pressed={on} aria-current={current ? 'page' : undefined}
      onClick={e => { e.stopPropagation(); onPick(); }} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onPick(); } }}>
      {children}
    </div>
  );
}

function SectionPreview({ s, i, sel, setSel }: { s?: { code: string; title?: Text; hint?: Text }; i: number; sel: Sel | null; setSel: (s: Sel) => void }) {
  if (!s) return <p className="muted">{t('pg.empty')}</p>;
  const on = sel?.kind === 'section' && sel.i === i;
  return (
    <div className="stack">
      <Pick id="pg-page-title" on={on} onPick={() => setSel({ kind: 'section', i })}><h1>{loc(s.title)}</h1></Pick>
      <Pick on={on} onPick={() => setSel({ kind: 'section', i })}>
        {s.hint && loc(s.hint) ? <p className="page-hint"><Icon name="info" sm /><span>{loc(s.hint)}</span></p> : <p className="small muted">{t('pg.noHint')}</p>}
      </Pick>
      <div className="pg-placeholder"><Icon name="lock" /><span>{t('pg.builtIn')}</span></div>
    </div>
  );
}

function CardPreview({ stage, content, working, sel, setSel, setDlg }: { stage?: MapStage; content?: Json; working: string | null; sel: Sel | null; setSel: (s: Sel) => void; setDlg: (d: Dlg) => void }) {
  const [open, setOpen] = useState<Record<number, boolean>>({ 0: true });
  const formCodes = [...new Set((stage?.steps ?? []).flatMap(s => s.forms.map(f => f.code)))];
  const forms = useContents(formCodes, working);
  if (!stage || !content) return <Skeleton rows={4} />;
  const steps = (content['steps'] as Json[] | undefined) ?? [];
  return (
    <div className="stack">
      <Pick id="pg-card-title" on={sel?.kind === 'card' && sel.card === stage.card} onPick={() => setSel({ kind: 'card', card: stage.card })}><h1>{locAny(content['title'] as Text)}</h1></Pick>
      <p className="small muted">{t('pg.cardLead')}</p>
      {steps.map((st, i) => {
        const ms = stage.steps[i];
        const block = (st['block'] as string | undefined) ?? null;
        const codes = ms?.forms.map(f => f.code) ?? ((st['forms'] as string[] | undefined) ?? []);
        const isOpen = !!open[i];
        const on = sel?.kind === 'step' && sel.card === stage.card && sel.i === i;
        return (
          <section key={i} className="step" data-state={isOpen ? 'open' : 'done'} data-pg-step={i}>
            <div className="row pg-step-head">
              <button type="button" className="btn btn--text btn--icon" aria-label={t(isOpen ? 'pg.collapse' : 'pg.expand')} aria-expanded={isOpen} onClick={() => setOpen({ ...open, [i]: !isOpen })}><Icon name={isOpen ? 'down' : 'right'} sm /></button>
              <Pick on={on} onPick={() => { setSel({ kind: 'step', card: stage.card, i }); setOpen({ ...open, [i]: true }); }} className="grow">
                <span className="row"><span className="step__num">{i + 1}</span><span className="step__title">{locAny(st['title'] as Text)}</span>
                  {block && BLOCKS.has(block) && <Tag icon="lock">{t('pg.systemBlock')}</Tag>}{st['readonly'] ? <Tag>{t('pg.readonly')}</Tag> : null}</span>
              </Pick>
            </div>
            {isOpen && (
              <div className="step__body">
                {block && BLOCKS.has(block) && !codes.length && <div className="pg-placeholder"><Icon name="lock" /><span>{t('pg.blockText')}</span></div>}
                {codes.map(fc => <FormPreview key={fc} code={fc} form={forms[fc] as FormDesc | undefined} card={stage.card} step={i} sel={sel} setSel={setSel} setDlg={setDlg} />)}
                {!block && !st['select'] && <button type="button" className="pg-add" data-pg-add-form={i} onClick={() => setDlg({ kind: 'form', card: stage.card, step: i })}><Icon name="plus" sm />{t('pg.addForm')}</button>}
                {Boolean(st['select']) && <p className="small muted">{t('pg.selectStep')}</p>}
              </div>)}
          </section>);
      })}
      <button type="button" className="pg-add pg-add--big" id="pg-add-step" onClick={() => setDlg({ kind: 'step', card: stage.card })}><Icon name="plus" sm />{t('pg.addStep')}</button>
    </div>
  );
}

function FormPreview({ code, form, card, step, sel, setSel, setDlg }: { code: string; form?: FormDesc; card: string; step: number; sel: Sel | null; setSel: (s: Sel) => void; setDlg: (d: Dlg) => void }) {
  const [all, setAll] = useState(false);
  if (!form) return <Skeleton rows={2} />;
  const fields = form.fields.filter(f => !f.retired);
  const big = fields.length > 40;
  const shown = big && !all ? fields.slice(0, 25) : fields;
  return (
    <div className="pg-form stack stack--tight" data-pg-form={code}>
      <Pick on={sel?.kind === 'form' && sel.form === code} onPick={() => setSel({ kind: 'form', card, step, form: code })}>
        <p className="label-caps pg-form__title"><Icon name="list" sm />{locAny(form.title)}</p>
      </Pick>
      {shown.map(f => {
        const idx = form.fields.indexOf(f);
        return (
          <Pick key={f.code} on={sel?.kind === 'field' && sel.form === code && sel.code === f.code} onPick={() => setSel({ kind: 'field', form: code, code: f.code })} className={f.show_if ? 'pg-field pg-field--cond' : 'pg-field'}>
            <FieldLook f={f} />
            {f.show_if && <span className="small muted pg-cond-text" data-cond-of={f.code}>↳ {t('cond.shownIf', { text: condText(f.show_if, [...fieldSources(form.fields), ...patientSources()]) })}</span>}
            <span className="pg-field__add" role="presentation" onClick={e => { e.stopPropagation(); setDlg({ kind: 'field', form: code, after: idx, name: locAny(f.label) }); }} title={t('pg.addFieldHere')}><Icon name="plus" sm /></span>
          </Pick>);
      })}
      {big && <Btn level="text" onClick={() => setAll(!all)}>{all ? t('pg.fewer') : t('pg.more', { n: fields.length - 25 })}</Btn>}
      <button type="button" className="pg-add" data-pg-add-field={code} onClick={() => setDlg({ kind: 'field', form: code, after: form.fields.length - 1 })}><Icon name="plus" sm />{t('pg.addField')}</button>
    </div>
  );
}

/** Savolning ish joyidagi koʻrinishi (faqat koʻrish uchun). */
function FieldLook({ f }: { f: FieldDesc }) {
  const label = locAny(f.label);
  if (f.type === 'section') return <h3>{label}</h3>;
  if (f.type === 'note') return <p className="small muted">{label}</p>;
  const opts: Option[] = f.type === 'yesno' ? [{ code: 'yes', label: { uz: t('common.yes') } }, { code: 'no', label: { uz: t('common.no') } }] : (f.options ?? []);
  return (
    <span className="qa pg-qa">
      <span>{label}{f.required ? <span className="pg-req" aria-label={t('pg.required')}> *</span> : null}{f.hint && <span className="field__hint">{locAny(f.hint)}</span>}</span>
      {f.type === 'number' ? <span className="pg-input">{f.unit ?? ''}</span>
        : f.type === 'text' || f.type === 'date' ? <span className="pg-input pg-input--wide" />
        : f.type === 'calc' ? <span className="small muted">{t('pg.calc')}</span>
        : <span className="pg-opts">{opts.slice(0, 8).map(o => <span key={o.code} className="pg-opt">{locAny(o.label)}</span>)}{opts.length > 8 && <span className="small muted">+{opts.length - 8}</span>}</span>}
    </span>
  );
}

/* ───────── Oʻng panel: tanlangan narsani tahrirlash ───────── */

type PanelProps = {
  sel: Sel | null; setSel: (s: Sel | null) => void; setView: (v: View) => void; run: (code: string, fn: (c: Json) => void, create?: Json) => Promise<unknown>; busy: boolean;
  role: MapRole; sections: { code: string; title?: Text; hint?: Text; group?: string }[]; wpCode: string; allSections: Map<string, Text | undefined>;
  cards: MapStage[]; contents: Record<string, Json | undefined>; working: string | null; forms: RoleMapData['forms'];
};

function EditPanel(p: PanelProps) {
  const { sel } = p;
  if (!sel) return <div className="stack stack--tight" id="pg-edit-empty"><p className="strong">{t('pg.edit')}</p><p className="muted">{t('pg.edit.lead')}</p></div>;
  switch (sel.kind) {
    case 'section': return <SectionEdit key={`s${sel.i}${p.wpCode}`} {...p} i={sel.i} />;
    case 'newSection': return <NewSection {...p} />;
    case 'card': return <CardEdit key={sel.card} {...p} card={sel.card} />;
    case 'step': return <StepEdit key={`${sel.card}${sel.i}`} {...p} card={sel.card} i={sel.i} />;
    case 'newStep': return <NewStep key={`${sel.card}${sel.at}`} {...p} card={sel.card} at={sel.at} />;
    case 'form': return <FormEdit key={`${sel.form}${sel.step}`} {...p} card={sel.card} step={sel.step} form={sel.form} />;
    case 'newForm': return <NewForm key={`${sel.card}${sel.step}${sel.mode}`} {...p} card={sel.card} step={sel.step} start={sel.mode} />;
    case 'field': return <FieldEdit key={`${sel.form}:${sel.code}`} {...p} form={sel.form} code={sel.code} />;
    case 'newField': return <NewField key={`${sel.form}:${sel.after}:${sel.type}`} {...p} form={sel.form} after={sel.after} type={sel.type} />;
  }
}

function Head({ kind, title }: { kind: Key; title: string }) {
  return <div className="stack stack--tight"><span className="label-caps">{t(kind)}</span><h2>{title || '—'}</h2></div>;
}

export function Texts({ id, label, value, onChange }: { id: string; label: string; value?: Text; onChange: (v: Text) => void }) {
  const v = value ?? {};
  return (
    <div className="stack stack--tight" data-texts={id}>
      <Field id={`${id}-uz`} label={`${label} (${t('pg.lang.uz')})`} value={v.uz ?? ''} onChange={x => onChange({ ...v, uz: x })} />
      <Field id={`${id}-ru`} label={`${label} (${t('pg.lang.ru')})`} value={v.ru ?? ''} onChange={x => onChange({ ...v, ru: x })} />
    </div>
  );
}

function Actions({ save, dirty, busy, extra }: { save: () => void; dirty: boolean; busy: boolean; extra?: ReactNode }) {
  return (
    <div className="row">
      <Btn level="primary" id="pg-save" icon="check" busy={busy} why={dirty ? [] : [t('pg.nothing')]} whyLead={t('common.because')} onClick={save}>{t('pg.save')}</Btn>
      {extra}
    </div>
  );
}

function Move({ up, down, remove, removeLabel }: { up?: () => void; down?: () => void; remove?: () => void; removeLabel?: string }) {
  return (
    <div className="row pg-move">
      {up && <Btn level="text" id="pg-up" onClick={up}>{t('pg.up')}</Btn>}
      {down && <Btn level="text" id="pg-down" onClick={down}>{t('pg.down')}</Btn>}
      {remove && <Btn level="text" id="pg-remove" icon="close" onClick={remove}>{removeLabel ?? t('pg.remove')}</Btn>}
    </div>
  );
}

const swap = <T,>(a: T[], i: number, j: number) => { if (j >= 0 && j < a.length) [a[i], a[j]] = [a[j]!, a[i]!]; };
const empty = (x?: Text) => !(x?.uz ?? '').trim();

function SectionEdit({ i, sections, wpCode, run, busy, setSel, setView, role }: PanelProps & { i: number }) {
  const s = sections[i];
  const [title, setTitle] = useState<Text>(s?.title ?? {});
  const [hint, setHint] = useState<Text>(s?.hint ?? {});
  const [group, setGroup] = useState(s?.group ?? '');
  if (!s) return null;
  const dirty = JSON.stringify([title, hint, group]) !== JSON.stringify([s.title ?? {}, s.hint ?? {}, s.group ?? '']);
  const save = () => void run(wpCode, c => { const x = (c['sections'] as Json[])[i]!; x['title'] = title; if (empty(hint)) delete x['hint']; else x['hint'] = hint; if (group) x['group'] = group; else delete x['group']; });
  const move = (d: number) => void run(wpCode, c => swap(c['sections'] as Json[], i, i + d)).then(() => { setSel({ kind: 'section', i: i + d }); setView({ kind: 'section', i: i + d }); });
  return (
    <div className="stack" data-pg-edit="section">
      <Head kind={'pg.k.section'} title={loc(s.title)} />
      <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <Texts id="pg-hint" label={t('pg.f.hint')} value={hint} onChange={setHint} />
      {role.code === 'role.platform_admin' || role.code === 'role.methodist' ? <Select id="pg-group" label={t('pg.f.group')} value={group} onChange={setGroup} options={GROUPS.map(g => ({ v: g.v, l: t(g.l) }))} /> : null}
      <Actions save={save} dirty={dirty && !empty(title)} busy={busy} />
      <Move up={i > 0 ? () => move(-1) : undefined} down={i < sections.length - 1 ? () => move(1) : undefined}
        remove={() => void run(wpCode, c => { (c['sections'] as Json[]).splice(i, 1); }).then(() => { setSel(null); setView({ kind: 'section', i: 0 }); })} removeLabel={t('pg.removeSection')} />
    </div>
  );
}

function NewSection({ sections, wpCode, allSections, run, busy, setSel, setView }: PanelProps) {
  const [code, setCode] = useState('');
  const [title, setTitle] = useState<Text>({});
  const free = [...allSections.entries()].filter(([c]) => !sections.some(s => s.code === c));
  const pick = (c: string) => { setCode(c); setTitle(allSections.get(c) ?? {}); };
  return (
    <div className="stack" data-pg-edit="newSection">
      <Head kind={'pg.k.newSection'} title={t('pg.addSection')} />
      <Select id="pg-new-section" label={t('pg.f.page')} value={code} onChange={pick} options={[{ v: '', l: '—' }, ...free.map(([c, tt]) => ({ v: c, l: loc(tt) || c }))]} />
      <p className="small muted">{t('pg.newSectionLead')}</p>
      {code && <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />}
      <Actions dirty={!!code && !empty(title)} busy={busy} save={() => void run(wpCode, c => { (c['sections'] as Json[]).push({ code, title }); }).then(() => { setSel({ kind: 'section', i: sections.length }); setView({ kind: 'section', i: sections.length }); })} />
    </div>
  );
}

function CardEdit({ card, contents, run, busy }: PanelProps & { card: string }) {
  const c = contents[card];
  const [title, setTitle] = useState<Text>((c?.['title'] as Text | undefined) ?? {});
  if (!c) return <Skeleton rows={2} />;
  return (
    <div className="stack" data-pg-edit="card">
      <Head kind={'pg.k.card'} title={locAny(c['title'] as Text)} />
      <p className="small muted">{t('pg.cardEditLead')}</p>
      <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <Actions dirty={JSON.stringify(title) !== JSON.stringify(c['title']) && !empty(title)} busy={busy} save={() => void run(card, x => { x['title'] = title; })} />
    </div>
  );
}

function StepEdit({ card, i, contents, run, busy, setSel }: PanelProps & { card: string; i: number }) {
  const steps = (contents[card]?.['steps'] as Json[] | undefined) ?? [];
  const st = steps[i];
  const [title, setTitle] = useState<Text>((st?.['title'] as Text | undefined) ?? {});
  if (!st) return null;
  const block = st['block'] as string | undefined;
  const move = (d: number) => void run(card, c => swap(c['steps'] as Json[], i, i + d)).then(() => setSel({ kind: 'step', card, i: i + d }));
  return (
    <div className="stack" data-pg-edit="step">
      <Head kind={'pg.k.step'} title={locAny(st['title'] as Text)} />
      {block && BLOCKS.has(block) && <Note kind="info" title={t('pg.systemBlock')} text={t('pg.blockText')} />}
      <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <Actions dirty={JSON.stringify(title) !== JSON.stringify(st['title']) && !empty(title)} busy={busy} save={() => void run(card, c => { (c['steps'] as Json[])[i]!['title'] = title; })} />
      <Move up={i > 0 ? () => move(-1) : undefined} down={i < steps.length - 1 ? () => move(1) : undefined}
        remove={() => void run(card, c => { (c['steps'] as Json[]).splice(i, 1); }).then(() => setSel(null))} removeLabel={t('pg.removeStep')} />
    </div>
  );
}

function NewStep({ card, contents, run, busy, setSel, at: given }: PanelProps & { card: string; at?: number }) {
  const steps = (contents[card]?.['steps'] as Json[] | undefined) ?? [];
  const [title, setTitle] = useState<Text>({});
  const [pos, setPos] = useState(String(given ?? (steps.findIndex(s => s['block'] === 'sign') >= 0 ? steps.findIndex(s => s['block'] === 'sign') : steps.length)));
  return (
    <div className="stack" data-pg-edit="newStep">
      <Head kind={'pg.k.newStep'} title={t('pg.addStep')} />
      <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <Select id="pg-pos" label={t('pg.f.position')} value={pos} onChange={setPos} options={[...steps.map((s, k) => ({ v: String(k), l: t('pg.before', { name: locAny(s['title'] as Text) }) })), { v: String(steps.length), l: t('pg.atEnd') }]} />
      <p className="small muted">{t('pg.newStepLead')}</p>
      <Actions dirty={!empty(title)} busy={busy} save={() => {
        const code = makeCode(title.uz ?? '', steps.map(s => String(s['code'] ?? '')));
        const at = Number(pos);
        void run(card, c => { (c['steps'] as Json[]).splice(at, 0, { code, title, forms: [] }); }).then(() => setSel({ kind: 'step', card, i: at }));
      }} />
    </div>
  );
}

function FormEdit({ card, step, form, contents, cards, run, busy, setSel, working }: PanelProps & { card: string; step: number; form: string }) {
  const f = useContents([form], working)[form];
  const [title, setTitle] = useState<Text>((f?.['title'] as Text | undefined) ?? {});
  const st = ((contents[card]?.['steps'] as Json[] | undefined) ?? [])[step];
  if (!f) return <Skeleton rows={2} />;
  const also = cards.flatMap(c => c.steps.filter(s => s.forms.some(x => x.code === form)).map(s => `${loc(c.title)} → ${loc(s.title)}`));
  const inList = ((st?.['forms'] as string[] | undefined) ?? []).includes(form);
  return (
    <div className="stack" data-pg-edit="form">
      <Head kind={'pg.k.form'} title={locAny(f['title'] as Text)} />
      {also.length > 1 && <Note kind="warn" title={t('pg.formShared')} text={also.join('; ')} />}
      <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <Actions dirty={JSON.stringify(title) !== JSON.stringify(f['title']) && !empty(title)} busy={busy} save={() => void run(form, x => { x['title'] = title; })} />
      {inList && <Move remove={() => void run(card, c => { const s = (c['steps'] as Json[])[step]!; s['forms'] = ((s['forms'] as string[]) ?? []).filter(x => x !== form); }).then(() => setSel(null))} removeLabel={t('pg.removeForm')} />}
    </div>
  );
}

function NewForm({ card, step, forms, contents, run, busy, setSel, role, start }: PanelProps & { card: string; step: number; start?: 'existing' | 'new' }) {
  const st = ((contents[card]?.['steps'] as Json[] | undefined) ?? [])[step];
  const have = (st?.['forms'] as string[] | undefined) ?? [];
  const [mode, setMode] = useState<'existing' | 'new'>(start ?? 'existing');
  const [pick, setPick] = useState('');
  const [title, setTitle] = useState<Text>({});
  const addTo = (code: string) => run(card, c => { const s = (c['steps'] as Json[])[step]!; s['forms'] = [...((s['forms'] as string[] | undefined) ?? []), code]; });
  return (
    <div className="stack" data-pg-edit="newForm">
      <Head kind={'pg.k.newForm'} title={t('pg.addForm')} />
      <div className="row">
        <Btn level={mode === 'existing' ? 'primary' : 'secondary'} id="pg-form-existing" onClick={() => setMode('existing')}>{t('pg.formExisting')}</Btn>
        <Btn level={mode === 'new' ? 'primary' : 'secondary'} id="pg-form-new" onClick={() => setMode('new')}>{t('pg.formNew')}</Btn>
      </div>
      {mode === 'existing' ? <>
        <Select id="pg-form-pick" label={t('pg.f.form')} value={pick} onChange={setPick} options={[{ v: '', l: '—' }, ...forms.filter(f => !have.includes(f.code)).sort((a, b) => locAny(a.title).localeCompare(locAny(b.title))).map(f => ({ v: f.code, l: `${locAny(f.title)} (${t('pg.nFields', { n: f.fields })})` }))]} />
        <Actions dirty={!!pick} busy={busy} save={() => void addTo(pick).then(() => setSel({ kind: 'form', card, step, form: pick }))} />
      </> : <>
        <Texts id="pg-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
        <p className="small muted">{t('pg.newFormLead')}</p>
        <Actions dirty={!empty(title)} busy={busy} save={() => {
          const code = `form.${role.code.replace('role.', '')}.${makeCode(title.uz ?? '', forms.map(f => f.code.split('.').pop() ?? ''))}`;
          const content: Json = { code, version: 1, title, basis: { state: 'institution_decision', note: t('pg.basisNote') }, fields: [{ code: 'q1', type: 'text', label: { uz: t('pg.firstQuestion'), ru: '' } }] };
          void run(code, () => undefined, content).then(() => addTo(code)).then(() => setSel({ kind: 'field', form: code, code: 'q1' }));
        }} />
      </>}
    </div>
  );
}

function OptionsEdit({ value, onChange }: { value: Option[]; onChange: (v: Option[]) => void }) {
  const set = (i: number, o: Option) => onChange(value.map((x, k) => (k === i ? o : x)));
  return (
    <div className="stack stack--tight" data-pg-options>
      <p className="label-caps">{t('pg.f.options')}</p>
      {value.map((o, i) => (
        <div key={o.code} className="pg-option" data-option={o.code}>
          <Field id={`pg-opt-${i}-uz`} label={`${i + 1}. ${t('pg.lang.uz')}`} value={o.label.uz ?? ''} onChange={x => set(i, { ...o, label: { ...o.label, uz: x } })} />
          <Field id={`pg-opt-${i}-ru`} label={t('pg.lang.ru')} value={o.label.ru ?? ''} onChange={x => set(i, { ...o, label: { ...o.label, ru: x } })} />
          <div className="row">
            <Select id={`pg-opt-${i}-level`} label={t('pg.f.level')} value={o.level ?? ''} onChange={x => set(i, { ...o, level: (x || undefined) as Option['level'] })}
              options={[{ v: '', l: t('pg.level.none') }, { v: 'warn', l: t('pg.level.warn') }, { v: 'danger', l: t('pg.level.danger') }]} />
            {i > 0 && <Btn level="text" onClick={() => { const a = [...value]; swap(a, i, i - 1); onChange(a); }}>{t('pg.up')}</Btn>}
            <Btn level="text" icon="close" id={`pg-opt-${i}-remove`} onClick={() => onChange(value.filter((_, k) => k !== i))}>{t('pg.remove')}</Btn>
          </div>
        </div>))}
      <div className="row"><Btn level="secondary" icon="plus" id="pg-opt-add" onClick={() => onChange([...value, { code: makeCode(`v${value.length + 1}`, value.map(o => o.code)), label: { uz: '', ru: '' } }])}>{t('pg.addOption')}</Btn></div>
    </div>
  );
}

function FieldForm({ f, set, others }: { f: FieldDesc; set: (f: FieldDesc) => void; others: FieldDesc[] }) {
  return (
    <>
      <Texts id="pg-label" label={t('pg.f.label')} value={f.label} onChange={v => set({ ...f, label: v })} />
      <Select id="pg-type" label={t('pg.f.type')} value={f.type} onChange={v => set({ ...f, type: v as FieldType, options: v === 'choice' || v === 'multi' ? (f.options?.length ? f.options : [{ code: 'v1', label: { uz: '', ru: '' } }]) : f.options })}
        options={[...TYPES.map(x => ({ v: x.v, l: t(x.l) })), ...(TYPES.some(x => x.v === f.type) ? [] : [{ v: f.type, l: f.type }])]} />
      {f.type !== 'section' && f.type !== 'note' && (
        <label className="row" htmlFor="pg-required"><input type="checkbox" id="pg-required" checked={!!f.required} onChange={e => set({ ...f, required: e.target.checked || undefined })} /><span>{t('pg.f.required')}</span></label>)}
      {f.type === 'number' && <div className="row">
        <Field id="pg-unit" label={t('pg.f.unit')} value={f.unit ?? ''} onChange={v => set({ ...f, unit: v || undefined })} />
        <Field id="pg-min" label={t('pg.f.min')} value={f.min === undefined ? '' : String(f.min)} inputMode="decimal" pattern={/^-?\d*[.,]?\d*$/} onChange={v => set({ ...f, min: v === '' ? undefined : Number(v.replace(',', '.')) })} />
        <Field id="pg-max" label={t('pg.f.max')} value={f.max === undefined ? '' : String(f.max)} inputMode="decimal" pattern={/^-?\d*[.,]?\d*$/} onChange={v => set({ ...f, max: v === '' ? undefined : Number(v.replace(',', '.')) })} />
      </div>}
      {(f.type === 'choice' || f.type === 'multi') && <OptionsEdit value={f.options ?? []} onChange={v => set({ ...f, options: v })} />}
      {f.type !== 'section' && <Texts id="pg-fhint" label={t('pg.f.hint')} value={f.hint} onChange={v => set({ ...f, hint: empty(v) ? undefined : v })} />}
      <CondEdit value={f.show_if} sources={[...fieldSources(others), ...patientSources()]} onChange={c => set({ ...f, show_if: c })} />
    </>
  );
}

const cleanField = (f: FieldDesc): FieldDesc => {
  const x = JSON.parse(JSON.stringify(f)) as FieldDesc;
  if (x.type !== 'choice' && x.type !== 'multi') delete x.options;
  if (x.type !== 'number') { delete x.unit; delete x.min; delete x.max; }
  if (x.options) x.options = x.options.filter(o => (o.label.uz ?? '').trim());
  if (!x.show_if) delete x.show_if;
  return x;
};

function FieldEdit({ form, code, working, run, busy, setSel }: PanelProps & { form: string; code: string }) {
  const content = useContents([form], working)[form] as FormDesc | undefined;
  const orig = content?.fields.find(x => x.code === code);
  const [f, setF] = useState<FieldDesc | undefined>(orig ? clone(orig) : undefined);
  if (!content || !orig) return <Skeleton rows={3} />;
  const cur = f ?? clone(orig);
  const i = content.fields.findIndex(x => x.code === code);
  const live = content.fields.filter(x => !x.retired);
  const li = live.findIndex(x => x.code === code);
  const usedBy = content.fields.filter(x => x.code !== code && JSON.stringify(x.show_if ?? '').includes(`"${code}"`)).map(x => locAny(x.label));
  const move = (d: number) => {
    const target = live[li + d];
    if (!target) return;
    void run(form, c => { const a = c['fields'] as Json[]; swap(a, i, a.findIndex(x => x['code'] === target.code)); });
  };
  return (
    <div className="stack" data-pg-edit="field">
      <Head kind={'pg.k.field'} title={locAny(orig.label)} />
      <p className="small muted">{t('pg.inForm', { form: locAny(content.title) })}</p>
      <FieldForm f={cur} set={setF} others={content.fields.filter(x => x.code !== code)} />
      <Actions dirty={JSON.stringify(cleanField(cur)) !== JSON.stringify(orig) && !empty(cur.label)} busy={busy} save={() => void run(form, c => { (c['fields'] as Json[])[i] = cleanField(cur) as unknown as Json; })} />
      <Move up={li > 0 ? () => move(-1) : undefined} down={li < live.length - 1 ? () => move(1) : undefined}
        remove={() => void run(form, c => { (c['fields'] as Json[])[i]!['retired'] = true; }).then(() => setSel(null))} removeLabel={t('pg.removeField')} />
      {usedBy.length > 0 && <p className="small muted">{t('pg.usedBy', { list: usedBy.slice(0, 5).join(', ') })}</p>}
      <p className="small muted">{t('pg.retiredNote')}</p>
    </div>
  );
}

function NewField({ form, after, working, run, busy, setSel, type }: PanelProps & { form: string; after: number; type?: FieldType }) {
  const content = useContents([form], working)[form] as FormDesc | undefined;
  const [f, setF] = useState<FieldDesc>({ code: '', type: type ?? 'yesno', label: { uz: '', ru: '' }, ...(type === 'choice' || type === 'multi' ? { options: [{ code: 'v1', label: { uz: '', ru: '' } }, { code: 'v2', label: { uz: '', ru: '' } }] } : {}) });
  if (!content) return <Skeleton rows={3} />;
  const prev = content.fields[after];
  return (
    <div className="stack" data-pg-edit="newField">
      <Head kind={'pg.k.newField'} title={t('pg.addField')} />
      <p className="small muted">{prev ? t('pg.afterField', { name: locAny(prev.label) }) : t('pg.inForm', { form: locAny(content.title) })}</p>
      <FieldForm f={f} set={setF} others={content.fields} />
      <Actions dirty={!empty(f.label)} busy={busy} save={() => {
        const code = makeCode(f.label.uz ?? '', content.fields.map(x => x.code));
        void run(form, c => { (c['fields'] as Json[]).splice(after + 1, 0, cleanField({ ...f, code }) as unknown as Json); }).then(() => setSel({ kind: 'field', form, code }));
      }} />
    </div>
  );
}

/* ───────── «+» oynalari: bosqich, savolnoma, savol ───────── */

function Pickers({ dlg, setDlg, setSel, run, contents, forms }: { dlg: Dlg; setDlg: (d: Dlg) => void; setSel: (s: Sel | null) => void; run: PanelProps['run']; contents: Record<string, Json | undefined>; forms: RoleMapData['forms'] }) {
  const close = () => setDlg(null);
  const steps = dlg && dlg.kind !== 'field' ? ((contents[dlg.card]?.['steps'] as Json[] | undefined) ?? []) : [];
  return (
    <>
      <StepPicker open={dlg?.kind === 'step'} onClose={close} steps={steps} forms={forms}
        onName={at => { if (dlg?.kind !== 'step') return; setSel({ kind: 'newStep', card: dlg.card, at }); close(); }}
        onAdd={parts => {
          if (dlg?.kind !== 'step' || !parts.length) return;
          const card = dlg.card;
          // Bir nechta qism bir joyga tushsa — toʻplamdagi tartibida.
          const order = parts.map((p, k) => ({ p, k })).sort((a, b) => a.p[1] - b.p[1] || a.k - b.k);
          let first = Infinity;
          void run(card, c => { const a = c['steps'] as Json[]; order.forEach(({ p: [st, at] }, k) => { a.splice(at + k, 0, st); first = Math.min(first, at + k); }); })
            .then(() => setSel({ kind: 'step', card, i: first === Infinity ? 0 : first }));
          close();
        }} />
      <FormPicker open={dlg?.kind === 'form'} onClose={close} forms={forms}
        have={dlg?.kind === 'form' ? (((steps[dlg.step]?.['forms']) as string[] | undefined) ?? []) : []}
        onNew={() => { if (dlg?.kind !== 'form') return; setSel({ kind: 'newForm', card: dlg.card, step: dlg.step, mode: 'new' }); close(); }}
        onPick={code => {
          if (dlg?.kind !== 'form') return;
          const { card, step } = dlg;
          void run(card, c => { const s = (c['steps'] as Json[])[step]!; s['forms'] = [...((s['forms'] as string[] | undefined) ?? []), code]; }).then(() => setSel({ kind: 'form', card, step, form: code }));
          close();
        }} />
      <FieldPicker open={dlg?.kind === 'field'} onClose={close} after={dlg?.kind === 'field' ? dlg.name : undefined}
        onPick={type => { if (dlg?.kind !== 'field') return; setSel({ kind: 'newField', form: dlg.form, after: dlg.after, type }); close(); }} />
    </>
  );
}

/* ───────── Eʼlon: tekshiruv → izoh → eʼlon (yoki hammasini bekor qilish) ───────── */

export function PublishBar({ working, changes, openHistory }: { working: string | null; changes: number; openHistory: () => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState('');
  const check = useMutation({ mutationFn: () => post<CnReport>(`/api/constructor/packages/${working}/check`) });
  const publish = useMutation({ mutationFn: () => post(`/api/constructor/packages/${working}/publish`, { comment }), onSuccess: () => { setComment(''); setOpen(false); check.reset(); void qc.invalidateQueries(); } });
  const discard = useMutation({
    mutationFn: async () => { const p = await get<CnPackageFull>(`/api/constructor/packages/${working}`); for (const d of p.drafts) await del(`/api/constructor/packages/${working}/drafts/${encodeURIComponent(d.code)}`); },
    onSuccess: () => { setOpen(false); check.reset(); void qc.invalidateQueries({ queryKey: ['cn'] }); },
  });
  const report = check.data;
  const errors = report ? report.items.flatMap(i => i.errors).concat((report.scenarios ?? []).flatMap(s => s.errors)) : [];
  return (
    <section className="card stack stack--tight pg-bar" id="pg-bar" data-changes={changes}>
      <div className="row row--between">
        <span className="row">{changes ? <Status kind="warn">{t('pg.changes', { n: changes })}</Status> : <Status kind="ok">{t('pg.noChanges')}</Status>}
          <span className="small muted">{changes ? t('pg.changesLead') : t('pg.noChangesLead')}</span></span>
        <span className="row">
          <Btn level="text" icon="list" id="pg-history" onClick={openHistory}>{t('pg.history')}</Btn>
          {changes > 0 && <Btn level="secondary" icon="undo" id="pg-discard" busy={discard.isPending} onClick={() => discard.mutate()}>{t('pg.discard')}</Btn>}
          {changes > 0 && <Btn level="primary" icon="check" id="pg-publish-open" onClick={() => { setOpen(true); check.mutate(); }}>{t('pg.publish')}</Btn>}
        </span>
      </div>
      {open && changes > 0 && (
        <div className="stack stack--tight" id="pg-publish-panel">
          {check.isPending && <Skeleton rows={1} />}
          {check.isError && <Note kind="danger" title={errorText(check.error)} />}
          {report && (report.ok ? <Note kind="ok" title={t('pg.checkOk')} /> : <Note kind="danger" title={t('pg.checkFail')}>{errors.slice(0, 8).map((e, k) => <p key={k} className="small">{e}</p>)}</Note>)}
          {report?.ok && <>
            <Field id="pg-comment" label={t('pg.comment')} hint={t('pg.commentHint')} value={comment} onChange={setComment} />
            {publish.isError && <Note kind="danger" title={errorText(publish.error)} />}
            <div className="row"><Btn level="primary" id="pg-publish" icon="check" busy={publish.isPending} why={comment.trim() ? [] : [t('pg.comment')]} whyLead={t('common.because')} onClick={() => publish.mutate()}>{t('pg.publishNow')}</Btn>
              <Btn level="text" onClick={() => setOpen(false)}>{t('pg.cancel')}</Btn></div>
          </>}
        </div>)}
    </section>
  );
}
