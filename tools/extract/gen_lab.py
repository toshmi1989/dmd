"""Каталог лаборатории (dict.lab.catalog) из Прототипа: 64 исследования, параметры с единицами, референсами по полу, LOINC/UCUM, пробирки, подготовка пациента.

Запуск: python3 gen_lab.py [путь к 20-labdata.js]  — пишет descriptions/dict/dict.lab.catalog.json. Узбекский текст — латиницей (translit.py).
Референсы, сроки годности и сроки выполнения — рабочие значения Прототипа, не утверждённый норматив (так сказано в самом файле данных).
"""
import json, os, subprocess, sys
from translit import lat

SRC = sys.argv[1] if len(sys.argv) > 1 else '/home/user/uzi/dmed/src/20-labdata.js'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'descriptions', 'dict', 'dict.lab.catalog.json')
data = json.loads(subprocess.check_output(['node', '-e', f'global.window={{}}; require({json.dumps(SRC)}); process.stdout.write(JSON.stringify(window.LABDATA))']))
UNITS = {'×10¹²/л': '×10¹²/L', '×10⁶/л': '×10⁶/L', '×10⁶/мл': '×10⁶/mL', '×10⁹/л': '×10⁹/L', 'Ед/л': 'U/L', 'Ед/мл': 'U/mL', 'МЕ/л': 'IU/L', 'МЕ/мл': 'IU/mL',
         'в 1 мл': '1 mL da', 'в п/з': 'koʻrish maydonida', 'г/л': 'g/L', 'мМЕ/л': 'mIU/L', 'мг/л': 'mg/L', 'мин': 'min', 'мкг/мл': 'µg/mL', 'мкмоль/л': 'µmol/L', 'мл': 'mL',
         'мл/мин/1,73 м²': 'mL/min/1,73 m²', 'мм рт. ст.': 'mm Hg', 'мм/ч': 'mm/h', 'ммоль/л': 'mmol/L', 'нг/л': 'ng/L', 'нг/мл': 'ng/mL', 'пг': 'pg', 'пмоль/л': 'pmol/L', 'с': 's', 'фл': 'fL'}
T = lambda p: {'ru': p[0], 'uz': lat(p[1])}
CATS = {'hem': ('Гематология', 'Gematologiya'), 'gen': ('Общеклинические', 'Umumklinik'), 'coag': ('Коагулология', 'Koagulologiya'), 'bio': ('Биохимия', 'Biokimyo'),
        'ifa': ('Иммуноферментный анализ', 'Immunoferment tahlil'), 'inf': ('Инфекции', 'Infeksiyalar'), 'uro': ('Мочеполовая сфера', 'Siydik-tanosil sohasi'), 'oth': ('Прочее', 'Boshqa')}

def ref(r):
    out = {}
    for k in ('lo', 'hi'):
        if k in r: out[k] = r[k]
    for s in ('m', 'f'):
        if s in r: out[s] = {k: v for k, v in r[s].items()}
    if 'sel' in r: out['sel'] = [{'code': c, 'title': T(t), 'normal': bool(n)} for c, t, n in r['sel']]
    if r.get('txt'): out['text_only'] = True
    return out

items = []
for t in data['LAB']:
    it = {'code': t['id'], 'cat': t['cat'], 'title': T(t['name']), 'levels': t['a'], 'material': T(t['mat']), 'tube': t['tube'], 'prep': t['prep'],
          'tat': T(t['tat']), 'tat_hours': t['tatH'], 'valid_days': t['val'], 'params': []}
    if t.get('s'): it['also_at'] = t['s']
    if t.get('panel'): it['panel_loinc'] = t['panel'][0]
    if t.get('note'): it['note'] = T(t['note'])
    for p in t['p']:
        q = {'code': p['id'], 'title': T(p['name']), 'unit': UNITS.get(p['unit'], p['unit']), 'ucum': p['ucum'], 'ref': ref(p['ref'])}
        if p.get('loinc'): q['loinc'] = p['loinc']
        if p.get('dp') is not None: q['decimals'] = p['dp']
        if p.get('calc'): q['calc'] = p['calc']
        if p.get('noflag'): q['noflag'] = True
        if p.get('rt'): q['ref_text'] = T(p['rt'])
        if p.get('note'): q['note'] = T(p['note'])
        it['params'].append(q)
    items.append(it)

doc = {'code': 'dict.lab.catalog', 'version': 1, 'title': {'ru': 'Каталог лабораторных исследований', 'uz': 'Laboratoriya tekshiruvlari katalogi'},
       'basis': {'state': 'undetermined', 'note': 'Содержание — из Прототипа (20-labdata.js): 64 исследования по уровням помощи (ВМ № 382, приказ МЗ № 41), параметры, референсы по полу, LOINC/UCUM. Референсные значения, сроки выполнения и действия результата — рабочие значения Прототипа, не утверждённый норматив; их утверждает клиницист через конструктор.'},
       'categories': [{'code': c, 'title': {'ru': r, 'uz': u}} for c, (r, u) in CATS.items()],
       'levels': [{'code': c, 'title': T(data['LVN'][c])} for c in data['LV']],
       'tubes': {c: {'color': v['c'], 'blood': bool(v.get('b')), 'short': T(v['s']), 'note': T(v['n'])} for c, v in data['LT'].items()},
       'preps': {c: T(v) for c, v in data['LP'].items()},
       # Код назначения врача → исследования каталога (старые коды Прототипа); «lc_<код>» — это исследование каталога с тем же кодом. Без записи здесь — свободный текстовый результат.
       'order_map': {'oak': ['cbc'], 'oam': ['ua'], 'glu': ['glu'], 'glupp': ['glupp'], 'hba1c': ['hba1c'], 'lip': ['lipid'], 'creat': ['egfr'], 'liver': ['alt', 'ast', 'bili'], 'tsh': ['thy'], 'crp': ['crp'], 'uric': ['urate'], 'elec': ['lytes', 'ca']},
       # Уровень помощи учреждения по типу узла структуры (ВМ № 382): определяет, делается ли исследование на месте.
       'node_levels': {'branch': 'ОШП', 'clinic1': 'ОП', 'clinic2': 'ОП', 'hospital': 'ТМШ'},
       'items': items}
json.dump(doc, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(items), 'tests,', sum(len(i['params']) for i in items), 'params ->', os.path.relpath(OUT))
