import { describe, expect, it } from 'vitest';
import { importCsv, parseCsv, toCsv, type DictRow } from './csv';

const rows: DictRow[] = [{ code: 'a', title: { ru: 'One; "first"', uz: 'Bir' }, price: 10, on: true }, { code: 'b', title: { ru: 'Two', uz: 'Ikki' }, price: 20, on: false }];

describe('csv', () => {
  it('eksport va import aylanma: oʻzgarishsiz', () => {
    const r = importCsv(toCsv(rows), rows);
    expect(r.rows).toEqual(rows);
    expect(r.updated).toBe(2);
    expect(r.added).toBe(0);
  });
  it('Excel nuqtali vergul va BOM, tirnoqli qiymatlar', () => {
    expect(parseCsv('﻿code;ru\r\na;"x;y ""z"""\r\n')).toEqual([['code', 'ru'], ['a', 'x;y "z"']]);
  });
  it('yangilaydi, qoʻshadi, CSVda boʻlmaganini oʻchirmaydi', () => {
    const r = importCsv('code;ru;uz;price;on\na;Uno;Bir;11,5;0\nc;Tres;Uch;30;1', rows);
    expect(r.rows.map(x => x.code)).toEqual(['a', 'b', 'c']);
    expect(r.rows[0]).toMatchObject({ title: { ru: 'Uno', uz: 'Bir' }, price: 11.5, on: false });
    expect(r.rows[2]).toMatchObject({ code: 'c', price: 30, on: true });
    expect([r.updated, r.added]).toEqual([1, 1]);
  });
  it('xatolar: kod yoʻq, takror, son emas', () => {
    expect(importCsv('ru\nx', rows).errors).toEqual(['code']);
    const r = importCsv('code;price\na;abc\na;1\n;5', rows);
    expect(r.errors).toEqual(['a.price', 'a: ×2', '#4']);
  });
});
