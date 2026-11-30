/* Maʼlumotnoma jadvali: CSV eksport va import (ТЗ 6.2.3). Import mavjud yozuvlarni yangilaydi va yangilarini qoʻshadi; CSVda boʻlmagan yozuvlar oʻchirilmaydi. */
export type DictRow = { code: string; title?: { ru?: string; uz?: string } } & Record<string, unknown>;

const esc = (v: unknown, d: string) => { const s = v === undefined || v === null ? '' : String(v); return /["\n\r]/.test(s) || s.includes(d) ? `"${s.replace(/"/g, '""')}"` : s; };

/** Ustunlar: code, ru, uz va birinchi qatordagi sonli / mantiqiy maydonlar. */
export const csvColumns = (rows: DictRow[]): string[] => ['code', 'ru', 'uz', ...Object.keys(rows[0] ?? {}).filter(k => ['number', 'boolean'].includes(typeof rows[0]![k]))];

export function toCsv(rows: DictRow[], delimiter = ';'): string {
  const cols = csvColumns(rows);
  const cell = (r: DictRow, c: string) => (c === 'code' ? r.code : c === 'ru' ? r.title?.ru : c === 'uz' ? r.title?.uz : r[c]);
  return [cols.join(delimiter), ...rows.map(r => cols.map(c => esc(cell(r, c), delimiter)).join(delimiter))].join('\n');
}

export function parseCsv(text: string): string[][] {
  const clean = text.replace(/^﻿/, '');
  const first = clean.split(/\r?\n/, 1)[0] ?? '';
  const d = [';', '\t', ','].reduce((best, x) => (first.split(x).length > first.split(best).length ? x : best), ';');
  const out: string[][] = [];
  let row: string[] = [], cur = '', q = false;
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i]!;
    if (q) { if (ch === '"' && clean[i + 1] === '"') { cur += '"'; i++; } else if (ch === '"') q = false; else cur += ch; }
    else if (ch === '"') q = true;
    else if (ch === d) { row.push(cur); cur = ''; }
    else if (ch === '\n' || ch === '\r') { if (ch === '\r' && clean[i + 1] === '\n') i++; row.push(cur); out.push(row); row = []; cur = ''; }
    else cur += ch;
  }
  if (cur !== '' || row.length) { row.push(cur); out.push(row); }
  return out.filter(r => r.some(x => x.trim() !== ''));
}

export type ImportResult = { rows: DictRow[]; updated: number; added: number; errors: string[] };

export function importCsv(text: string, existing: DictRow[]): ImportResult {
  const [head, ...lines] = parseCsv(text);
  const errors: string[] = [];
  if (!head || !head.includes('code')) return { rows: existing, updated: 0, added: 0, errors: ['code'] };
  const sample: DictRow = existing[0] ?? { code: '' };
  const byCode = new Map(existing.map(r => [r.code, r]));
  const rows: DictRow[] = existing.map(r => ({ ...r, ...(r.title ? { title: { ...r.title } } : {}) }));
  const idx = new Map(rows.map((r, i) => [r.code, i]));
  let updated = 0, added = 0;
  const seen = new Set<string>();
  lines.forEach((cells, n) => {
    const rec: Record<string, string> = Object.fromEntries(head.map((h, i) => [h.trim(), (cells[i] ?? '').trim()]));
    const code = rec['code'];
    if (!code) { errors.push(`#${n + 2}`); return; }
    if (seen.has(code)) { errors.push(`${code}: ×2`); return; }
    seen.add(code);
    const apply = (base: DictRow): DictRow => {
      const out: DictRow = { ...base, code };
      if ('ru' in rec || 'uz' in rec) out.title = { ...(base.title ?? {}), ...('ru' in rec ? { ru: rec['ru'] } : {}), ...('uz' in rec ? { uz: rec['uz'] } : {}) };
      for (const k of Object.keys(sample)) if (k !== 'code' && k !== 'title' && k in rec) {
        const t = typeof sample[k];
        if (t === 'number') { const v = Number(rec[k]!.replace(',', '.')); if (Number.isNaN(v)) errors.push(`${code}.${k}`); else out[k] = v; }
        else if (t === 'boolean') out[k] = ['true', '1', 'da', 'yes', 'ha'].includes(rec[k]!.toLowerCase());
      }
      return out;
    };
    if (byCode.has(code)) { rows[idx.get(code)!] = apply(rows[idx.get(code)!]!); updated++; }
    else { rows.push(apply(Object.fromEntries(Object.keys(sample).map(k => [k, typeof sample[k] === 'number' ? 0 : typeof sample[k] === 'boolean' ? false : ''])) as DictRow)); added++; }
  });
  return { rows, updated, added, errors };
}
