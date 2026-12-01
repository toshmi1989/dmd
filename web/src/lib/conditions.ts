/* Shartlar ijrochisi: server/dmd/modules/forms/engine.py::evaluate ning aynan ko‘chirmasi.
   Ikkala ijrochi descriptions/vectors/conditions.json dagi barcha vektorlarda bir xil javob berishi shart
   (docs/01-stack.md, 2.1). Python semantikasi saqlangan: javob berilmagan maydon hech narsaga teng emas;
   turi mos kelmagan taqqoslash (Python TypeError) — false. */

export type Json = null | boolean | number | string | Json[] | { [k: string]: Json };
export type Values = Record<string, Json | undefined>;
export type Cond = { [k: string]: Json };

const OP_NAMES = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'filled', 'prefix'] as const;
type Op = (typeof OP_NAMES)[number];

/** Python TypeError o‘rniga. */
class PyTypeError extends Error {}

const isNum = (v: unknown): v is number | boolean => typeof v === 'number' || typeof v === 'boolean';
const isObj = (v: unknown): v is { [k: string]: Json } => typeof v === 'object' && v !== null && !Array.isArray(v);

/** Python `==`: son va mantiqiy qiymat o‘zaro taqqoslanadi (True == 1), ro‘yxat va lug‘at — tarkibi bo‘yicha. */
export function pyEq(a: unknown, b: unknown): boolean {
  if (a == null || b == null) return a == null && b == null;
  if (isNum(a) && isNum(b)) return Number(a) === Number(b);
  if (typeof a === 'string' && typeof b === 'string') return a === b;
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((x, i) => pyEq(x, b[i]));
  if (isObj(a) && isObj(b)) {
    const ka = Object.keys(a);
    return ka.length === Object.keys(b).length && ka.every(k => k in b && pyEq(a[k], b[k]));
  }
  return false;
}

/** Python tartib taqqoslashi: -1 / 0 / 1; turlar mos kelmasa — PyTypeError. */
function pyCmp(a: unknown, b: unknown): number {
  if (isNum(a) && isNum(b)) {
    const x = Number(a), y = Number(b);
    return x < y ? -1 : x > y ? 1 : x === y ? 0 : NaN;
  }
  if (typeof a === 'string' && typeof b === 'string') {
    // Python satrlarni kod nuqtalari bo‘yicha taqqoslaydi.
    const x = Array.from(a), y = Array.from(b);
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      const d = x[i]!.codePointAt(0)! - y[i]!.codePointAt(0)!;
      if (d) return d < 0 ? -1 : 1;
    }
    return x.length === y.length ? 0 : x.length < y.length ? -1 : 1;
  }
  if (Array.isArray(a) && Array.isArray(b)) {
    for (let i = 0; i < Math.min(a.length, b.length); i++) {
      if (!pyEq(a[i], b[i])) return pyCmp(a[i], b[i]);
    }
    return a.length === b.length ? 0 : a.length < b.length ? -1 : 1;
  }
  throw new PyTypeError('unorderable');
}

/** Python `a in b`. */
function pyIn(a: unknown, b: unknown): boolean {
  if (Array.isArray(b)) return b.some(x => pyEq(a, x));
  if (typeof b === 'string') {
    if (typeof a !== 'string') throw new PyTypeError('in <string> requires string');
    return b.includes(a);
  }
  if (isObj(b)) {
    if (typeof a === 'string') return Object.prototype.hasOwnProperty.call(b, a);
    if (Array.isArray(a) || isObj(a)) throw new PyTypeError('unhashable');
    return false;
  }
  throw new PyTypeError('not iterable');
}

const OPS: Record<Op, (a: unknown, b: unknown) => boolean> = {
  eq: (a, b) => pyEq(a, b),
  ne: (a, b) => !pyEq(a, b),
  gt: (a, b) => a != null && pyCmp(a, b) > 0,
  gte: (a, b) => a != null && pyCmp(a, b) >= 0,
  lt: (a, b) => a != null && pyCmp(a, b) < 0,
  lte: (a, b) => a != null && pyCmp(a, b) <= 0,
  in: (a, b) => pyIn(a, b),
  contains: (a, b) => Array.isArray(a) && a.some(x => pyEq(x, b)), // «tanlanganlar orasida» — bir nechta javobli maydon uchun
  filled: (a, b) => !(a == null || a === '' || (Array.isArray(a) && a.length === 0)) === b, // «maydon toʻldirilgan» (true) / «toʻldirilmagan» (false)
  // «kod … bilan boshlanadi»: MKB kodlari roʻyxati uchun (I1 — I10–I15 ning istalgani); b — bitta prefiks yoki roʻyxat
  prefix: (a, b) => (Array.isArray(a) ? a : [a]).some(x => (Array.isArray(b) ? b : [b]).some(p => String(x).startsWith(String(p)))),
};

/** Python truthiness. */
const truthy = (v: unknown): boolean =>
  !(v == null || v === false || v === 0 || v === '' || (Array.isArray(v) && !v.length) || (isObj(v) && !Object.keys(v).length));

/** Python round(x, 1): ikkilik sonning aniq o‘nlik qiymati bo‘yicha, teng masofada — juft raqamga. */
export function pyRound1(x: number): number {
  if (!Number.isFinite(x)) return x;
  const exact = Math.abs(x).toFixed(60);
  const dot = exact.indexOf('.');
  const tail = exact.slice(dot + 2);
  if (/^50*$/.test(tail)) {
    const first = Number(exact[dot + 1]);
    const base = Number(exact.slice(0, dot + 2));
    const r = first % 2 === 0 ? base : Number((base + 0.1).toFixed(1));
    return Math.sign(x) * r;
  }
  return Number(x.toFixed(1));
}

function bmi(v: Values): number | null {
  const h = v['height'], w = v['weight'];
  if (!truthy(h) || !truthy(w)) return null;
  if (!isNum(h) || !isNum(w)) throw new TypeError('bmi: height va weight son bo‘lishi kerak');
  return pyRound1(Number(w) / (Number(h) / 100) ** 2);
}

export const CALCS: Record<string, (v: Values) => Json> = { bmi };

const has = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);

/** Shart: all / any / not / {field|calc|patient: …, <operator>: qiymat}. Javob berilmagan maydon hech narsaga teng emas. */
export function evaluate(cond: Cond, values: Values, patient?: Values | null): boolean {
  if (has(cond, 'all')) return (cond['all'] as Cond[]).every(c => evaluate(c, values, patient));
  if (has(cond, 'any')) return (cond['any'] as Cond[]).some(c => evaluate(c, values, patient));
  if (has(cond, 'not')) return !evaluate(cond['not'] as Cond, values, patient);
  if (has(cond, 'count')) { // «kamida N tasi»: nechta shart bajarilgan
    const n = (cond['count'] as Cond[]).filter(c => evaluate(c, values, patient)).length;
    const cop = OP_NAMES.find(k => has(cond, k))!;
    return OPS[cop](n, cond[cop]);
  }
  let left: Json | undefined;
  if (has(cond, 'field')) {
    left = values[cond['field'] as string];
  } else if (has(cond, 'calc')) {
    const name = cond['calc'] as string; // hisoblab qo‘yilgan qiymat borligicha olinadi; bo‘lmasa formula bo‘yicha
    left = has(values, name) ? values[name] : has(CALCS, name) ? CALCS[name]!(values) : null;
  } else {
    if (!has(cond, 'patient')) throw new Error('shartda field, calc yoki patient yo‘q');
    left = (patient ?? {})[cond['patient'] as string];
  }
  const op = Object.keys(cond).find((k): k is Op => (OP_NAMES as readonly string[]).includes(k));
  if (!op) throw new Error('shartda operator yo‘q');
  if (left == null && op !== 'ne' && op !== 'filled') return false;
  try {
    return OPS[op](left, cond[op]);
  } catch (e) {
    if (e instanceof PyTypeError) return false;
    throw e;
  }
}
