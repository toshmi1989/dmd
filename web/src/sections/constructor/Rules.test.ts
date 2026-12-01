import { readdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { buildCond, parseCond } from './CondEdit';
import { ruleHelpers } from './Rules';

const dir = fileURLToPath(new URL('../../../../descriptions/rules/', import.meta.url));
const rules = readdirSync(dir).filter(f => f.endsWith('.json')).map(f => JSON.parse(readFileSync(dir + f, 'utf8')));

describe('tavsiya qoidalari muharriri', () => {
  it('har bir haqiqiy qoidaning takliflari oʻqiladi va oʻzgarishsiz qaytariladi', () => {
    for (const r of rules) {
      const items = ruleHelpers.itemsOf(r);
      const back = ruleHelpers.thenOf(items, r.then);
      const norm = (then: Record<string, unknown>[]) => JSON.stringify(then.flatMap(a => Object.entries(a)).sort());
      expect(norm(back), r.code).toBe(norm(r.then));
    }
  });
  it('har bir qoidaning sharti muharrirda buzilmaydi', () => {
    for (const r of rules) expect(buildCond(parseCond(r.when)), r.code).toEqual(r.when);
  });
});
