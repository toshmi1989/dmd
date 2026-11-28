import sys, glob, json, os
sys.path.insert(0, '/home/user/dmd/server')
import common, gen_forms, gen_doctor, gen_dicts, gen_rules, gen_cards
from dmd.modules.registry import service as r
from dmd.modules.forms import engine
bad = 0
for code, (kd, d) in common.FILES.items():
    e = r.validate(d)
    if e: bad += 1; print('INVALID', code, e[:5])
fails = 0; n = 0
for d in gen_rules.RULES:
    for t in d['tests']:
        n += 1
        got = engine.evaluate(d['when'], t['given'], t.get('patient'))
        if got is not t['expect']: fails += 1; print('TEST FAIL', d['code'], t, got)
print('files', len(common.FILES), 'invalid', bad, 'rule tests', n, 'fails', fails)
if not bad and not fails:
    common.flush()
    json.dump({'same': sorted(set(common.SAME)), 'words': common.WORDS}, open(os.path.join(common.HERE, 'translit_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    kinds = {}
    for code, (kd, d) in common.FILES.items(): kinds[kd] = kinds.get(kd, 0) + 1
    print(kinds)
