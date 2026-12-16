import { Fragment, memo, useMemo, useState } from 'react';
import { loc, locAny, t } from '../../i18n';
import type { Json, Values } from '../../lib/conditions';
import { TEXT_MAX, type CheckHit, type Field, type FormDesc, type Run } from '../../lib/forms';
import { Icon } from '../../ui/Icon';
import { Status, Tag } from '../../ui/kit';

/* Birlik-soʻzlar shakl tavsifida lotin harfida (years, min/week); ekranda — tilda. Belgilar (mm Hg, cm, %) tarjima qilinmaydi. */
const UNIT_WORDS: Record<string, 'unit.years' | 'unit.minWeek' | 'unit.bpm'> = { years: 'unit.years', 'min/week': 'unit.minWeek', 'ud/min': 'unit.bpm' };
const unitText = (u: string): string => (UNIT_WORDS[u] ? t(UNIT_WORDS[u]) : u);

/* Yagona shakl chizuvchisi: ekran shakl tavsifidan (form.fields) quriladi — shaklga xos kod yoʻq.
   Tezlik (384 maydonli shikoyatlar shakli): faqat koʻrinadigan maydonlar chiziladi; har bir maydon — memo,
   shuning uchun bitta javob oʻzgarsa, faqat oʻsha qator qayta chiziladi; katta shakl boʻlimlarga yigʻiladi. */

export type SetAnswer = (form: string, field: string, value: Json | undefined) => void;
const fid = (form: string, field: string) => `f-${form}-${field}`.replace(/\./g, '-');
export const fieldId = fid;
const BIG = 60;   // shundan koʻp maydonli shakl boʻlimlarga yigʻilgan holda ochiladi

const numText = (v: Json | undefined) => (typeof v === 'number' ? String(v).replace('.', ',') : '');

/** Son maydoni: harf va eng katta qiymatdan ortigʻini kiritib boʻlmaydi; eng kichigidan pasti — hali tugallanmagan kiritish. */
function NumberInput({ id, field, value, low, onChange }: { id: string; field: Field; value: Json | undefined; low: boolean; onChange: (v: Json | undefined) => void }) {
  const [text, setText] = useState(numText(value));
  const parse = (v: string) => (v === '' || /^[.,]/.test(v) ? undefined : Number(v.replace(',', '.')));
  // Terilgan matn qiymatga mos boʻlsa — oʻzi koʻrsatiladi («36,» kabi oraliq holat ham); qiymat tashqaridan oʻzgarsa — yangisi.
  const shown = parse(text) === value ? text : numText(value);
  const digits = String(Math.trunc(field.max ?? 9999999)).length;
  const ok = new RegExp(`^\\d{0,${digits}}([.,]\\d{0,2})?$`);
  return (
    <span className="num">
      <input className="input" id={id} inputMode="decimal" autoComplete="off" value={shown} data-flag={low ? 'warn' : undefined} aria-describedby={`${id}-flag`}
        onChange={e => {
          const v = e.target.value;
          if (!ok.test(v)) return;
          const n = parse(v);
          if (n !== undefined && (Number.isNaN(n) || (field.max !== undefined && n > field.max))) return;
          setText(v);
          onChange(n);
        }} />
      {field.unit && <span className="num__unit">{unitText(field.unit)}</span>}
      <span className="field__flag" id={`${id}-flag`} aria-live="polite">{low && field.min !== undefined && typeof value === 'number' && (value < field.min || value > (field.max ?? value)) ? t('form.range', { min: numText(field.min), max: numText(field.max ?? null) || '…' }) : ''}</span>
    </span>
  );
}

/** Oʻlchov bahosi (server yosh boʻyicha meʼyorlar jadvalidan chiqaradi): belgi + yozuv + meʼyor oraligʻi. */
export type FieldFlag = { level: 'warn' | 'danger'; text: string };
/** Bugundan n kun keyingi (manfiy — oldingi) sana, YYYY-MM-DD; n yoʻq — chegara yoʻq. */
const dayShift = (n: number | undefined): string | undefined => {
  if (n === undefined) return undefined;
  const d = new Date(); d.setDate(d.getDate() + n);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const dmy = (s: string) => `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}`;
function dateRule(f: Field): string {
  const lo = dayShift(f.past_days === undefined ? undefined : -f.past_days), hi = dayShift(f.future_days);
  if (lo && hi) return t('check.dateBetween', { from: dmy(lo), to: dmy(hi) });
  if (hi) return t('check.dateNotAfter', { to: dmy(hi) });
  if (lo) return t('check.dateNotBefore', { from: dmy(lo) });
  return t('check.dateBad');
}

/** Kiritish tekshiruvi natijasi maydon ostida: block — tuzatish kerak (bir bosishda tuzatish boʻlsa — tugma);
 *  confirm — «Qayta oʻlchandi, toʻgʻri» (shu qiymat uchun eslab qolinadi, qiymat oʻzgarsa — yana soʻraladi). */
function CheckLine({ form, hit, ok, set, unitOf }: { form: string; hit: CheckHit; ok: Record<string, Json>; set: SetAnswer; unitOf: (code: string) => string }) {
  const text = loc(hit.text);
  if (hit.level === 'block') return (
    <p className="field__flag field__flag--danger enter" data-input-check={hit.code} data-check-level="block" role="alert">
      <Icon name="danger" sm />{text}
      {hit.fix && <button type="button" className="btn btn--text" data-check-fix={hit.code} onClick={() => set(form, hit.fix!.field, hit.fix!.value)}>{t('check.fix', { v: `${numText(hit.fix.value)}${unitOf(hit.fix.field)}` })}</button>}
    </p>
  );
  if (hit.confirmed) return (
    <p className="small muted" data-input-check={hit.code} data-check-level="confirmed">
      <Icon name="check" sm />{t('check.confirmed')}
      <button type="button" className="btn btn--text" onClick={() => { const next = { ...ok }; delete next[hit.code]; set(form, '_ok', Object.keys(next).length ? next : undefined); }}>{t('common.undo')}</button>
    </p>
  );
  return (
    <p className="field__flag enter" data-input-check={hit.code} data-check-level="confirm" role="status">
      <Icon name="alert" sm />{text}
      <button type="button" className="btn btn--secondary btn--sm" data-check-ok={hit.code} onClick={() => set(form, '_ok', { ...ok, [hit.code]: hit.value })}>{t('check.ok')}</button>
    </p>
  );
}

type RowProps = { form: string; field: Field; value: Json | undefined; missing: boolean; invalid: boolean; set: SetAnswer; flag?: FieldFlag; note?: string };

function FlagLine({ flag }: { flag?: FieldFlag }) {
  if (!flag) return null;
  return <span className={`field__flag${flag.level === 'danger' ? ' field__flag--danger' : ''} enter`} data-flag-level={flag.level}><Icon name={flag.level === 'danger' ? 'danger' : 'alert'} sm />{flag.text}</span>;
}

const Row = memo(function Row({ form, field, value, missing, invalid, set, flag, note }: RowProps) {
  const id = fid(form, field.code);
  const label = loc(field.label);
  const hint = field.hint ? <span className="field__hint">{loc(field.hint)}</span> : null;
  const mark = missing ? '' : undefined;
  const change = (v: Json | undefined) => set(form, field.code, v);

  if (field.type === 'section') return <div className="stack stack--tight form__section"><h3>{label}</h3>{hint}</div>;
  if (field.type === 'note') return <p className="muted small" data-field={field.code}>{label}</p>;

  if (field.type === 'yesno' || field.type === 'choice') {
    // Meʼyor — birinchi variant. Ha/yoʻq savolida meʼyor «yoʻq» boʻlsa, «Yoʻq» birinchi turadi.
    const options = field.type === 'choice' ? (field.options ?? []).map(o => ({ v: o.code, l: loc(o.label), level: o.level }))
      : (field.normal === 'no' ? ['no', 'yes'] : ['yes', 'no']).map(v => ({
          v, l: t(v === 'yes' ? 'common.yes' : 'common.no'), level: field.normal !== undefined && v !== field.normal ? ('warn' as const) : undefined }));
    const wide = options.length > 3 || options.some(o => o.l.length > 28);
    return (
      <div className={wide ? 'field' : 'qa'} data-field={field.code} data-missing={mark} role="group" aria-labelledby={`${id}-l`}>
        <span className="stack stack--tight"><span className={wide ? 'field__label' : undefined} id={`${id}-l`}>{label}</span>{hint}</span>
        <span className="row row--nowrap">
          <span className="seg" role="radiogroup" aria-labelledby={`${id}-l`}>
            {options.map((o, i) => (
              <span key={o.v} className="seg__pair">
                <input type="radio" name={id} id={`${id}-${i}`} value={o.v} checked={value === o.v} data-level={o.level} onChange={() => change(o.v)} />
                <label htmlFor={`${id}-${i}`}><Icon name={o.level === 'danger' ? 'danger' : o.level === 'warn' ? 'alert' : 'check'} sm />{o.l}</label>
              </span>
            ))}
          </span>
          {value !== undefined && field.required !== true && field.type === 'choice' && (
            <button type="button" className="btn btn--text btn--icon" aria-label={t('form.clear', { label })} onClick={() => change(undefined)}><Icon name="close" sm /></button>
          )}
        </span>
      </div>
    );
  }
  if (field.type === 'multi') {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset className="field plain-fieldset" data-field={field.code} data-missing={mark}>
        <legend className="field__label">{label}</legend>{hint}
        <span className="seg">
          {(field.options ?? []).map((o, i) => (
            <span key={o.code} className="seg__pair">
              <input type="checkbox" id={`${id}-${i}`} checked={chosen.includes(o.code)} data-level={o.level}
                onChange={e => { const next = e.target.checked ? [...chosen, o.code] : chosen.filter(c => c !== o.code); change(next.length ? next : undefined); }} />
              <label htmlFor={`${id}-${i}`}><Icon name={o.level === 'danger' ? 'danger' : o.level === 'warn' ? 'alert' : 'check'} sm />{loc(o.label)}</label>
            </span>
          ))}
        </span>
      </fieldset>
    );
  }
  if (field.type === 'calc') {
    return (
      <div className="field" data-field={field.code}>
        <span className="field__label">{label}</span>
        <span className="num"><input className="input input--auto" id={id} readOnly tabIndex={-1} aria-label={label} value={numText(value)} />{field.unit && <span className="num__unit">{unitText(field.unit)}</span>}</span>
        <FlagLine flag={flag} />
        {hint}
      </div>
    );
  }
  return (
    <label className="field" htmlFor={id} data-field={field.code} data-missing={mark}>
      <span className="field__label">{label}</span>
      {field.type === 'number' ? <NumberInput id={id} field={field} value={value} low={invalid} onChange={change} />
        : field.type === 'date' ? <input className="input input--date" id={id} type="date" value={typeof value === 'string' ? value : ''} min={dayShift(field.past_days === undefined ? undefined : -field.past_days)} max={dayShift(field.future_days)} data-flag={invalid ? 'danger' : undefined} onChange={e => change(e.target.value || undefined)} />
        : <input className="input" id={id} autoComplete="off" maxLength={field.maxlen ?? TEXT_MAX} value={typeof value === 'string' ? value : ''} onChange={e => change(e.target.value || undefined)} />}
      {field.type === 'date' && invalid && typeof value === 'string' && <span className="field__flag field__flag--danger" data-date-bad={field.code}><Icon name="danger" sm />{dateRule(field)}</span>}
      {note && <span className="small muted" data-derived-note={field.code}><Icon name="info" sm />{note}</span>}
      <FlagLine flag={flag} />
      {hint}
    </label>
  );
});

/* «Qolganlari — yoʻq / meʼyorda»: koʻrinib turgan, javobsiz, meʼyori bor savollar (ha/yoʻq va tanlov) meʼyorga qoʻyiladi. Shifokor faqat borini belgilaydi,
   qolganini bir bosishda yopadi; kartada «qolgan savollarga — yoʻq» deb yoziladi. Boshqa rol savoli tegilmaydi. */
export const restNormal = (fields: Field[], answers: Values, mine: Set<string> | null): [string, string][] =>
  fields.filter(f => (f.type === 'yesno' || f.type === 'choice') && typeof f.normal === 'string' && answers[f.code] == null && (!mine || mine.has(f.code))
    && (f.type === 'yesno' || (f.options ?? []).some(o => o.code === f.normal))).map(f => [f.code, f.normal as string]);

function RestBtn({ form, rest, set }: { form: string; rest: [string, string][]; set: SetAnswer }) {
  if (rest.length < 2) return null;
  return (
    <button type="button" className="btn btn--secondary" data-rest-normal={form} onClick={() => { for (const [c, v] of rest) set(form, c, v); }}>
      <Icon name="check" sm />{t(rest.every(([, v]) => v === 'no') ? 'form.restNo' : 'form.restNorm', { n: rest.length })}
    </button>
  );
}

type Control = { day: string; source: 'booked' | 'plan' | 'changed'; days?: number; icd?: string[] };
/** Sana tizimdan: nazoratga yozuv yoki dispanser rejasi. Shifokor oʻzgartirsa — izoh yoʻqoladi (sana endi uniki). */
function controlNote(c: unknown, value: Json | undefined): string | undefined {
  const ctl = c as Control | null | undefined;
  if (!ctl || value !== ctl.day) return undefined;
  if (ctl.source === 'booked') return t('derived.control.booked');
  if (ctl.source === 'changed') return t('derived.control.changed');
  return t('derived.control.plan', { icd: (ctl.icd ?? []).join(', '), n: ctl.days ?? 0 });
}

type Props = { item: { code: string; form: FormDesc; context?: Values | null }; answers: Values; run: Run; set: SetAnswer; flags?: Map<string, FieldFlag>; calc?: Record<string, number>; own?: string[] | null; focus?: string[] | null };

export function FormView({ item, answers, run, set, flags, calc, own, focus }: Props) {
  // Boshqa rol soʻraydigan savollar: javob boʻlsa — faqat koʻrsatiladi (oʻzgartirib boʻlmaydi), boʻlmasa — koʻrsatilmaydi.
  const mine = useMemo(() => (own ? new Set(own) : null), [own]);
  // Hisoblangan qiymat: server javobi kelgan boʻlsa — oʻshaniki, boʻlmasa mijoz hisobi (formulalar bir xil).
  const computed = calc ?? run.calc ?? {};
  const form = item.form;
  const visible = useMemo(() => new Set(run.visible), [run.visible]);
  const missing = useMemo(() => new Set(run.missing), [run.missing]);
  const invalid = useMemo(() => new Set(run.invalid), [run.invalid]);
  const fields = useMemo(() => form.fields.filter(f => visible.has(f.code)), [form, visible]);
  // Tekshiruv xabari uning oxirgi koʻrinadigan maydoni ostida (AB: sistolik/diastolik — diastolik ostida).
  const hitsAt = useMemo(() => {
    const m = new Map<string, CheckHit[]>();
    for (const h of run.checks ?? []) {
      const at = [...h.fields].reverse().find(c => visible.has(c)) ?? h.fields[h.fields.length - 1]!;
      m.set(at, [...(m.get(at) ?? []), h]);
    }
    return m;
  }, [run.checks, visible]);
  const okRaw = answers['_ok'];
  const ok = okRaw && typeof okRaw === 'object' && !Array.isArray(okRaw) ? (okRaw as Record<string, Json>) : {};
  const unitOf = (code: string) => { const u = form.fields.find(x => x.code === code)?.unit; return u ? ` ${unitText(u)}` : ''; };
  const row = (f: Field) => <Fragment key={f.code}>{row0(f)}{(hitsAt.get(f.code) ?? []).map(h => <CheckLine key={h.code} form={item.code} hit={h} ok={ok} set={set} unitOf={unitOf} />)}</Fragment>;
  const row0 = (f: Field) => mine && !mine.has(f.code) && f.type !== 'calc' ? (
    answers[f.code] == null ? null
      : <p key={f.code} className="row" data-field-readonly={f.code}><span className="muted">{loc(f.label)}</span><b>{answerText(f, answers[f.code])}</b><Tag kind="info">{t('common.fromOther')}</Tag></p>
  ) : (
    <Row key={f.code} form={item.code} field={f} value={f.type === 'calc' ? computed[f.code] : answers[f.code]} missing={missing.has(f.code)} invalid={invalid.has(f.code)} set={set} flag={flags?.get(f.code)}
      note={f.from?.control ? controlNote(item.context?.['ctx.control'], answers[f.code]) : undefined} />
  );
  if (form.fields.length <= BIG || !form.fields.some(f => f.type === 'section')) {
    const rest = restNormal(fields, answers, mine);
    return <div className="stack form" data-form={item.code}>{fields.map(row)}{rest.length >= 2 && <div className="row"><RestBtn form={item.code} rest={rest} set={set} /></div>}</div>;
  }
  return <Sectioned item={item} fields={fields} answers={answers} run={run} row={row} set={set} mine={mine} focus={focus} />;
}

/** Katta shakl: maydonlar boʻlimlarga yigʻilgan (yopiq holda), har birida «meʼyordan tashqari» javoblar soni; savollar boʻyicha qidiruv. */
function Sectioned({ item, fields, answers, run, row, set, mine, focus }: { item: Props['item']; fields: Field[]; answers: Values; run: Run; row: (f: Field) => JSX.Element | null; set: SetAnswer; mine: Set<string> | null; focus?: string[] | null }) {
  // Oʻtkir murojaat: hamshira belgilagan shikoyatlarga tegishli boʻlimlar ochiq va birinchi; qolgan tizimlar — bitta yopiq qatorda.
  const [open, setOpen] = useState<Record<string, boolean>>(() => Object.fromEntries((focus ?? []).map(c => [c, true])));
  const [others, setOthers] = useState(false);
  const [q, setQ] = useState('');
  const query = q.trim().toLowerCase();
  const abnormal = useMemo(() => new Set(run.abnormal), [run.abnormal]);
  // Bogʻliq savol oʻz «ota» savoli bilan birga topiladi: show_if dagi maydon boʻyicha ildizgacha boriladi.
  const root = useMemo(() => {
    const parent = new Map(item.form.fields.map(f => [f.code, typeof f.show_if?.['field'] === 'string' ? (f.show_if['field'] as string) : null]));
    const label = new Map(item.form.fields.map(f => [f.code, loc(f.label).toLowerCase()]));
    return (code: string) => { let c = code; for (let i = 0; i < 6; i++) { const p = parent.get(c); if (!p || !parent.has(p)) break; c = p; } return label.get(c) ?? ''; };
  }, [item.form]);
  const groups = useMemo(() => {
    const out: { head: Field | null; rows: Field[] }[] = [{ head: null, rows: [] }];
    for (const f of fields) { if (f.type === 'section') out.push({ head: f, rows: [] }); else out[out.length - 1]!.rows.push(f); }
    return out;
  }, [fields]);
  const match = (f: Field) => !query || loc(f.label).toLowerCase().includes(query) || root(f.code).includes(query);
  const inFocus = (g: { head: Field | null }) => !!g.head && !!focus?.includes(g.head.code);
  const all = groups.map(g => ({ ...g, rows: g.rows.filter(match) })).filter(g => !g.head || g.rows.length > 0 || !query);
  const focused = !!focus?.length && !query;
  const shown = focused ? [...all.filter(g => !g.head || inFocus(g)), ...(others ? all.filter(g => g.head && !inFocus(g)) : [])] : all;
  const hidden = focused ? all.filter(g => g.head && !inFocus(g)) : [];
  const found = all.reduce((n, g) => n + g.rows.length, 0);
  return (
    <div className="stack form" data-form={item.code} data-sectioned>
      <div className="search search--full">
        <Icon name="search" />
        <input className="input" type="search" id={`${fid(item.code, 'search')}`} aria-label={t('form.search')} placeholder={t('form.search')} value={q} onChange={e => setQ(e.target.value)} />
      </div>
      {query && !found && <p className="muted">{t('form.searchEmpty', { q: q.trim() })}</p>}
      {shown.map(g => {
        if (!g.head) return g.rows.length ? <div key="_top" className="stack">{g.rows.map(row)}</div> : null;
        const code = g.head.code, isOpen = !!query || !!open[code];
        const marked = g.rows.filter(f => abnormal.has(f.code)).length;
        const rest = restNormal(g.rows, answers, mine);
        return (
          <section key={code} className="card card--list form__group" data-section={code}>
            <div className="form__head">
              <button type="button" className="list-row grow" aria-expanded={isOpen} onClick={() => setOpen(o => ({ ...o, [code]: !o[code] }))}>
                <Icon name={isOpen ? 'down' : 'right'} sm />
                <span className="grow strong">{loc(g.head.label)}</span>
                {marked > 0 ? <Status kind="warn">{t('form.marked', { n: marked })}</Status> : <span className="small muted">{t('form.noneMarked')}</span>}
              </button>
              <RestBtn form={item.code} rest={rest} set={set} />
            </div>
            {isOpen && <div className="stack form__rows">{g.rows.map(row)}</div>}
          </section>
        );
      })}
      {hidden.length > 0 && (
        <button type="button" className="list-row" id={fid(item.code, 'others')} data-others aria-expanded={others} onClick={() => setOthers(o => !o)}>
          <Icon name={others ? 'down' : 'right'} sm />
          <span className="grow">{t('form.others', { n: hidden.length })}</span>
          {!others && <span className="small muted">{t('form.othersHint')}</span>}
        </button>
      )}
    </div>
  );
}

/** Javob matni (faqat koʻrish uchun): variant nomi, son va birlik, sana. */
export function answerText(field: Field, value: Json | undefined): string {
  if (value == null || value === '') return '';
  if (field.type === 'yesno') return value === 'yes' ? t('common.yes') : value === 'no' ? t('common.no') : String(value);
  const option = (code: unknown) => { const o = (field.options ?? []).find(x => x.code === code); return o ? loc(o.label) : String(code); };
  if (field.type === 'choice') return option(value);
  if (field.type === 'multi') return Array.isArray(value) ? value.map(option).join(', ') : String(value);
  if (field.type === 'number') return `${numText(value)}${field.unit ? ` ${unitText(field.unit)}` : ''}`;
  return String(value);
}
export function answerLevel(field: Field, value: Json | undefined): 'warn' | 'danger' | null {
  if (value == null) return null;
  const o = (field.options ?? []).find(x => x.code === value);
  if (o?.level) return o.level;
  return field.normal !== undefined && value !== field.normal ? 'warn' : null;
}

/** Boshqa rol kiritgan yoki oʻtgan safardan olingan maʼlumot: maydonlarsiz, faqat qiymatlar. */
export function FormRead({ item, answers, run, refused }: { item: { code: string; form: FormDesc }; answers: Values; run: Run; refused?: boolean }) {
  if (refused) return <p><Tag icon="info">{t('visit.refusedSum')}</Tag></p>;
  const computed = run.calc ?? {};
  const rows = item.form.fields.filter(f => run.visible.includes(f.code) && (f.type === 'calc' ? computed[f.code] != null : answers[f.code] != null && f.type !== 'section' && f.type !== 'note'));
  if (!rows.length) return <p className="muted">{t('visit.nothingEntered')}</p>;
  return (
    <dl className="kv" data-form-read={item.code}>
      {rows.map(f => {
        const value = f.type === 'calc' ? computed[f.code] : answers[f.code];
        const level = answerLevel(f, value), text = answerText(f, value);
        return <div key={f.code} className="kv__pair" data-field={f.code}><dt>{loc(f.label)}</dt><dd>{level ? <Status kind={level}>{text}</Status> : text}</dd></div>;
      })}
      {run.results.map((r, i) => <div key={`r${i}`} className="kv__pair"><dt>{t('visit.result')}</dt><dd><Status kind={r.level === 'ok' ? 'ok' : r.level === 'bad' ? 'danger' : 'warn'}>{locAny(r.text)}</Status></dd></div>)}
    </dl>
  );
}
