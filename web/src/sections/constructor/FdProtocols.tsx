import { useEffect, useRef, useState } from 'react';
import { t, type Key } from '../../i18n';
import type { CnPackageFull } from '../../lib/constructor';
import { useQuery } from '@tanstack/react-query';
import { get } from '../../lib/api';
import { Icon } from '../../ui/Icon';
import { Btn, Field, Note, Select, Skeleton, Tag } from '../../ui/kit';
import { makeCode, PublishBar, Texts, useContents, useEdit } from './Pages';

/* Konstruktor — «Diagnostika bayonnomalari» (UTT, ExoKG, EKG, rentgen): buyurtmachi vositasining bayonnomalari tavsif sifatida
   (dict.fd.proto.*). Bu yerda oʻzgartiriladi: boʻlim nomlari, savollar, javob variantlari va xulosaga yoziladigan matn, oʻlchov birligi,
   ruxsat etilgan chegaralar, referens (kattalar yoki jinsga qarab), koʻrsatish sharti, majburiylik; yangi savol qoʻshiladi, keraksizi yashiriladi.
   Hisob-kitob, xulosani yigʻish, tavsiyalar va ziddiyatlar — vosita kodida: ular ishlatadigan maydonlarni yashirib boʻlmaydi.
   «Koʻrinishi» — vositaning oʻzi, qoralama tavsif bilan: shifokor nimani koʻrishini darhol tekshirish uchun. */

type Text = { ru?: string; uz?: string };
type Range = { min?: number; max?: number; lt?: number };
type Norm = null | 'builtin' | { adult?: Range; m?: Range; f?: Range };
type Opt = { v: string; label: Text; normal?: boolean; concl?: Text };
type FField = { id: string; type: 'num' | 'sel' | 'txt' | 'chk'; label: Text; unit?: Text; range?: [number, number]; req?: boolean; neutral?: boolean; manual?: boolean; lim?: boolean; wide?: boolean;
  adult_only?: boolean; show_if?: { id: string; v: string | string[] }; norm?: Norm; opts?: Opt[]; items?: { id: string; label: Text }[]; retired?: boolean; added?: boolean };
type Calc = { id: string; label: Text; unit?: string; norm?: Norm };
type Block = { title: Text; fields: FField[]; calcs?: Calc[] };
type Def = { code: string; title: Text; module: string; proto: string; code_uses: string[]; blocks: Block[] };
type Sel = { kind: 'block'; b: number } | { kind: 'field'; b: number; id: string } | { kind: 'newField'; b: number; after: number } | { kind: 'calc'; b: number; id: string };

const PROTOS: { code: string; mod: Key; name: Key }[] = [
  { code: 'echo', mod: 'fp.mod.echo', name: 'fp.p.echo' }, { code: 'ecg', mod: 'fp.mod.ecg', name: 'fp.p.ecg' }, { code: 'abdomen', mod: 'fp.mod.uzi', name: 'fp.p.abdomen' }, { code: 'liver', mod: 'fp.mod.uzi', name: 'fp.p.liver' },
  { code: 'thyroid', mod: 'fp.mod.uzi', name: 'fp.p.thyroid' }, { code: 'kidneys', mod: 'fp.mod.uzi', name: 'fp.p.kidneys' }, { code: 'chest', mod: 'fp.mod.xray', name: 'fp.p.chest' }, { code: 'bone', mod: 'fp.mod.xray', name: 'fp.p.bone' },
  { code: 'fluoro', mod: 'fp.mod.xray', name: 'fp.p.fluoro' }, { code: 'mammo', mod: 'fp.mod.xray', name: 'fp.p.mammo' }, { code: 'sinus', mod: 'fp.mod.xray', name: 'fp.p.sinus' }, { code: 'abdx', mod: 'fp.mod.xray', name: 'fp.p.abdx' },
];
const TYPE: Record<FField['type'], Key> = { num: 'fp.type.num', sel: 'fp.type.sel', txt: 'fp.type.txt', chk: 'fp.type.chk' };
const tx = (x?: Text) => x?.uz || x?.ru || '';
const nc = (n?: number) => (n == null ? '' : String(n).replace('.', ','));
const rangeText = (r?: Range | null) => (!r ? '' : r.min != null && r.max != null ? `${nc(r.min)}–${nc(r.max)}` : r.lt != null ? `< ${nc(r.lt)}` : r.max != null ? `≤ ${nc(r.max)}` : r.min != null ? `≥ ${nc(r.min)}` : '');
function normText(n?: Norm): string {
  if (!n) return '';
  if (n === 'builtin') return t('fp.norm.builtin');
  if (n.m || n.f) return `${t('fp.norm.m')} ${rangeText(n.m) || '—'}; ${t('fp.norm.f')} ${rangeText(n.f) || '—'}`;
  return rangeText(n.adult);
}
const swap = <T,>(a: T[], i: number, j: number) => { if (j >= 0 && j < a.length) [a[i], a[j]] = [a[j]!, a[i]!]; };

export function FdProtocols({ working, ensure, openHistory }: { working: string | null; ensure: () => Promise<string>; openHistory: () => void }) {
  const [proto, setProto] = useState('echo');
  const [sel, setSel] = useState<Sel | null>(null);
  const [open, setOpen] = useState<Record<number, boolean>>({ 0: true });
  const [preview, setPreview] = useState(false);
  const code = `dict.fd.proto.${proto}`;
  const def = useContents([code], working)[code] as unknown as Def | undefined;
  const pkg = useQuery({ queryKey: ['cn', 'pkg', working], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
  const changes = pkg.data?.state === 'draft' ? pkg.data.drafts.length : 0;
  const { run, busy, err } = useEdit(ensure);
  const edit = (fn: (d: Def) => void) => run(code, c => fn(c as unknown as Def));
  const pick = (p: string) => { setProto(p); setSel(null); setOpen({ 0: true }); setPreview(false); };
  return (
    <div className="stack" id="fd-protocols">
      <PublishBar working={working} changes={changes} openHistory={openHistory} />
      {err && <Note kind="danger" title={err} />}
      <p className="muted">{t('fp.lead')}</p>
      <div className="row" role="tablist" aria-label={t('cn.tab.fd')}>
        {PROTOS.map(p => <button key={p.code} type="button" className="chip" aria-pressed={proto === p.code} data-fp={p.code} onClick={() => pick(p.code)}>{t(p.mod)}: {t(p.name)}</button>)}
      </div>
      {!def ? <Skeleton rows={6} /> : (
        <div className="pg" data-fp-def={def.code}>
          <div className="stack">
            <div className="row row--between"><h2>{tx(def.title)}</h2>
              <Btn level="secondary" icon={preview ? 'close' : 'doc'} id="fp-preview" onClick={() => setPreview(!preview)}>{preview ? t('fp.previewClose') : t('fp.preview')}</Btn></div>
            {preview && <ToolPreview def={def} key={JSON.stringify(def).length + (pkg.dataUpdatedAt ?? 0)} />}
            {def.blocks.map((b, bi) => {
              const isOpen = !!open[bi];
              return (
                <section key={bi} className="step" data-state={isOpen ? 'open' : 'done'} data-fp-block={bi}>
                  <div className="row pg-step-head">
                    <button type="button" className="btn btn--text btn--icon" aria-label={t(isOpen ? 'pg.collapse' : 'pg.expand')} aria-expanded={isOpen} onClick={() => setOpen({ ...open, [bi]: !isOpen })}><Icon name={isOpen ? 'down' : 'right'} sm /></button>
                    <div role="button" tabIndex={0} className="pick grow" aria-pressed={sel?.kind === 'block' && sel.b === bi} onClick={() => { setSel({ kind: 'block', b: bi }); setOpen({ ...open, [bi]: true }); }} onKeyDown={e => { if (e.key === 'Enter') setSel({ kind: 'block', b: bi }); }}>
                      <span className="row"><span className="step__num">{bi + 1}</span><span className="step__title">{tx(b.title)}</span><span className="small muted">{t('fp.nFields', { n: b.fields.filter(f => !f.retired).length })}</span></span>
                    </div>
                  </div>
                  {isOpen && (
                    <div className="step__body">
                      {b.fields.map((f, fi) => (
                        <div key={f.id} role="button" tabIndex={0} className={`pick pg-field${f.show_if ? ' pg-field--cond' : ''}${f.retired ? ' fp-retired' : ''}`} aria-pressed={sel?.kind === 'field' && sel.b === bi && sel.id === f.id} data-fp-field={f.id}
                          onClick={() => setSel({ kind: 'field', b: bi, id: f.id })} onKeyDown={e => { if (e.key === 'Enter') setSel({ kind: 'field', b: bi, id: f.id }); }}>
                          <FieldLook f={f} uses={def.code_uses.includes(f.id)} />
                          {f.show_if && <span className="small muted pg-cond-text">↳ {t('fp.shownIf', { q: tx(b.fields.find(x => x.id === f.show_if!.id)?.label ?? def.blocks.flatMap(x => x.fields).find(x => x.id === f.show_if!.id)?.label) || f.show_if.id })}</span>}
                          <span className="pg-field__add" role="presentation" title={t('pg.addFieldHere')} onClick={e => { e.stopPropagation(); setSel({ kind: 'newField', b: bi, after: fi }); }}><Icon name="plus" sm /></span>
                        </div>))}
                      {(b.calcs ?? []).map(k => (
                        <div key={k.id} role="button" tabIndex={0} className="pick pg-field" aria-pressed={sel?.kind === 'calc' && sel.id === k.id} data-fp-calc={k.id} onClick={() => setSel({ kind: 'calc', b: bi, id: k.id })} onKeyDown={e => { if (e.key === 'Enter') setSel({ kind: 'calc', b: bi, id: k.id }); }}>
                          <span className="pg-qa"><span><Icon name="scale" sm /> {tx(k.label)}</span><span className="small muted">{t('pg.calc')}{k.unit ? `, ${k.unit}` : ''}{k.norm ? ` · ${t('fp.ref')} ${normText(k.norm)}` : ''}</span></span>
                        </div>))}
                      <button type="button" className="pg-add" data-fp-add={bi} onClick={() => setSel({ kind: 'newField', b: bi, after: b.fields.length - 1 })}><Icon name="plus" sm />{t('pg.addField')}</button>
                    </div>)}
                </section>);
            })}
          </div>
          <aside className="pg-edit card stack" id="fp-edit" aria-label={t('pg.edit')}>
            {!sel ? <div className="stack stack--tight"><p className="strong">{t('pg.edit')}</p><p className="muted">{t('fp.pick')}</p></div>
              : sel.kind === 'block' ? <BlockEdit key={`b${sel.b}${proto}`} def={def} b={sel.b} edit={edit} busy={busy} />
              : sel.kind === 'calc' ? <CalcEdit key={`c${sel.id}${proto}`} def={def} b={sel.b} id={sel.id} edit={edit} busy={busy} />
              : sel.kind === 'field' ? <FieldEdit key={`f${sel.id}${proto}${JSON.stringify(def.blocks[sel.b]?.fields.find(f => f.id === sel.id) ?? {}).length}`} def={def} b={sel.b} id={sel.id} edit={edit} busy={busy} onGone={() => setSel(null)} />
              : <FieldEdit key={`n${sel.b}${sel.after}${proto}`} def={def} b={sel.b} after={sel.after} edit={edit} busy={busy} onGone={id => setSel({ kind: 'field', b: sel.b, id })} />}
          </aside>
        </div>)}
    </div>
  );
}

/** Savolning vositadagi koʻrinishi (faqat koʻrish uchun) + belgilar: majburiy, referens, hisobda ishlatiladi, yashirilgan. */
function FieldLook({ f, uses }: { f: FField; uses: boolean }) {
  return (
    <span className="stack stack--tight">
      <span className="pg-qa">
        <span>{tx(f.label)}{f.req ? <span className="pg-req" aria-label={t('pg.required')}> *</span> : null}</span>
        {f.type === 'num' ? <span className="pg-input">{tx(f.unit)}</span>
          : f.type === 'txt' ? <span className="pg-input pg-input--wide" />
          : <span className="pg-opts">{(f.type === 'chk' ? (f.items ?? []).map(i => ({ v: i.id, label: i.label, normal: true })) : (f.opts ?? [])).slice(0, 6).map(o => <span key={o.v} className={`pg-opt${o.normal ? '' : ' fp-opt--ab'}`}>{tx(o.label)}</span>)}
              {(f.opts ?? f.items ?? []).length > 6 && <span className="small muted">+{(f.opts ?? f.items ?? []).length - 6}</span>}</span>}
      </span>
      <span className="row">
        {f.norm && <Tag kind="info">{t('fp.ref')} {normText(f.norm)}</Tag>}
        {uses && <Tag icon="lock">{t('fp.inCode')}</Tag>}
        {f.retired && <Tag kind="warn">{t('fp.hidden')}</Tag>}
        {f.added && <Tag kind="ok">{t('fp.added')}</Tag>}
      </span>
    </span>
  );
}

type EditProps = { def: Def; b: number; edit: (fn: (d: Def) => void) => Promise<unknown>; busy: boolean };

function BlockEdit({ def, b, edit, busy }: EditProps) {
  const [title, setTitle] = useState<Text>(def.blocks[b]?.title ?? {});
  return (
    <div className="stack" data-fp-edit="block">
      <div className="stack stack--tight"><span className="label-caps">{t('fp.k.block')}</span><h2>{tx(def.blocks[b]?.title)}</h2></div>
      <Texts id="fp-title" label={t('pg.f.title')} value={title} onChange={setTitle} />
      <div className="row"><Btn level="primary" icon="check" id="fp-save" busy={busy} why={(title.uz ?? '').trim() ? [] : [t('pg.nothing')]} whyLead={t('common.because')} onClick={() => void edit(d => { d.blocks[b]!.title = title; })}>{t('pg.save')}</Btn></div>
    </div>
  );
}

/** Referens muharriri: yoʻq / kattalar uchun / jinsga qarab; «builtin» — yoshga bogʻliq meʼyor kodda, oʻzgartirilmaydi. */
function R({ id, r, set }: { id: string; r?: Range; set: (r: Range) => void }) {
  // Matn holida saqlanadi: «36,» kabi oraliq kiritish yoʻqolmasin.
  const [lo, setLo] = useState(nc(r?.min)), [hi, setHi] = useState(nc(r?.max ?? r?.lt));
  const num = (v: string) => (v === '' || v.endsWith(',') || v.endsWith('.') ? undefined : Number(v.replace(',', '.')));
  return (
    <div className="row">
      <Field id={`${id}-min`} label={t('fp.min')} value={lo} inputMode="decimal" pattern={/^\d*[.,]?\d*$/} onChange={v => { setLo(v); set({ ...r, min: num(v) }); }} />
      <Field id={`${id}-max`} label={t('fp.max')} value={hi} inputMode="decimal" pattern={/^\d*[.,]?\d*$/} onChange={v => { setHi(v); const x = { ...r }; delete x.lt; set({ ...x, max: num(v) }); }} />
    </div>);
}

function NormEdit({ value, onChange }: { value?: Norm; onChange: (n: Norm) => void }) {
  if (value === 'builtin') return <Note kind="info" title={t('fp.norm.builtin')} text={t('fp.norm.builtinText')} />;
  const mode = !value ? 'none' : value.m || value.f ? 'sex' : 'adult';
  return (
    <fieldset className="stack stack--tight pg-condset" id="fp-norm">
      <legend className="label-caps">{t('fp.ref')}</legend>
      <Select id="fp-norm-mode" label={t('fp.norm.mode')} value={mode} onChange={m => onChange(m === 'none' ? null : m === 'adult' ? { adult: (value ? value.adult ?? value.m : undefined) ?? {} } : { m: (value ? value.m ?? value.adult : undefined) ?? {}, f: (value ? value.f ?? value.adult : undefined) ?? {} })}
        options={[{ v: 'none', l: t('fp.norm.none') }, { v: 'adult', l: t('fp.norm.adult') }, { v: 'sex', l: t('fp.norm.sex') }]} />
      {mode === 'adult' && value && <R id="fp-norm-a" r={value.adult} set={r => onChange({ adult: r })} />}
      {mode === 'sex' && value && <>
        <p className="small strong">{t('fp.norm.m')}</p><R id="fp-norm-m" r={value.m} set={r => onChange({ ...value, m: r })} />
        <p className="small strong">{t('fp.norm.f')}</p><R id="fp-norm-f" r={value.f} set={r => onChange({ ...value, f: r })} />
      </>}
      <p className="small muted">{t('fp.norm.lead')}</p>
    </fieldset>
  );
}

function CalcEdit({ def, b, id, edit, busy }: EditProps & { id: string }) {
  const k = def.blocks[b]?.calcs?.find(x => x.id === id);
  const [label, setLabel] = useState<Text>(k?.label ?? {});
  const [norm, setNorm] = useState<Norm>(k?.norm ?? null);
  if (!k) return null;
  return (
    <div className="stack" data-fp-edit="calc">
      <div className="stack stack--tight"><span className="label-caps">{t('fp.k.calc')}</span><h2>{tx(k.label)}</h2></div>
      <Note kind="info" title={t('fp.calcLead')} />
      <Texts id="fp-label" label={t('pg.f.title')} value={label} onChange={setLabel} />
      <NormEdit value={norm} onChange={setNorm} />
      <div className="row"><Btn level="primary" icon="check" id="fp-save" busy={busy} onClick={() => void edit(d => { const x = d.blocks[b]!.calcs!.find(c => c.id === id)!; x.label = label; if (norm) x.norm = norm; else delete x.norm; })}>{t('pg.save')}</Btn></div>
    </div>
  );
}

function OptsEdit({ value, onChange }: { value: Opt[]; onChange: (v: Opt[]) => void }) {
  const set = (i: number, o: Opt) => onChange(value.map((x, k) => (k === i ? o : x)));
  return (
    <div className="stack stack--tight" data-fp-opts>
      <p className="label-caps">{t('pg.f.options')}</p>
      {value.map((o, i) => (
        <div key={o.v} className="pg-option" data-fp-opt={o.v}>
          <Field id={`fp-opt-${i}-uz`} label={`${i + 1}. ${t('pg.lang.uz')}`} value={o.label.uz ?? ''} onChange={x => set(i, { ...o, label: { ...o.label, uz: x } })} />
          <Field id={`fp-opt-${i}-ru`} label={t('pg.lang.ru')} value={o.label.ru ?? ''} onChange={x => set(i, { ...o, label: { ...o.label, ru: x } })} />
          <label className="row" htmlFor={`fp-opt-${i}-normal`}><input type="checkbox" id={`fp-opt-${i}-normal`} checked={!!o.normal} onChange={e => set(i, { ...o, normal: e.target.checked || undefined })} /><span>{t('fp.normal')}</span></label>
          {!o.normal && <>
            <Field id={`fp-opt-${i}-concl-uz`} label={`${t('fp.concl')} (${t('pg.lang.uz')})`} value={o.concl?.uz ?? ''} onChange={x => set(i, { ...o, concl: { ...o.concl, uz: x } })} />
            <Field id={`fp-opt-${i}-concl-ru`} label={`${t('fp.concl')} (${t('pg.lang.ru')})`} value={o.concl?.ru ?? ''} onChange={x => set(i, { ...o, concl: { ...o.concl, ru: x } })} />
          </>}
          <div className="row">
            {i > 0 && <Btn level="text" onClick={() => { const a = [...value]; swap(a, i, i - 1); onChange(a); }}>{t('pg.up')}</Btn>}
            <Btn level="text" icon="close" onClick={() => onChange(value.filter((_, k) => k !== i))}>{t('pg.remove')}</Btn>
          </div>
        </div>))}
      <div className="row"><Btn level="secondary" icon="plus" id="fp-opt-add" onClick={() => onChange([...value, { v: makeCode(`v${value.length + 1}`, value.map(o => o.v)), label: { uz: '', ru: '' } }])}>{t('pg.addOption')}</Btn></div>
    </div>
  );
}

const clean = (f: FField): FField => {
  const x = JSON.parse(JSON.stringify(f)) as FField;
  if (x.type !== 'sel') delete x.opts;
  if (x.type !== 'num') { delete x.unit; delete x.range; delete x.norm; }
  if (x.opts) x.opts = x.opts.filter(o => (o.label.uz ?? '').trim()).map(o => { const y = { ...o }; if (y.normal || !(y.concl?.uz ?? '').trim()) delete y.concl; return y; });
  if (!x.norm) delete x.norm;
  if (!x.show_if) delete x.show_if;
  for (const k of ['req', 'neutral', 'manual', 'lim', 'wide', 'adult_only', 'retired'] as const) if (!x[k]) delete x[k];
  return x;
};

/** Savol muharriri; after berilsa — yangi savol shu oʻringa qoʻshiladi. */
function FieldEdit({ def, b, id, after, edit, busy, onGone }: EditProps & { id?: string; after?: number; onGone: (id: string) => void }) {
  const block = def.blocks[b]!;
  const orig = id ? block.fields.find(f => f.id === id) : undefined;
  const [f, setF] = useState<FField>(() => orig ? JSON.parse(JSON.stringify(orig)) as FField : { id: '', type: 'sel', label: { uz: '', ru: '' }, opts: [{ v: 'n', label: { uz: t('fp.sample.normal'), ru: '' }, normal: true }, { v: 'ab', label: { uz: '', ru: '' } }], added: true });
  if (id && !orig) return null;
  const isNew = !orig;
  const inCode = !!orig && def.code_uses.includes(orig.id);
  const all = def.blocks.flatMap(x => x.fields);
  const sels = all.filter(x => x.type === 'sel' && x.id !== f.id && !x.retired);
  const target = f.show_if ? all.find(x => x.id === f.show_if!.id) : undefined;
  const dependents = orig ? all.filter(x => x.show_if?.id === orig.id).map(x => tx(x.label)) : [];
  const dirty = isNew ? !!(f.label.uz ?? '').trim() : JSON.stringify(clean(f)) !== JSON.stringify(clean(orig!));
  const save = () => {
    if (isNew) {
      const code = makeCode(f.label.uz ?? '', all.map(x => x.id));
      void edit(d => { d.blocks[b]!.fields.splice((after ?? -1) + 1, 0, clean({ ...f, id: code })); }).then(() => onGone(code));
    } else void edit(d => { const a = d.blocks[b]!.fields; a[a.findIndex(x => x.id === orig!.id)] = clean(f); });
  };
  const move = (dlt: number) => void edit(d => { const a = d.blocks[b]!.fields; const i = a.findIndex(x => x.id === orig!.id); swap(a, i, i + dlt); });
  return (
    <div className="stack" data-fp-edit={isNew ? 'newField' : 'field'}>
      <div className="stack stack--tight"><span className="label-caps">{t(isNew ? 'fp.k.newField' : 'fp.k.field')}</span><h2>{tx(f.label) || t('pg.addField')}</h2></div>
      {inCode && <Note kind="info" title={t('fp.inCodeLead')} />}
      <Texts id="fp-label" label={t('pg.f.label')} value={f.label} onChange={v => setF({ ...f, label: v })} />
      {isNew
        ? <Select id="fp-type" label={t('pg.f.type')} value={f.type} onChange={v => setF({ ...f, type: v as FField['type'], ...(v === 'num' ? { range: [0, 1000] as [number, number] } : {}) })} options={(['sel', 'num', 'txt'] as const).map(x => ({ v: x, l: t(TYPE[x]) }))} />
        : <p className="small muted">{t('pg.f.type')}: {t(TYPE[f.type])}</p>}
      <label className="row" htmlFor="fp-req"><input type="checkbox" id="fp-req" checked={!!f.req} onChange={e => setF({ ...f, req: e.target.checked || undefined })} /><span>{t('pg.f.required')}</span></label>
      {f.type === 'num' && <>
        <Texts id="fp-unit" label={t('pg.f.unit')} value={f.unit} onChange={v => setF({ ...f, unit: v })} />
        <div className="row">
          <Field id="fp-range-min" label={t('fp.rangeMin')} value={nc(f.range?.[0])} inputMode="decimal" pattern={/^-?\d*[.,]?\d*$/} onChange={v => setF({ ...f, range: [Number(v.replace(',', '.')) || 0, f.range?.[1] ?? 1000] })} />
          <Field id="fp-range-max" label={t('fp.rangeMax')} value={nc(f.range?.[1])} inputMode="decimal" pattern={/^-?\d*[.,]?\d*$/} onChange={v => setF({ ...f, range: [f.range?.[0] ?? 0, Number(v.replace(',', '.')) || 0] })} />
        </div>
        <p className="small muted">{t('fp.rangeLead')}</p>
        <NormEdit value={f.norm} onChange={n => setF({ ...f, norm: n })} />
      </>}
      {f.type === 'sel' && <OptsEdit value={f.opts ?? []} onChange={v => setF({ ...f, opts: v })} />}
      <fieldset className="stack stack--tight pg-condset" id="fp-cond">
        <legend className="label-caps">{t('cond.title')}</legend>
        <Select id="fp-cond-q" label={t('fp.cond.q')} value={f.show_if?.id ?? ''} onChange={v => setF({ ...f, show_if: v ? { id: v, v: [] } : undefined })}
          options={[{ v: '', l: t('cond.always') }, ...sels.map(x => ({ v: x.id, l: tx(x.label) }))]} />
        {target && <div className="stack stack--tight" role="group" aria-label={t('fp.cond.v')}><p className="small">{t('fp.cond.v')}</p>
          {(target.opts ?? []).map(o => { const cur = Array.isArray(f.show_if!.v) ? f.show_if!.v : [f.show_if!.v];
            return <label key={o.v} className="row" htmlFor={`fp-cond-${o.v}`}><input type="checkbox" id={`fp-cond-${o.v}`} checked={cur.includes(o.v)} onChange={e => setF({ ...f, show_if: { id: target.id, v: e.target.checked ? [...cur, o.v] : cur.filter(x => x !== o.v) } })} /><span>{tx(o.label)}</span></label>; })}</div>}
      </fieldset>
      <div className="row"><Btn level="primary" icon="check" id="fp-save" busy={busy} why={dirty && (f.label.uz ?? '').trim() ? [] : [t('pg.nothing')]} whyLead={t('common.because')} onClick={save}>{t('pg.save')}</Btn></div>
      {orig && <div className="row pg-move">
        <Btn level="text" onClick={() => move(-1)}>{t('pg.up')}</Btn><Btn level="text" onClick={() => move(1)}>{t('pg.down')}</Btn>
        {orig.retired
          ? <Btn level="text" icon="undo" id="fp-restore" onClick={() => void edit(d => { delete d.blocks[b]!.fields.find(x => x.id === orig.id)!.retired; })}>{t('fp.restore')}</Btn>
          : <Btn level="text" icon="close" id="fp-hide" why={inCode ? [t('fp.inCodeWhy')] : []} whyLead={t('common.because')} onClick={() => void edit(d => { d.blocks[b]!.fields.find(x => x.id === orig.id)!.retired = true; })}>{t('fp.hide')}</Btn>}
      </div>}
      {dependents.length > 0 && <p className="small muted">{t('pg.usedBy', { list: dependents.join(', ') })}</p>}
    </div>
  );
}

/** Koʻrinishi: vositaning oʻzi, qoralama tavsif bilan, namuna bemor (saqlamaydi, imzolamaydi). */
function ToolPreview({ def }: { def: Def }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const on = (e: MessageEvent<{ src?: string; type?: string }>) => {
      if (e.origin !== window.location.origin || e.source !== frame.current?.contentWindow || e.data?.src !== 'fd-tool') return;
      if (e.data.type === 'loaded') frame.current?.contentWindow?.postMessage({ src: 'platform', type: 'init', preview: true, mod: def.module, proto: def.proto, def, lang: 'uz',
        patient: { name: t('fp.sample.name'), dob: '1975-06-15', sex: 'f', org: t('fp.sample.org') } }, window.location.origin);
      if (e.data.type === 'ready') setReady(true);
    };
    window.addEventListener('message', on);
    return () => window.removeEventListener('message', on);
  }, [def]);
  return (
    <section className="stack stack--tight" id="fp-preview-box">
      <Note kind="info" title={t('fp.previewLead')} />
      {!ready && <Skeleton rows={4} />}
      <iframe ref={frame} className="fd-tool" title={t('fp.preview')} src={`${import.meta.env.BASE_URL}fd-tool/index.html`} data-ready={ready ? 'yes' : 'no'} />
    </section>
  );
}

