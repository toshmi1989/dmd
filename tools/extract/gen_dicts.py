import re
from common import *
from gen_doctor import FC, FAC, facets_of
WORK = lambda src, extra='': basis('undetermined', f'Содержание — из Прототипа ({src}). Основание в dmed/norms не выписано. {extra}'.strip())

# ---------- dict.redflags ----------
items = []
for f in M['TRI']:
    it = {'code': f[0], 'field': 'rf_' + f[0], 'title': T(f[1])}
    if len(f) > 2 and f[2] == 'F': it.update({'sex': 'f', 'age_min': 15, 'age_max': 49})
    items.append(it)
save('dict', {'code': 'dict.redflags', 'version': 1, 'title': TR('Красные флаги', 'Хавфли белгилар'),
  'basis': WORK('осн. скрипт: TRI; 90-exam.js стр. 40 и осн. скрипт стр. 1046 — «беременность» только женщинам 15–49 лет'),
  'form': 'form.nurse.triage', 'answers': [{'code': 'no', 'title': T('Йўқ|Нет')}, {'code': 'yes', 'title': T('Бор|Есть'), 'level': 'danger'}, {'code': 'na', 'title': T('Баҳоланмаган|Не оценено')}],
  'items': items})

# ---------- dict.urgency ----------
save('dict', {'code': 'dict.urgency', 'version': 1, 'title': TR('Срочность и маршрутизация', 'Шошилинчлик ва йўналтириш'),
  'basis': WORK('осн. скрипт: URG, NROUTE'),
  'items': [{'code': c, 'title': T(t)} for c, t in zip(['normal', 'urgent', 'emergency'], M['URG'])],
  'routes': [{'code': c, 'title': T(t), **({'urgency': u} if u else {})} for c, t, u in zip(['doctor', 'urgent', 'emergency', 'other'], M['NROUTE'], ['normal', 'urgent', 'emergency', None])]})

# ---------- dict.vitals.norms ----------
Rr = {'sys': [90, 180, None, 140], 'dia': [50, 110, None, 90], 'hr': [40, 130, 50, 100], 'rr': [8, 30, 12, 20], 'temp': [35, 39.5, None, 37.5], 'spo2': [92, None, 95, None], 'glu': [3, 16.7, 3.9, 7.8]}
VT = {'sys': TI('sys'), 'dia': TI('dia'), 'hr': TR('Пульс', 'Пульс сони'), 'rr': TR('ЧДД', 'НОС'), 'temp': TR('Температура', 'Ҳарорат'), 'spo2': TR('SpO₂', 'SpO₂'), 'glu': TR('Глюкоза', 'Глюкоза')}
FIELD = {'sys': 'form.nurse.vitals.sys', 'dia': 'form.nurse.vitals.dia', 'hr': 'form.nurse.vitals.hr', 'rr': 'form.nurse.vitals.rr', 'temp': 'form.nurse.vitals.temp', 'spo2': 'form.nurse.vitals.spo2', 'glu': 'form.nurse.glucose.glu'}
def lim(r):
    d = {}
    for k, v in zip(['danger_lt', 'danger_gte', 'warn_lt', 'warn_gte'], r):
        if v is not None: d[k] = v
    return d
HRb = [[100, 160], [90, 150], [80, 140], [70, 120], [60, 110]]; RRb = [[30, 60], [24, 40], [22, 34], [18, 30], [12, 20]]
BANDS = [(0, 1), (1, 3), (3, 6), (6, 12), (12, 18)]
save('dict', {'code': 'dict.vitals.norms', 'version': 1, 'title': TR('Нормы жизненно важных показателей', 'Ҳаётий муҳим кўрсаткичлар меъёрлари'),
  'basis': basis('undetermined', 'Взрослые — таблица R функции vcrit и vitHint0 основного скрипта Прототипа. Дети — 95-screening.js стр. 389–404; комментарий кода: «guidelines, to be verified by the clinicians». Рабочие значения, не утверждённый норматив.'),
  'adult': {'age_min': 18,
    'items': [{'code': k, 'title': VT[k], 'field': FIELD[k], **lim(Rr[k])} for k in Rr],
    'bp_grades': [
      {'code': 'low', 'title': TI('vhLow'), 'level': 'warn', 'sys_lt': 90},
      {'code': 'normal', 'title': TI('vhN'), 'level': 'ok', 'sys_lt': 140, 'dia_lt': 90},
      {'code': 'grade1', 'title': TI('vh1'), 'level': 'warn', 'sys_gte': 140, 'dia_gte': 90},
      {'code': 'grade2', 'title': TI('vh2'), 'level': 'warn', 'sys_gte': 160, 'dia_gte': 100},
      {'code': 'grade3', 'title': TI('vh3'), 'level': 'danger', 'sys_gte': 180, 'dia_gte': 110}],
    'bp_grades_note': 'Степень — наибольшая из подходящих: порог по систолическому ИЛИ по диастолическому (vitHint0). «Низкое» — только если не подошла ни одна степень.',
    'hints': [{'code': 'tachycardia', 'title': TI('vhTachy'), 'field': 'hr', 'gt': 100}, {'code': 'bradycardia', 'title': TI('vhBrady'), 'field': 'hr', 'lt': 50},
              {'code': 'low_spo2', 'title': TR('SpO₂ <95%', 'SpO₂ <95%'), 'field': 'spo2', 'lt': 95}, {'code': 'fever', 'title': TI('vhFever'), 'field': 'temp', 'gte': 38}]},
  'child': {'age_max': 17,
    'bands': [{'code': f'age_{a}_{b}', 'title': TR(f'{a}–{b} лет' if a else 'до 1 года', f'{a}–{b} ёш' if a else '1 ёшгача'), 'age_from': a, 'age_to': b, 'hr': {'min': HRb[i][0], 'max': HRb[i][1]}, 'rr': {'min': RRb[i][0], 'max': RRb[i][1]}} for i, (a, b) in enumerate(BANDS)],
    'bands_note': 'age_from включительно, age_to не включительно (полных лет).',
    'sys': {'min_formula': 'max(70, 70 + 2 × возраст в годах)', 'max': [{'age_lt': 13, 'value': 120}, {'age_gte': 13, 'value': 130}]},
    'dia': {'min': 40, 'max': 80},
    'levels': {'warn': 'значение ниже min или выше max', 'danger': 'значение ниже min × 0,8 или выше max × 1,25'},
    'other': 'Температура, SpO₂, глюкоза у детей оцениваются по взрослой таблице (в Прототипе детских границ нет).'},
  'bmi': {'adult': [{'code': c, 'title': TI(k), **b} for c, k, b in [('under', 'bc1', {'lt': 18.5}), ('normal', 'bc2', {'gte': 18.5, 'lt': 25}), ('over', 'bc3', {'gte': 25, 'lt': 30}), ('obese1', 'bc4', {'gte': 30, 'lt': 35}), ('obese2', 'bc5', {'gte': 35, 'lt': 40}), ('obese3', 'bc6', {'gte': 40})]],
          'child_note': 'Дети: по перцентильным таблицам ВОЗ, оценивает врач (в Прототипе расчёта нет).'}})

# ---------- dict.anthropometry.schedule (решение заказчика: по ТЗ) ----------
SCH = [(0, 12, 1, 'до 1 года — ежемесячно', '1 ёшгача — ҳар ойда', 'm0_12'), (12, 36, 3, 'от 1 года до 3 лет — раз в 3 месяца', '1 ёшдан 3 ёшгача — ҳар 3 ойда', 'm12_36'),
       (36, 84, 6, 'от 3 до 7 лет — раз в 6 месяцев', '3 ёшдан 7 ёшгача — ҳар 6 ойда', 'm36_84'), (84, None, 12, 'с 7 лет — раз в год', '7 ёшдан — йилига бир марта', 'm84')]
save('dict', {'code': 'dict.anthropometry.schedule', 'version': 1, 'title': TR('Периодичность антропометрии по возрасту', 'Ёш бўйича антропометрия даврийлиги'),
  'basis': basis('institution_decision', 'Решение заказчика от 28.11.2026: по ТЗ (docs/03-tz-addenda.md, п. 1), а не по коду Прототипа. Прототип (99-zcare.js, anthPeriod): первые 30 дней — каждые 15 дней; до 12 мес — 1; до 36 мес — 3; до 60 мес — 6; далее 12.'),
  'form': 'form.nurse.anthropometry',
  'items': [{'code': c, 'title': TR(r, u), 'age_months_from': a, **({'age_months_to': b} if b else {}), 'period_months': p} for a, b, p, r, u, c in SCH]})

# ---------- dict.complaints ----------
save('dict', {'code': 'dict.complaints', 'version': 1, 'title': TR('Жалобы по системам с уточнениями', 'Тизимлар бўйича шикоятлар ва аниқлаштиришлар'),
  'basis': WORK('осн. скрипт: CSYS, CMAP, FACETS, CFACETS, F_COMMON, NO_COMMON, C2O'),
  'form': 'form.doctor.complaints',
  'common_facets': M['F_COMMON'],
  'facets': [{'code': k, 'title': T(v[0]), 'options': [{'code': c, 'title': T(o)} for c, o in zip(FC[k], v[1])],
              **({'depends_on': {'facet': v[2], 'option': FC[v[2]][[ru(x) for x in FAC[v[2]][1]].index(ru(v[3]))]}} if len(v) > 2 else {})} for k, v in FAC.items()],
  'items': [{'code': s[0], 'title': T(s[1]), **({'sex': 'f'} if len(s) > 3 and s[3] == 'F' else {}), 'objective_systems': M['C2O'].get(s[0], []),
             'complaints': [{'code': c, 'title': T(l), 'field': c, 'facets': facets_of(c)} for c, l in s[2]]} for s in M['CSYS']]})

# ---------- dict.icd10 ----------
icd = [l.split('|', 1) for l in M['ICDTXT'].split('\n') if l.strip()]
save('dict', {'code': 'dict.icd10', 'version': 1, 'title': TR('МКБ-10: рабочее подмножество Прототипа', 'ХКТ-10: Прототипнинг ишчи тўплами'),
  'basis': basis('undetermined', 'Осн. скрипт: ICDTXT. Не полный классификатор: рабочее подмножество. Названия только на русском — узбекских в Прототипе нет. Записи с "amb": true — амбулаторные формулировки (AMB), которых нет в ICDTXT: у них есть и узбекское название; на их коды ссылаются подсказки диагноза.'),
  'items': [{'code': c, 'title': {'ru': t}} for c, t in icd] + [{'code': a[0], 'title': T(a[1]), 'amb': True} for a in M['AMB'] if a[0] not in {c for c, _ in icd}]})
ICD_CODES = {c for c, _ in icd} | {a[0] for a in M['AMB']}

# ---------- dict.dx.sex ----------
MALE = ['N4', 'N50', 'N51', 'C60', 'C61', 'C62', 'C63', 'D29', 'D40', 'E29', 'Z12.5']
FEM = ['O', 'N7', 'N8'] + [f'N9{i}' for i in range(9)] + [f'C5{i}' for i in range(1, 9)] + [f'D2{i}' for i in range(5, 9)] + ['D39', 'E28'] + [f'Z3{i}' for i in (2, 3, 4, 5, 6, 7, 9)] + ['Z01.4', 'Z12.4']
MRE, FRE = re.compile(r'^(N4[0-9]|N5[01]|C6[0-3]|D29|D40|E29|Z12\.5)'), re.compile(r'^(O\d\d|N7\d|N8\d|N9[0-8]|C5[1-8]|D2[5-8]|D39|E28|Z3[2-79]|Z01\.4|Z12\.4)')
for c, _ in icd:     # сверка: развёрнутые префиксы дают тот же ответ, что регулярные выражения Прототипа, на всём справочнике
    assert bool(MRE.match(c)) == any(c.startswith(p) for p in MALE), c
    assert bool(FRE.match(c)) == any(c.startswith(p) for p in FEM), c
save('dict', {'code': 'dict.dx.sex', 'version': 1, 'title': TR('Диагнозы, допустимые только для одного пола', 'Фақат бир жинс учун мумкин бўлган ташхислар'),
  'basis': WORK('99-zcare.js стр. 272: MALE_ONLY, FEMALE_ONLY', 'Регулярные выражения развёрнуты в префиксы; «O\\d\\d» записано как префикс «O».'),
  'items': [{'code': c, 'sex': 'm', 'match': 'prefix'} for c in MALE] + [{'code': c, 'sex': 'f', 'match': 'prefix'} for c in FEM]})

# ---------- dict.orders ----------
LABS = dict(M['LABS'])
LABS['glu'] = 'Қонда глюкоза (оч қоринга)|Глюкоза крови натощак'
LABS['glupp'] = 'Қонда глюкоза (овқатдан 2 соат кейин)|Глюкоза крови через 2 часа после еды'
LABS['kal'] = 'Нажас: гельминт тухумлари|Кал на яйца гельминтов'
LABS['xrbone'] = 'Суяк ва бўғимлар рентгени|Рентген костей и суставов'
LABS['usliv'] = 'Жигар УТТ|УЗИ печени'
for k in ('uacr', 'biochem'): LABS.pop(k)
FDK = M['FDK'] + ['xrbone', 'usliv']
LEGG = EX2['LEGG']
LEG = {'oak': ['cbc'], 'glu': ['glu'], 'glupp': ['glupp'], 'hba1c': ['hba1c'], 'lip': ['lipid'], 'creat': ['egfr'], 'liver': ['alt', 'ast', 'bili'], 'tsh': ['thy'], 'crp': ['crp'], 'uric': ['urate'], 'elec': ['lytes', 'ca'], 'oam': ['ua']}
COVERED = {'crea', 'ua'} | {t for k, v in LEG.items() if k != 'oam' for t in v}
LABM = {x['id']: x for x in LAB['LAB']}
CATG = {'hem': 'hem', 'coag': 'hem', 'bio': 'bio', 'ifa': 'ifa', 'inf': 'inf', 'gen': 'gen', 'uro': 'gen', 'oth': 'oth'}
def prep_of(tests):
    codes = []
    for t in tests:
        for p in LABM[t].get('prep', []):
            if p not in codes: codes.append(p)
    if not codes: return None
    return {'ru': '; '.join(LAB['LP'][p][0] for p in codes), 'uz': '; '.join(lat(LAB['LP'][p][1]) for p in codes)}
orders = []
for k, t in LABS.items():
    it = {'code': k, 'group': 'fd' if k in FDK else 'lab', 'subgroup': LEGG.get(k, 'us' if k.startswith('us') else 'oth'), 'title': T(t)}
    if k in LEG:
        it['tests'] = LEG[k]; p = prep_of(LEG[k])
        if p: it['prep'] = p
    orders.append(it)
for x in LAB['LAB']:
    if x['id'] in COVERED: continue
    it = {'code': 'lc_' + x['id'], 'group': 'lab', 'subgroup': CATG.get(x['cat'], 'oth'), 'title': TR(x['name'][0], x['name'][1]), 'tests': [x['id']]}
    p = prep_of([x['id']])
    if p: it['prep'] = p
    orders.append(it)
ADDED = [{'code': 'usbreast', 'group': 'fd', 'subgroup': 'us', 'title': {'ru': 'УЗИ молочных желёз', 'uz': 'Sut bezlari UTT'}, 'added': True},
         {'code': 'hpv_pcr', 'group': 'lab', 'subgroup': 'inf', 'title': {'ru': 'ВПЧ (ПЦР), мазок из шейки матки', 'uz': 'OPV (PZR), bachadon boʻynidan surtma'}, 'added': True}]
orders += ADDED
assert len({o['code'] for o in orders}) == len(orders)
ORDER_CODES = {o['code']: o['group'] for o in orders}
save('dict', {'code': 'dict.orders', 'version': 1, 'title': TR('Исследования, которые может назначить врач', 'Шифокор тайинлаши мумкин бўлган текширувлар'),
  'basis': WORK('осн. скрипт: LABS, FDK; 99-zcare.js стр. 376–378 (glupp, без uacr); 95-screening.js стр. 133 (kal); 10-referral.js (xrbone, usliv); 96-lab.js: LEG, lc_* из каталога 20-labdata.js; 99-zexam2.js: LG, LEGG', 'Записи с "added": true в Прототипе отсутствуют — добавлены для программ приказа № 175 (dict.screening.programs).'),
  'groups': [{'code': 'lab', 'title': TR('Лаборатория', 'Лаборатория')}, {'code': 'fd', 'title': TR('Функциональная диагностика', 'Функционал диагностика')}],
  'subgroups': [{'code': g[0], 'title': T(g[2])} for g in EX2['LG']],
  'items': orders})

# ---------- dict.specialists ----------
REFS = dict(M['REFS']); REFS['onc'] = 'Онколог|Онколог'; REFS['mamm'] = 'Маммолог|Маммолог'
SPEC_CODES = set(REFS)
save('dict', {'code': 'dict.specialists', 'version': 1, 'title': TR('Специалисты для направления', 'Йўлланма учун мутахассислар'),
  'basis': WORK('осн. скрипт: REFS; 95-screening.js стр. 133 (onc, mamm)'), 'items': [{'code': k, 'title': T(v)} for k, v in REFS.items()]})

# ---------- dict.education ----------
EXTRA = ['Вазнни камайтириш|Снижение массы тела']
src = open('/home/user/uzi/dmed/src/99-zcare.js', encoding='utf-8').read()
blk = src[src.index("/* ================= 5. the prognosis"):src.index('const TOP')]
NEDU = M['NEDU'] + re.findall(r"'([^']+\|[^']+)'", blk)
assert len(NEDU) == 15, len(NEDU)
ECODES = ['food', 'act', 'smoke', 'bp', 'glu', 'wt', 'salt', 'alco', 'brs', 'cerv', 'prs', 'onc', 'hyg', 'adh', 'vac']
assert ru(NEDU[5]).startswith('Снижение массы') and ru(NEDU[8]).startswith('Самообследование') and ru(NEDU[14]) == 'Вакцинация' and ru(NEDU[13]).startswith('Приверженность') and ru(NEDU[12]).startswith('Гигиена'), [ru(x) for x in NEDU]
save('dict', {'code': 'dict.education', 'version': 1, 'title': TR('Темы обучения пациента', 'Беморни ўқитиш мавзулари'),
  'basis': WORK('осн. скрипт: NEDU; 99-zcare.js стр. 111–116: дополнение NEDU, TOP'), 'items': [{'code': c, 'title': T(t)} for c, t in zip(ECODES, NEDU)]})

# ---------- dict.inn ----------
inn = []
for k, v in CARE['INNT'].items():
    inn.append({'code': k, 'title': {'ru': v[1]}, 'latin': v[0], 'form': CARE['FORM'].get(k, 'Tab.'), 'doses': v[2], 'freq_per_day': v[3], 'days': v[4]})
save('dict', {'code': 'dict.inn', 'version': 1, 'title': TR('МНН для рецепта', 'Рецепт учун ХПН'),
  'basis': WORK('99-zcare.js: INNT, FORM, FREQ, DAYS', 'Названия — латинское (именительный падеж) и русское; узбекских в Прототипе нет. freq_per_day = 0 — «по потребности», days = 0 — «длительно» (как в Прототипе). Форма по умолчанию — Tab.'),
  'forms': [{'code': 'Tab.', 'title': {'ru': 'табл.'}}, {'code': 'Caps.', 'title': {'ru': 'капс.'}}, {'code': 'Aer.', 'title': {'ru': 'вдох'}}],
  'freq_options': CARE['FREQ'], 'days_options': CARE['DAYS'], 'items': inn})

# ---------- dict.abbr ----------
ab, seen = [], set()
for k, v in ABBR['G'].items():
    c = re.sub(r'[^a-z0-9]+', '_', lat(k).lower().replace('ʻ', '').replace('ʼ', '').replace('₂', '2')).strip('_') or 'x'
    if not c[0].isalpha(): c = 'a_' + c
    base, n = c, 2
    while c in seen: c = f'{base}_{n}'; n += 1
    seen.add(c)
    ab.append({'code': c, 'abbr': k, 'title': TR(v[1], v[0])})
save('dict', {'code': 'dict.abbr', 'version': 1, 'title': TR('Сокращения с расшифровкой', 'Қисқартмалар ва уларнинг ёйилмаси'),
  'basis': WORK('99-abbr.js: G', 'abbr — сокращение, как оно встречается в тексте (кириллица Прототипа); узбекские сокращения при переходе на латиницу нужно пересмотреть.'), 'items': ab})

# ---------- dict.screening.programs ----------
def prog(code, ru_, uz_, applies, ref, state, orders=(), forms=(), period=None, note=None, what=None):
    for o in orders: assert o in ORDER_CODES, o
    it = {'code': code, 'title': {'ru': ru_, 'uz': uz_}, 'applies': applies}
    if period: it['period_months'] = period
    it.update({'orders': list(orders), 'forms': list(forms)})
    if what: it['what'] = {'ru': what}
    it['basis'] = {'act': 'Приказ МЗ № 175', 'ref': ref, 'state': state}
    if note: it['note'] = note
    return it
PROGS = [
  prog('child.checkup', 'Профосмотр детей', 'Bolalar profilaktik koʻrigi', {'age_max': 18}, 'прил. 6, п. 11', 'by_act',
       what='Число профосмотров в год: до 1 года — 14; 1–3 года — 4; 3–5 лет — 2; 6–18 лет — 1. До 5 лет — формы с антропометрией, питанием, развитием.',
       note='Периодичность зависит от возраста (visits_per_year) и одним period_months не выражается.'),
  prog('child.deep', 'Углублённый осмотр детей', 'Bolalarning chuqurlashtirilgan koʻrigi', {'age_min': 1, 'age_max': 18}, 'прил. 6, пп. 13–16', 'by_act', period=12, what='Раз в год; группа здоровья (1–3).'),
  prog('adult.checkup', 'Профосмотр взрослых', 'Kattalar profilaktik koʻrigi', {'age_min': 18, 'age_max': 40}, 'прил. 6, п. 23', 'waiting_text', period=12,
       forms=['form.nurse.anthropometry', 'form.nurse.vitals'], what='Рост, вес, талия, ИМТ, АД, анкета образа жизни.', note='Текст «специальной анкеты» образа жизни не получен.'),
  prog('helminth', 'Раннее выявление гельминтозов', 'Gelmintozlarni erta aniqlash', {'age_min': 2, 'age_max': 10}, 'прил. 6, п. 28', 'by_act', period=12,
       orders=['kal'], forms=['scr.helminth'], what='Копрология (яйца глистов) 3 раза с интервалом 2–4 дня.', note='Троекратность с интервалом 2–4 дня формат не выражает; анкета — из Прототипа («Ждёт текста»).'),
  prog('oncohem', 'Раннее выявление онкогематологических заболеваний', 'Onkogematologik kasalliklarni erta aniqlash', {'age_min': 3, 'age_max': 18, 'ages': [3, 5, 7, 9, 11, 13, 15, 17]}, 'прил. 6, п. 29', 'waiting_text', period=12,
       orders=['oak'], forms=['scr.onc'], what='Анкета; общий анализ крови; 8 и более «да» → селективный скрининг: развёрнутый ОАК и коагулограмма.', note='Только нечётные возраста. Порог «8 и более да» и следующая за ним коагулограмма (lc_coag) — условие по сумме ответов, формат не выражает.'),
  prog('cvd', 'Раннее выявление сердечно-сосудистых заболеваний', 'Yurak-qon tomir kasalliklarini erta aniqlash', {'age_min': 40}, 'прил. 6, п. 30', 'waiting_text', period=12,
       orders=['lc_chol', 'glu', 'ecg'], forms=['scr.cvd', 'form.nurse.anthropometry', 'form.nurse.vitals'], what='Вес, рост, талия, АД, пульс, сатурация, холестерин и глюкоза крови; степень риска 5/10/20/30/40 %; ЭКГ.',
       note='Возраст: приказ № 175 — с 40 лет; PQ-20 — старше 30 (ТЗ, Д.3, строка 10) — значение по умолчанию по приказу № 175. Шкала степени риска не получена.'),
  prog('diabetes', 'Раннее выявление сахарного диабета', 'Qandli diabetni erta aniqlash', {'age_min': 40}, 'прил. 6, п. 31', 'waiting_text', period=12,
       what='Балльная анкета: 9–11 — беседа; 12–14 — патронажное наблюдение; больше 14 — индивидуальный план, осмотр 2 раза в год. Холестерин и глюкоза крови — по баллам.',
       note='Анкеты в Прототипе нет; текст не получен. Исследования назначаются по баллам анкеты, поэтому в orders не внесены.'),
  prog('cervix', 'Раннее выявление рака шейки матки', 'Bachadon boʻyni saratonini erta aniqlash', {'sex': 'f', 'ages': [30, 40, 50]}, 'прил. 6, п. 32', 'by_act', period=120,
       orders=['hpv_pcr'], forms=['scr.gyn'], what='ВПЧ-ПЦР; отрицательный — повтор через 10 лет (в 50 лет повтор не проводится); положительный без неоплазии — через 1 год.',
       note='Исследование hpv_pcr добавлено в dict.orders: в каталоге Прототипа его нет. Повтор через 1 год при положительном результате формат не выражает.'),
  prog('breast.us', 'Раннее выявление рака молочной железы: УЗИ', 'Sut bezi saratonini erta aniqlash: UTT', {'sex': 'f', 'age_min': 30, 'age_max': 44}, 'прил. 6, п. 33', 'waiting_text', period=24,
       orders=['usbreast'], forms=['scr.breast'], what='Раз в 2 года: 30–44 лет — УЗИ молочных желёз. Анкета: 0–10 / 11–20 / 21–34 балла.', note='Исследование usbreast добавлено в dict.orders: в каталоге Прототипа его нет.'),
  prog('breast.mammo', 'Раннее выявление рака молочной железы: маммография', 'Sut bezi saratonini erta aniqlash: mammografiya', {'sex': 'f', 'age_min': 45, 'age_max': 65}, 'прил. 6, п. 33', 'waiting_text', period=24,
       orders=['mammo'], forms=['scr.breast'], what='Раз в 2 года: 45–65 лет — маммография.', note='В тексте приказа расхождение: подпункт «а» — 45–65 лет, подпункт «б» — 45–64 года; взято 45–65 (как в ТЗ, Ж.3).'),
  prog('tb', 'Раннее выявление туберкулёза', 'Silni erta aniqlash', {}, 'прил. 6, п. 34', 'by_act', period=24, what='Флюорография группам риска раз в 2 года.',
       note='Группы риска определяются не полом и возрастом (контактные, хронические больные, мигранты и др.), поэтому orders пуст: иначе исследование предлагалось бы всем. Флюорографии в каталоге Прототипа нет.'),
]
PROGS[0]['visits_per_year'] = [{'age_months_from': 0, 'age_months_to': 12, 'count': 14}, {'age_from': 1, 'age_to': 3, 'count': 4}, {'age_from': 3, 'age_to': 5, 'count': 2}, {'age_from': 6, 'age_to': 18, 'count': 1}]
save('dict', {'code': 'dict.screening.programs', 'version': 1, 'title': TR('Программы профосмотров и скрининга', 'Профилактик кўрик ва скрининг дастурлари'),
  'basis': basis('by_act', 'ТЗ, Приложение Ж.3; выписка dmed/norms/o175/part2.md, прил. 6, пп. 11–34. Числа взяты со скана и перед загрузкой сверяются с оригиналом. Узбекские названия программ составлены при переносе (в Прототипе их нет) — вычитать.', O175, 'прил. 6'),
  'items': PROGS})

# ---------- dict.risk.groups ----------
GN = SCR['GNAME']
GR = [('g1', 1, 'Практически здоровые: соблюдают ЗОЖ, хронических заболеваний нет, риска их развития нет, в систематическом наблюдении не нуждаются', 'Беседа о профилактике и ЗОЖ; следующий осмотр через 1 год', {'next_visit_months': 12}),
      ('g2', 2, 'Хронических заболеваний нет, но есть риск развития (избыточный вес, вредные привычки — курение, алкоголь); часто болеющие острыми заболеваниями; лица в полной ремиссии хронических заболеваний, не нуждающиеся в диспансерном наблюдении', 'Индивидуальный план; контроль медсёстрами 2 раза в год', {'nurse_checks_per_year': 2}),
      ('g3', 3, 'Хронические заболевания в стадии компенсации и субкомпенсации; нуждаются в диспансерном и динамическом наблюдении, оздоровительно-реабилитационных мероприятиях', '2–6 наблюдений в год по действующим стандартам (в зависимости от стадии)', {'visits_per_year_min': 2, 'visits_per_year_max': 6}),
      ('g4', 4, 'Хронические заболевания в стадии декомпенсации, выраженные осложнения, нуждающиеся в постороннем уходе, инвалиды и лежачие больные', 'Осмотр на дому 1 раз в месяц; лежачим — «стационар на дому» ежедневно', {'home_visit_months': 1})]
save('dict', {'code': 'dict.risk.groups', 'version': 1, 'title': TR('Группы риска взрослых', 'Катталарнинг хавф гуруҳлари'),
  'basis': basis('by_act', 'ТЗ, Приложение Ж.2; выписка dmed/norms/o175/part2.md, прил. 6, п. 24. Названия групп — из Прототипа (95-screening.js, GNAME); критерии и действия — по приказу, только на русском (узбекского текста приказа в выписке нет). Правило Прототипа (calcGroup) относит ожирение (ИМТ ≥ 30) и частые острые заболевания к группе 3 — по приказу это группа 2; правило Прототипа не перенесено.', O175, 'прил. 6, п. 24'),
  'items': [{'code': c, 'number': n, 'title': T(GN[str(n)]), 'criteria': {'ru': cr}, 'follow_up': {'ru': fu}, **extra} for c, n, cr, fu, extra in GR],
  'children': {'basis': {'act': 'Приказ МЗ № 175', 'ref': 'прил. 6, пп. 14–16', 'state': 'by_act'},
               'items': [{'code': 'h1', 'number': 1, 'title': {'ru': 'Практически здоров'}, 'follow_up': {'ru': 'Беседа о профилактике заболеваний и основах ЗОЖ'}},
                         {'code': 'h2', 'number': 2, 'title': {'ru': 'Предрасположенность к заболеваниям, факторы риска или подозрение на заболевание'}, 'follow_up': {'ru': 'Дообследование и консультация специалистов; разъяснение родителям (опекуну)'}},
                         {'code': 'h3', 'number': 3, 'title': {'ru': 'Хроническое заболевание (выявлено или было ранее)'}, 'follow_up': {'ru': 'Диспансерное наблюдение; индивидуальные планы оздоровления и реабилитации'}}]}})
