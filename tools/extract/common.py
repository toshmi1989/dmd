import json, os, sys
from translit import lat, has_cyr
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
J = lambda n: json.load(open(os.path.join(HERE, n), encoding='utf-8'))
M, SCR, CARE, AUSC, ABBR, EXAM, APPL, EX2, LAB, I = J('main.json'), J('scr.json'), J('care.json'), J('ausc.json'), J('abbr.json'), J('exam.json'), J('appl.json'), J('exam2.json'), J('lab.json'), J('I.json')
SAME = []      # пары, где узбекский текст совпал с русским (не переведено в Прототипе)
WORDS = {}     # все узбекские слова: кириллица → латиница (для выборочной проверки)
def _reg(uz, ru):
    if uz == ru and has_cyr(uz) and len(uz.split()) >= 2: SAME.append(ru)
    for w in uz.replace('/', ' ').replace(',', ' ').split():
        if has_cyr(w): WORDS[w] = lat(w)
def T(pair):
    """'uz|ru' → {ru, uz(латиница)}"""
    if '|' in pair: uz, ru = pair.split('|', 1)
    else: uz = ru = pair
    _reg(uz, ru)
    return {'ru': ru, 'uz': lat(uz)}
def TR(ru, uz):
    _reg(uz, ru)
    return {'ru': ru, 'uz': lat(uz)}
def TI(key): return T(I[key])
ru = lambda pair: pair.split('|', 1)[-1]
NURSE, DOC = 'role.nurse', 'role.family_doctor'
def opts(pairs, codes, levels=None):
    assert len(pairs) == len(codes), (pairs, codes)
    out = []
    for i, (p, c) in enumerate(zip(pairs, codes)):
        o = {'code': c, 'label': T(p)}
        if levels and levels[i]: o['level'] = levels[i]
        out.append(o)
    return out
def fld(code, typ, label, by=NURSE, **kw):
    f = {'code': code, 'type': typ, 'label': label}
    f.update({k: v for k, v in kw.items() if v is not None})
    if typ not in ('section', 'note', 'calc'):
        f['asks'] = [by]
        if by == NURSE: f['sees'] = [DOC]
    return f
FILES = {}
def save(kind_dir, d):
    FILES[d['code']] = (kind_dir, d)
def flush():
    for code, (kd, d) in FILES.items():
        os.makedirs(os.path.join(OUT, kd), exist_ok=True)
        json.dump(d, open(os.path.join(OUT, kd, code + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
NYU = ['Йўқ|Нет', 'Ҳа|Да', 'Номаълум|Неизвестно']
NYU_C = ['no', 'yes', 'unknown']
PROTO = 'Прототип'
def basis(state, note, act=None, ref=None):
    b = {'state': state}
    if act: b['act'] = act
    if ref: b['ref'] = ref
    b['note'] = note
    return b
O175 = 'Приказ МЗ № 175 от 20.06.2025'
