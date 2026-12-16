/* Shakl ijrochisi: server/dmd/modules/forms/engine.py dagi run va applies ning aynan koʻchirmasi (conditions.ts ustida).
   Mijozda — maydon darhol paydo boʻlishi va «nima qoldi» roʻyxati uchun; haqiqat manbai — server: har saqlashda
   server oʻz run natijasini qaytaradi va mijoz u bilan solishtiradi. */
import { CALCS, evaluate, pyEq, type Cond, type Json, type Values } from './conditions';

export type Text = { uz?: string; ru?: string };
export type Option = { code: string; label: Text; level?: 'warn' | 'danger' };
export type FieldType = 'text' | 'number' | 'yesno' | 'choice' | 'multi' | 'date' | 'section' | 'note' | 'calc';
export type Field = {
  code: string; type: FieldType; label: Text; hint?: Text; required?: boolean; retired?: boolean; options?: Option[]; normal?: Json; unit?: string; min?: number; max?: number;
  /** Matn uzunligi chegarasi (standart 4000); sana oynasi: bugundan past_days kun oldin — future_days kun keyin. */
  maxlen?: number; past_days?: number; future_days?: number;
  show_if?: Cond; require_if?: Cond; asks?: string[]; sees?: string[]; formula?: string;
  /** Faqat yuzma-yuz (koʻrik talab qiladi): masofaviy soʻrovda berilmaydi. */
  remote?: boolean;
  /** Qayerdan oʻzi toʻldiriladi: control — keyingi nazorat sanasi (yozuv yoki dispanser rejasi). */
  from?: { control?: 'day'; [k: string]: unknown };
  /** Ballik soʻrovnoma: tanlovda {kod: ball}, sonda chegaralar [{lt|lte, p}]. */
  points?: Record<string, number> | { p: number; lt?: number; lte?: number }[];
  /** Jami ball maydoni: javoblar ballari + bemor boʻyicha ballar (yosh). */
  score?: { patient?: Record<string, { p: number; lt?: number; lte?: number }[]> };
};
/** Kiritish tekshiruvi: expr [min, max] dan tashqari → block (saqlanmaydi) yoki confirm («qayta oʻlchandi, toʻgʻri»). */
export type CheckDesc = { code: string; expr: string; min?: number; max?: number; level: 'block' | 'confirm'; fields: string[]; text: Text; when?: Cond; fix?: { field: string; expr: string } };
export type CheckHit = { code: string; level: 'block' | 'confirm'; fields: string[]; text: Text; value: number; confirmed?: boolean; fix?: { field: string; value: number } };
export type ResultRule = { level: string; when: Cond; text: Text; suggest?: Record<string, string>[] };
export type FormDesc = {
  code: string; version: number; title: Text; fields: Field[]; result?: ResultRule[]; checks?: CheckDesc[]; waiting_text?: Text; basis?: { state?: string; act?: string; ref?: string; note?: string };
  applies?: { sex?: string; pregnant?: boolean; ages?: number[]; age_min?: number; age_max?: number; period_months?: number } | null;
};
export type Run = {
  form: string; version: number; visible: string[]; missing: string[]; invalid: string[]; abnormal: string[]; complete: boolean; waiting?: boolean;
  results: { level: string; text: Text }[]; suggest: Record<string, string>[];
  /** Hisoblanadigan maydonlar qiymati (TVI, bel/boʻksa, pachka-yil): server ham shu formulalar bilan hisoblaydi. */
  calc?: Record<string, number>;
  /** Ishlagan tekshiruvlar va tasdiqlanmagan confirm kodlari (server ham xuddi shunday hisoblaydi). */
  checks?: CheckHit[]; unconfirmed?: string[];
};

const answered = (v: unknown): boolean => v != null && v !== '';
export const TEXT_MAX = 4000;
const r2 = (x: number) => Math.floor(x * 100 + 0.5) / 100;
const localToday = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const dayNo = (s: string): number | null => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return null;
  const [y, m, d] = s.split('-').map(Number) as [number, number, number];
  const t = Date.UTC(y, m - 1, d), back = new Date(t);
  return back.getUTCFullYear() === y && back.getUTCMonth() === m - 1 && back.getUTCDate() === d ? t / 86400000 : null;
};
/** Sana: haqiqiy kalendar sanasi, bemor tugʻilganidan oldin emas va past_days/future_days oynasida (server: engine._date_ok). */
function dateOk(f: Field, v: unknown, today: string, patient: Values): boolean {
  const d = typeof v === 'string' ? dayNo(v) : null, t = dayNo(today);
  if (d === null || t === null) return false;
  const born = patient['birth_date'];
  if (typeof born === 'string' && born.length >= 10 && (v as string) < born.slice(0, 10)) return false;
  if (f.past_days !== undefined && d < t - f.past_days) return false;
  return !(f.future_days !== undefined && d > t + f.future_days);
}
/** Shakl tekshiruvlari: qaysilari ishladi (server: engine.checks). */
export function checksOf(form: FormDesc, values: Values, patient: Values, ok: Record<string, unknown>): CheckHit[] {
  const out: CheckHit[] = [];
  for (const c of form.checks ?? []) {
    if (c.when && !evaluate(c.when, values, patient)) continue;
    const raw = formula(c.expr, values);
    if (raw === null || !((c.min !== undefined && raw < c.min) || (c.max !== undefined && raw > c.max))) continue;
    const x = r2(raw);
    const hit: CheckHit = { code: c.code, level: c.level, fields: c.fields, text: c.text, value: x };
    if (c.level === 'confirm') { const got = ok[c.code]; hit.confirmed = typeof got === 'number' && got === x; }
    if (c.fix) { const fv = formula(c.fix.expr, values); if (fv !== null) hit.fix = { field: c.fix.field, value: r2(fv) }; }
    out.push(hit);
  }
  return out;
}

/** Shakl bemorga jinsi va yoshi boʻyicha tegishlimi (TZ 7.1 B). */
export function applies(form: Pick<FormDesc, 'applies'>, patient: Values): boolean {
  const a = form.applies ?? {};
  if (a.sex !== undefined && !pyEq(patient['sex'] ?? null, a.sex)) return false;
  if (a.pregnant !== undefined && Boolean(patient['pregnant']) !== a.pregnant) return false;
  const age = patient['age'];
  if (a.ages !== undefined) return a.ages.some(x => pyEq(x, age ?? null));
  if (age == null) return a.age_min === undefined && a.age_max === undefined;
  const n = Number(age);
  return (a.age_min ?? n) <= n && n <= (a.age_max ?? n);
}

/** Javoblar uchun shakl holati: qaysi maydonlar koʻrinadi, nima yetishmaydi, natija va rejaga taklif.
    Yashirin maydon javobi tashlab yuboriladi. role berilsa, yetishmaydigan deb faqat shu rol soʻraydigan («asks») maydonlar sanaladi. */
const OTHER = /^(form|scr)\..+\.[^.]+$/;
const walk = (c: unknown, out: Set<string>): void => {
  if (Array.isArray(c)) { c.forEach(x => walk(x, out)); return; }
  if (c && typeof c === 'object') for (const [k, v] of Object.entries(c)) { if (k === 'field' && typeof v === 'string' && OTHER.test(v)) out.add(v); else walk(v, out); }
};
const refCache = new WeakMap<object, string[]>();
/** Поля других форм визита, на которые ссылаются условия этой формы. */
export function crossRefs(form: FormDesc): string[] {
  const hit = refCache.get(form);
  if (hit) return hit;
  const out = new Set<string>();
  for (const f of form.fields) walk([f.show_if, f.require_if], out);
  for (const r of form.result ?? []) walk(r.when, out);
  const list = [...out];
  refCache.set(form, list);
  return list;
}

/** Ответы других форм визита («<код формы>.<поле>») — на них могут ссылаться условия показа и обязательности. */
export function run(form: FormDesc, answers: Values, patient?: Values | null, role?: string | null, context?: Values | null): Run {
  const pat = patient ?? {};
  const visible: string[] = [], values: Values = { ...(context ?? {}) };
  const today = typeof values['ctx.today'] === 'string' ? values['ctx.today'] : localToday();
  const okRaw = answers['_ok'], ok = okRaw && typeof okRaw === 'object' && !Array.isArray(okRaw) ? (okRaw as Record<string, unknown>) : {};
  for (const f of form.fields) {
    if (f.retired) continue;
    if (f.show_if && !evaluate(f.show_if, values, pat)) continue;
    visible.push(f.code);
    if (Object.prototype.hasOwnProperty.call(answers, f.code) && answered(answers[f.code])) values[f.code] = answers[f.code];
  }
  const shown = new Set(visible);
  const missing: string[] = [], invalid: string[] = [], pending: string[] = [];
  for (const f of form.fields) {
    if (!shown.has(f.code) || f.type === 'section' || f.type === 'note' || f.type === 'calc') continue;
    const mine = role == null || !f.asks?.length || f.asks.includes(role);
    const needed = (f.required !== undefined ? f.required : f.type === 'yesno' || f.type === 'choice') || (f.require_if !== undefined && evaluate(f.require_if, values, pat));
    if (!Object.prototype.hasOwnProperty.call(values, f.code)) {
      if (needed && mine) missing.push(f.code);
      else if (needed) pending.push(f.code); // boshqa rol savoli: natija uning javobini kutadi
      continue;
    }
    const v = values[f.code];
    const codes = () => (f.options ?? []).map(o => o.code);
    if (f.type === 'yesno') { if (v !== 'yes' && v !== 'no') invalid.push(f.code); }
    else if (f.type === 'choice') { if (!codes().some(c => pyEq(c, v))) invalid.push(f.code); }
    else if (f.type === 'multi') { if (!Array.isArray(v) || v.some(x => !codes().some(c => pyEq(c, x)))) invalid.push(f.code); }
    else if (f.type === 'number') { if (typeof v !== 'number' || v < (f.min ?? v) || v > (f.max ?? v)) invalid.push(f.code); }
    else if (f.type === 'date') { if (!dateOk(f, v, today, pat)) invalid.push(f.code); }
    else if (f.type === 'text') { if (typeof v !== 'string' || [...v].length > (f.maxlen ?? TEXT_MAX)) invalid.push(f.code); }
  }
  const calc = calcAll(form, values, pat);
  Object.assign(values, calc); // jami ball va TVI natija qoidalariga {"calc": kod} sifatida koʻrinadi
  let found = checksOf(form, values, pat, ok);
  for (const c of found) if (c.level === 'block') for (const x of c.fields) if (!invalid.includes(x)) invalid.push(x);
  // Imkonsiz qiymat «qayta oʻlchandimi?» deb soʻralmaydi: avval u tuzatiladi.
  found = found.filter(c => c.level === 'block' || !c.fields.some(x => invalid.includes(x)));
  const unconfirmed = found.filter(c => c.level === 'confirm' && !c.confirmed).map(c => c.code);
  const abnormal = form.fields.filter(f => Object.prototype.hasOwnProperty.call(values, f.code) && f.normal !== undefined && !pyEq(values[f.code], f.normal)).map(f => f.code);
  // Natija qoidalari tartib bilan; birinchi mos kelgani ishlaydi.
  const settled = !missing.length && !invalid.length && !pending.length;
  const results = settled ? (form.result ?? []).filter(r => evaluate(r.when, values, pat)).slice(0, 1) : [];
  const waitRes = !settled && pending.length && !missing.length && !invalid.length && form.waiting_text ? [{ level: 'wait' as const, text: form.waiting_text }] : [];
  return {
    form: form.code, version: form.version, visible, missing, invalid, abnormal, complete: !missing.length && !invalid.length && !unconfirmed.length,
    checks: found, unconfirmed,
    waiting: pending.length > 0,
    results: [...results.map(r => ({ level: r.level, text: r.text })), ...waitRes], suggest: results.flatMap(r => r.suggest ?? []),
    calc,
  };
}

/* ── Hisoblanadigan maydon (calc): faqat koʻrsatish uchun. Server ularni saqlamaydi va shartlarda faqat CALCS dagilarni biladi. ── */
function formula(src: string, values: Values): number | null {
  const tokens = src.match(/\d+(?:\.\d+)?|[A-Za-z_]\w*|[-+*/^()]/g) ?? [];
  let i = 0, bad = false;
  const peek = () => tokens[i];
  function atom(): number {
    const tk = tokens[i++];
    if (tk === undefined) { bad = true; return 0; }
    if (tk === '(') { const v = sum(); if (tokens[i++] !== ')') bad = true; return v; }
    if (tk === '-') return -atom();
    if (/^\d/.test(tk)) return Number(tk);
    if (/^[A-Za-z_]/.test(tk)) { const v = values[tk]; if (typeof v !== 'number') bad = true; return typeof v === 'number' ? v : 0; }
    bad = true; return 0;
  }
  function power(): number { const b = atom(); if (peek() === '^') { i++; return b ** power(); } return b; }
  function product(): number {
    let v = power();
    for (;;) {
      const op = peek();
      if (op === '*') { i++; v *= power(); } else if (op === '/') { i++; const d = power(); if (d === 0) bad = true; else v /= d; } else return v;
    }
  }
  function sum(): number {
    let v = product();
    for (;;) { const op = peek(); if (op === '+') { i++; v += product(); } else if (op === '-') { i++; v -= product(); } else return v; }
  }
  const out = sum();
  return bad || i !== tokens.length || !Number.isFinite(out) ? null : out;
}

/** Javob ballari (server: engine.points). Ballsiz variant («bilmayman») — 0: jami pastki chegara boʻladi. */
export function points(field: Pick<Field, 'points'>, value: unknown): number | null {
  const pts = field.points;
  if (pts == null || value == null) return null;
  if (!Array.isArray(pts)) return Array.isArray(value) ? value.reduce((n: number, x) => n + (pts[String(x)] ?? 0), 0) : (pts[String(value)] ?? 0);
  for (const b of pts) {
    if (b.lt === undefined && b.lte === undefined) return b.p;
    if (typeof value === 'number' && (b.lt !== undefined ? value < b.lt : value <= (b.lte as number))) return b.p;
  }
  return null;
}

/** Barcha hisoblanadigan maydonlar (server: engine.calc_fields): avval formulalar, keyin jami ball. */
export function calcAll(form: FormDesc, values: Values, patient?: Values | null): Record<string, number> {
  const out: Record<string, number> = {};
  for (const f of form.fields) if (f.type === 'calc' && !f.score) { const v = calcValue(f, values); if (v != null) out[f.code] = v; }
  for (const f of form.fields) {
    if (f.type !== 'calc' || !f.score) continue;
    const both: Values = { ...values, ...out };
    let total: number | null = 0;
    for (const g of form.fields) if (g.points && Object.prototype.hasOwnProperty.call(both, g.code)) total += points(g, both[g.code]) ?? 0;
    for (const [key, bands] of Object.entries(f.score.patient ?? {})) {
      const p = points({ points: bands }, (patient ?? {})[key]);
      if (p == null) { total = null; break; }
      total += p;
    }
    if (total != null) out[f.code] = total;
  }
  return out;
}

export function calcValue(field: Field, values: Values): number | null {
  const known = CALCS[field.code];
  if (known) { try { const v = known(values); return typeof v === 'number' ? v : null; } catch { return null; } }
  if (!field.formula) return null;
  const v = formula(field.formula, values);
  return v == null ? null : Math.round(v * 100) / 100;
}
