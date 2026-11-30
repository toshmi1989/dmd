import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, post } from '../../lib/api';
import { evaluate, type Cond, type Values } from '../../lib/conditions';
import { Btn, Field, Note, Select, Status } from '../../ui/kit';

/* Qoida muharriri (ТЗ 6.2.4): ЕСЛИ — shart daraxti, ТО — harakatlar, tushuntirish, misollar (jonli tekshiruv), «nima ishlaydi» qum qutisi. */

type Json = Record<string, unknown>;
type Text = { ru?: string; uz?: string };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const OPS = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'filled'] as const;
const SRC = ['field', 'calc', 'patient'] as const;

function parseVal(v: string): unknown {
  if (v === 'true') return true;
  if (v === 'false') return false;
  if (v.trim() !== '' && !Number.isNaN(Number(v))) return Number(v);
  if (v.startsWith('[')) { try { return JSON.parse(v); } catch { return v; } }
  return v;
}
const showVal = (v: unknown) => (typeof v === 'string' ? v : JSON.stringify(v));

function Leaf({ c, onChange, onRemove }: { c: Json; onChange: (c: Json) => void; onRemove: () => void }) {
  const src = SRC.find(s => s in c) ?? 'field';
  const op = OPS.find(o => o in c) ?? 'eq';
  const set = (nsrc: string, nname: string, nop: string, nval: unknown) => onChange({ [nsrc]: nname, [nop]: nval });
  return (
    <div className="row" data-leaf>
      <Select id={`lf-src-${String(c[src])}`} label={t('cn.rule.src')} value={src} onChange={v => set(v, String(c[src]), op, c[op])} options={SRC.map(s => ({ v: s, l: s }))} />
      <Field id={`lf-name-${String(c[src])}`} label={t('cn.rule.name')} value={String(c[src] ?? '')} onChange={v => set(src, v, op, c[op])} mono />
      <Select id={`lf-op-${String(c[src])}`} label={t('cn.rule.op')} value={op} onChange={v => set(src, String(c[src]), v, v === 'filled' ? true : c[op])} options={OPS.map(o => ({ v: o, l: o }))} />
      <Field id={`lf-val-${String(c[src])}`} label={t('cn.rule.val')} value={showVal(c[op])} onChange={v => set(src, String(c[src]), op, parseVal(v))} />
      <Btn level="text" onClick={onRemove}>{t('cn.remove')}</Btn>
    </div>
  );
}

export function ConditionNode({ c, onChange, onRemove, depth }: { c: Json; onChange: (c: Json) => void; onRemove?: () => void; depth: number }) {
  const group = (['all', 'any'] as const).find(k => k in c);
  if (!group && !('not' in c) && !('count' in c)) return <Leaf c={c} onChange={onChange} onRemove={onRemove ?? (() => undefined)} />;
  if (group) {
    const kids = c[group] as Json[];
    const put = (next: Json[]) => onChange({ [group]: next });
    return (
      <div className="card stack stack--tight" data-group={group} data-depth={depth}>
        <div className="row row--between"><Select id={`gr-${depth}-${kids.length}`} label={t('cn.rule.group')} value={group} onChange={v => onChange({ [v]: kids })} options={[{ v: 'all', l: t('cn.rule.all') }, { v: 'any', l: t('cn.rule.any') }]} />
          {onRemove && <Btn level="text" onClick={onRemove}>{t('cn.remove')}</Btn>}</div>
        {kids.map((k, i) => <ConditionNode key={i} c={k} depth={depth + 1} onChange={n => put(kids.map((x, j) => (j === i ? n : x)))} onRemove={() => put(kids.filter((_, j) => j !== i))} />)}
        <div className="row">
          <Btn level="secondary" icon="plus" onClick={() => put([...kids, { field: '', eq: 'yes' }])}>{t('cn.rule.addLeaf')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => put([...kids, { any: [{ field: '', eq: 'yes' }] }])}>{t('cn.rule.addGroup')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => put([...kids, { not: { field: '', eq: 'yes' } }])}>{t('cn.rule.addNot')}</Btn></div>
      </div>
    );
  }
  if ('not' in c) return <div className="card stack stack--tight" data-group="not"><div className="row row--between"><span className="strong">{t('cn.rule.not')}</span>{onRemove && <Btn level="text" onClick={onRemove}>{t('cn.remove')}</Btn>}</div><ConditionNode c={c['not'] as Json} depth={depth + 1} onChange={n => onChange({ not: n })} /></div>;
  return <p className="small muted" data-count>{t('cn.rule.countJson')} <code className="mono">{JSON.stringify(c)}</code></p>;
}

type Test = { given: Record<string, unknown>; patient?: Record<string, unknown>; expect: boolean };
const factsText = (g: Record<string, unknown>) => Object.entries(g).map(([k, v]) => `${k}=${showVal(v)}`).join('\n');
const parseFacts = (s: string): Record<string, unknown> => Object.fromEntries(s.split('\n').map(l => l.trim()).filter(l => l.includes('=')).map(l => { const i = l.indexOf('='); return [l.slice(0, i).trim(), parseVal(l.slice(i + 1).trim())]; }));

export function RuleEditor({ content, onChange, pkgId }: { content: Json; onChange: (c: Json) => void; pkgId: string }) {
  const when = content['when'] as Json;
  const then = (content['then'] as Json[]) ?? [];
  const explain = (content['explain'] as Text | undefined) ?? {};
  const tests = (content['tests'] as Test[] | undefined) ?? [];
  const apply = (fn: (c: Json) => void) => { const c = clone(content); fn(c); onChange(c); };
  const [facts, setFacts] = useState('');
  const [sex, setSex] = useState('f');
  const [age, setAge] = useState('45');
  const run = useMutation({ mutationFn: () => post<{ fired: { code: string; title?: Text; explain?: Text; draft: boolean }[] }>(`/api/constructor/packages/${pkgId}/rules/run`, { given: parseFacts(facts), patient: { sex, age: Number(age) || 0 } }) });
  const root: Json = ('all' in when || 'any' in when) ? when : { all: [when] };
  const verdict = (x: Test) => { try { return evaluate(when as Cond, x.given as Values, (x.patient ?? {}) as Values) === x.expect; } catch { return false; } };
  return (
    <div className="stack" data-rule-editor>
      <section className="stack stack--tight"><h4>{t('cn.rule.if')}</h4><ConditionNode c={root} depth={0} onChange={n => apply(c => { c['when'] = n; })} /></section>
      <section className="stack stack--tight" data-then><h4>{t('cn.rule.then')}</h4>
        {then.map((a, i) => (
          <div key={i} className="card stack stack--tight" data-action={Object.keys(a)[0]}>
            <div className="row row--between"><span className="strong">{Object.keys(a)[0]}</span><Btn level="text" onClick={() => apply(c => { (c['then'] as Json[]).splice(i, 1); })}>{t('cn.remove')}</Btn></div>
            {'warn' in a || 'note' in a ? <><Field id={`ac-ru-${i}`} label="ru" value={((a['warn'] ?? a['note']) as Text).ru ?? ''} onChange={v => apply(c => { const k = 'warn' in a ? 'warn' : 'note'; ((c['then'] as Json[])[i]![k] as Text).ru = v; })} />
              <Field id={`ac-uz-${i}`} label="uz" value={((a['warn'] ?? a['note']) as Text).uz ?? ''} onChange={v => apply(c => { const k = 'warn' in a ? 'warn' : 'note'; ((c['then'] as Json[])[i]![k] as Text).uz = v; })} /></>
              : 'suggest' in a || 'avoid' in a ? <Field id={`ac-sg-${i}`} label={'suggest' in a ? t('cn.rule.suggest') : t('cn.rule.avoid')} value={((a['suggest'] ?? a['avoid']) as Json[]).map(x => `${Object.keys(x)[0]}:${Object.values(x)[0]}`).join(', ')} mono
                  onChange={v => apply(c => { (c['then'] as Json[])[i]![('suggest' in a ? 'suggest' : 'avoid')] = v.split(',').map(s => s.trim()).filter(s => s.includes(':')).map(s => ({ [s.split(':')[0]!]: s.split(':')[1] })); })} />
              : <Field id={`ac-ed-${i}`} label={t('cn.rule.education')} value={((a['education'] as string[]) ?? []).join(', ')} mono onChange={v => apply(c => { (c['then'] as Json[])[i]!['education'] = v.split(',').map(s => s.trim()).filter(Boolean); })} />}
          </div>))}
        <div className="row">
          <Btn level="secondary" icon="plus" onClick={() => apply(c => { (c['then'] as Json[]).push({ warn: { ru: '', uz: '' } }); })}>{t('cn.rule.addWarn')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => apply(c => { (c['then'] as Json[]).push({ note: { ru: '', uz: '' } }); })}>{t('cn.rule.addNote')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => apply(c => { (c['then'] as Json[]).push({ suggest: [] }); })}>{t('cn.rule.addSuggest')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => apply(c => { (c['then'] as Json[]).push({ avoid: [] }); })}>{t('cn.rule.addAvoid')}</Btn>
          <Btn level="secondary" icon="plus" onClick={() => apply(c => { (c['then'] as Json[]).push({ education: [] }); })}>{t('cn.rule.addEdu')}</Btn></div>
        <Field id="rl-allow" label={t('cn.rule.allow')} value={((content['allow_conflict_with'] as string[] | undefined) ?? []).join(', ')} mono onChange={v => apply(c => { const l = v.split(',').map(x => x.trim()).filter(Boolean); if (l.length) c['allow_conflict_with'] = l; else delete c['allow_conflict_with']; })} />
      </section>
      <section className="stack stack--tight"><h4>{t('cn.rule.explain')}</h4>
        <Field id="rl-ex-ru" label="ru" value={explain.ru ?? ''} onChange={v => apply(c => { c['explain'] = { ...explain, ru: v }; })} /><Field id="rl-ex-uz" label="uz" value={explain.uz ?? ''} onChange={v => apply(c => { c['explain'] = { ...explain, uz: v }; })} /></section>
      <section className="stack stack--tight" data-tests><h4>{t('cn.rule.tests')}</h4><p className="small muted">{t('cn.rule.testsHint')}</p>
        {tests.map((x, i) => (
          <div key={i} className="card stack stack--tight" data-test={i} data-pass={verdict(x) ? 'true' : 'false'}>
            <div className="row row--between"><Status kind={verdict(x) ? 'ok' : 'danger'}>{verdict(x) ? t('cn.rule.pass') : t('cn.rule.fail')}</Status><Btn level="text" onClick={() => apply(c => { (c['tests'] as Test[]).splice(i, 1); })}>{t('cn.remove')}</Btn></div>
            <label className="field" htmlFor={`ts-g-${i}`}><span className="field__label">{t('cn.rule.facts')}</span><textarea className="input code" id={`ts-g-${i}`} rows={3} value={factsText(x.given)} onChange={e => apply(c => { (c['tests'] as Test[])[i]!.given = parseFacts(e.target.value); })} /></label>
            <Select id={`ts-e-${i}`} label={t('cn.rule.expect')} value={x.expect ? 'yes' : 'no'} onChange={v => apply(c => { (c['tests'] as Test[])[i]!.expect = v === 'yes'; })} options={[{ v: 'yes', l: t('cn.rule.expectYes') }, { v: 'no', l: t('cn.rule.expectNo') }]} />
          </div>))}
        <div className="row"><Btn level="secondary" icon="plus" id="rl-add-test" onClick={() => apply(c => { c['tests'] = [...((c['tests'] as Test[] | undefined) ?? []), { given: {}, expect: true }]; })}>{t('cn.rule.addTest')}</Btn></div>
      </section>
      <section className="card stack stack--tight" id="rule-sandbox" aria-label={t('cn.rule.sandbox')}><h4>{t('cn.rule.sandbox')}</h4><p className="small muted">{t('cn.rule.sandboxHint')}</p>
        <label className="field" htmlFor="sb-facts"><span className="field__label">{t('cn.rule.facts')}</span><textarea className="input code" id="sb-facts" rows={4} value={facts} onChange={e => setFacts(e.target.value)} /></label>
        <div className="row"><Select id="sb-sex" label={t('cn.rule.sex')} value={sex} onChange={setSex} options={[{ v: 'f', l: 'f' }, { v: 'm', l: 'm' }]} /><Field id="sb-age" label={t('cn.rule.age')} value={age} onChange={setAge} inputMode="numeric" /></div>
        {run.isError && <Note kind="danger" title={errorText(run.error)} />}
        <div className="row"><Btn level="secondary" id="sb-run" icon="right" busy={run.isPending} onClick={() => run.mutate()}>{t('cn.rule.run')}</Btn></div>
        {run.data && <ul className="plain-list stack stack--tight" data-fired>{run.data.fired.length === 0 ? <li className="muted">{t('cn.rule.none')}</li> : run.data.fired.map(r => <li key={r.code} data-rule={r.code}><code className="mono">{r.code}</code> {r.draft && <Status kind="info">{t('cn.rule.draft')}</Status>} <span className="small muted">{loc(r.explain)}</span></li>)}</ul>}
      </section>
    </div>
  );
}
