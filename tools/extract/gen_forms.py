from common import *
UND = lambda src: basis('undetermined', f'Содержание — из Прототипа ({src}). Текст формы в dmed/norms не выписан; основание не определено.')
F_SEX = {'patient': 'sex', 'eq': 'f'}
yes_ = lambda c: {'field': c, 'eq': 'yes'}

# ---------- form.nurse.purpose ----------
save('forms', {'code': 'form.nurse.purpose', 'version': 1, 'title': TI('cPurp'),
  'basis': UND('42-application.js: purpBody, PRE_C, PRE_D; осн. скрипт: PURPOSES'),
  'fields': [
    fld('purpose', 'multi', TI('cPurp'), required=False, options=opts([p[1] for p in M['PURPOSES']], [p[0] for p in M['PURPOSES']])),
    fld('problem', 'text', TR('Проблема пациента (своими словами)', 'Бемор муаммоси'), required=False),
    fld('complaints', 'multi', TR('Жалобы', 'Шикоятлар'), required=False, options=opts([p[1] for p in APPL['PRE_C']], [p[0] for p in APPL['PRE_C']])),
    fld('duration', 'choice', TR('Как давно?', 'Қанча вақтдан бери?'), required=False, options=opts([p[1] for p in APPL['PRE_D']], [p[0] for p in APPL['PRE_D']])),
  ]})

# ---------- form.nurse.vitals ----------
num = lambda code, label, unit, mn, mx, req=False, **kw: fld(code, 'number', label, unit=unit, min=mn, max=mx, required=req, **kw)
def nounit(t):  # «САД» без единицы в подписи: единица — отдельным свойством
    return {k: v.split(',')[0] for k, v in t.items()}
save('forms', {'code': 'form.nurse.vitals', 'version': 1, 'title': TI('nVit'),
  'basis': UND('осн. скрипт: nBody(nvit), NVIT, missOf; 99-zexam2.js стр. 21 (без руки, положения, ритма; «Пульс»)'),
  'fields': [
    num('sys', TI('sys'), 'mm Hg', 40, 300, True), num('dia', TI('dia'), 'mm Hg', 20, 200, True),
    num('hr', nounit(TR('Пульс, уд/мин', 'Пульс сони, /дақ')), '/min', 20, 300, True),
    num('rr', nounit(TI('rr')), '/min', 4, 100), num('temp', nounit(TI('temp')), '°C', 30, 45),
    fld('tmeth', 'choice', T(M['NVIT']['tmeth'][0]), required=False, options=opts(M['NVIT']['tmeth'][1], ['axillary', 'oral', 'ear', 'forehead'])),
    num('spo2', nounit(TI('spo2')), '%', 50, 100),
  ]})

# ---------- form.nurse.anthropometry ----------
save('forms', {'code': 'form.nurse.anthropometry', 'version': 1, 'title': TI('nAnth'),
  'basis': basis('undetermined', 'Состав полей — из Прототипа (осн. скрипт: nBody(anth)). Периодичность — не в форме, а в dict.anthropometry.schedule (решение заказчика: по ТЗ).'),
  'fields': [
    num('height', nounit(TI('h')), 'cm', 30, 250), num('weight', nounit(TI('w')), 'kg', 1, 400),
    {'code': 'bmi', 'type': 'calc', 'label': TI('bmi'), 'unit': 'kg/m²', 'formula': 'weight / (height / 100) ^ 2'},
    num('waist', nounit(TI('nWaist')), 'cm', 20, 250), num('hips', nounit(TI('nHip')), 'cm', 20, 250),
    {'code': 'whr', 'type': 'calc', 'label': TI('nWhr'), 'formula': 'waist / hips'},
  ]})

# ---------- form.nurse.triage ----------
tri = []
tri.append({'code': 'sec_flags', 'type': 'section', 'label': TR('Тревожные признаки', 'Хавфли белгилар')})
TRIV = {v[0]: v[1] for v in M['TRIV']}
for f in M['TRI']:
    o = [{'code': 'no', 'label': T(TRIV['no'])}, {'code': 'yes', 'label': T(TRIV['yes']), 'level': 'danger'}, {'code': 'na', 'label': T(TRIV['ne'])}]
    x = fld('rf_' + f[0], 'choice', T(f[1]), normal='no', options=o, required=True)
    if len(f) > 2 and f[2] == 'F':
        x['show_if'] = {'all': [F_SEX, {'patient': 'age', 'gte': 15}, {'patient': 'age', 'lte': 49}]}
    tri.append(x)
G = M['NGEN']
LV = [None, 'warn', 'danger', 'danger']
tri += [
  {'code': 'sec_general', 'type': 'section', 'label': TR('Первичная оценка', 'Бирламчи баҳолаш')},
  fld('state', 'choice', T(G['state'][0]), normal='satisfactory', required=True, options=opts(G['state'][1], ['satisfactory', 'moderate', 'severe', 'critical'], LV)),
  fld('cons', 'choice', T(G['cons'][0]), normal='clear', required=True, options=opts(G['cons'][1], ['clear', 'confused', 'depressed', 'unconscious'], LV)),
  fld('mob', 'choice', T(G['mob'][0]), required=False, options=opts(G['mob'][1], ['self', 'assisted', 'wheelchair', 'stretcher'])),
]
P_ = G['pain'][1]; assert ru(P_[0]) == 'Есть'
tri += [
  fld('pain', 'choice', T(G['pain'][0]), required=False, options=opts([P_[1], P_[0], P_[2]], ['no', 'yes', 'unable'])),
  fld('pain_score', 'number', TI('nPainN'), required=False, min=0, max=10, show_if=yes_('pain')),
  fld('pain_loc', 'text', TI('nPainLoc'), required=False, show_if=yes_('pain')),
]
C_ = G['cont'][1]; assert ru(C_[0]) == 'Да'
tri += [
  fld('contact', 'choice', T(G['cont'][0]), required=False, options=opts([C_[1], C_[0], C_[2]], NYU_C)),
  fld('urgency', 'choice', TI('nUrg'), normal='normal', required=True, options=opts(M['URG'], ['normal', 'urgent', 'emergency'], [None, 'warn', 'danger'])),
]
save('forms', {'code': 'form.nurse.triage', 'version': 1, 'title': TI('nTri'),
  'basis': UND('осн. скрипт: TRI, TRIV, NGEN, URG, nBody(tri), missOf; 99-zexam2.js стр. 22 (без «Жалобы» и «Повышалась температура»); 99-zcare.js стр. 32–34 (норма первой)'),
  'fields': tri})

# ---------- form.nurse.glucose ----------
E_ = M['NEXP']
gdone = {'field': 'gst', 'eq': 'done'}
save('forms', {'code': 'form.nurse.glucose', 'version': 1, 'title': TR('Глюкоза (экспресс)', 'Глюкоза (экспресс)'),
  'basis': UND('осн. скрипт: NEXP, nBody(exp), missOf(exp)'),
  'fields': [
    fld('gst', 'choice', T(E_['gst'][0]), required=True, options=opts(E_['gst'][1], ['done', 'not_done', 'no_indication'])),
    fld('glu', 'number', nounit(TI('glu')), unit='mmol/L', min=0.5, max=50, required=False, show_if=gdone, require_if=gdone),
    fld('gc', 'choice', T(E_['gc'][0]), required=False, show_if=gdone, options=opts(E_['gc'][1], ['fast', 'random', 'after_meal'])),
    fld('pp_min', 'number', nounit(TI('nPp')), unit='min', min=0, max=600, required=False, show_if={'field': 'gc', 'eq': 'after_meal'}),
    fld('why', 'choice', T(E_['why'][0]), required=False, show_if={'field': 'gst', 'eq': 'not_done'}, require_if={'field': 'gst', 'eq': 'not_done'},
        options=opts(E_['why'][1], ['no_indication', 'refusal', 'no_device', 'no_supplies', 'impossible', 'other'])),
  ]})

# ---------- form.nurse.risk ----------
R = M['NRISK']
assert [ru(x) for x in R['smoke'][1]] == ['Никогда', 'Курит', 'Курил ранее', 'Неизвестно']
smoker = {'field': 'smoke', 'in': ['current', 'former']}
alco_o = list(R['alco'][1]); alco_o[1] = 'Истеъмол қилади|Употребляет'      # 99-zcare.js стр. 33
rk = [
  fld('smoke', 'choice', T(R['smoke'][0]), required=False, normal='never', options=opts(R['smoke'][1], ['never', 'current', 'former', 'unknown'])),
  fld('prod', 'choice', T(R['prod'][0]), required=False, show_if=smoker, options=opts(R['prod'][1], ['cigarettes', 'nasvay', 'ecig', 'other'])),
  fld('cpd', 'number', TI('nCpd'), required=False, min=0, max=200, show_if=smoker),
  fld('yrs', 'number', nounit(TI('nYrs')), unit='years', required=False, min=0, max=100, show_if=smoker),
  {'code': 'pack_years', 'type': 'calc', 'label': TI('nPy'), 'formula': 'cpd / 20 * yrs', 'show_if': smoker,
   'hint': TR('= сигарет в день ÷ 20 × стаж (лет)', '= кунига сигарета ÷ 20 × стаж (йил)')},
  fld('alco', 'choice', T(R['alco'][0]), required=False, normal='none', options=opts(alco_o, ['none', 'current', 'former', 'unknown'])),
  fld('act', 'number', nounit(TI('nAct')), unit='min/week', required=False, min=0, max=10080),
  fld('veg', 'choice', T(R['veg'][0]), required=False, options=opts(R['veg'][1], ['yes', 'no', 'unknown'])),
]
for k in ['salt', 'fcvd', 'fdm', 'fonc', 'mi', 'stroke', 'tia', 'aht', 'ghl']:
    rk.append(fld(k, 'choice', T(R[k][0]), required=False, normal='no', options=opts(NYU, NYU_C)))
rk += [
  fld('adh', 'choice', T(R['adh'][0]), required=False, show_if={'any': [yes_('aht'), yes_('ghl')]}, options=opts(R['adh'][1], ['regular', 'irregular', 'not_taking', 'na'])),
  fld('adhw', 'choice', T(R['adhw'][0]), required=False, show_if={'field': 'adh', 'in': ['irregular', 'not_taking']}, options=opts(R['adhw'][1], ['cost', 'unavailable', 'side_effects', 'forgets', 'other'])),
]
save('forms', {'code': 'form.nurse.risk', 'version': 1, 'title': TI('nRisk'), 'applies': {'period_months': 12},
  'basis': UND('осн. скрипт: NRISK, nBody(risk); 99-zcare.js стр. 29–33 (норма первой), 85–104 (раз в год); 99-zexam2.js стр. 24–38 (без scr, vac, pat; пачка-лет; категория активности)'),
  'fields': rk})

# ---------- опросники скрининга ----------
YN = {'YN': [('no', 'Йўқ|Нет'), ('yes', 'Ҳа|Да')], 'YNY': [('yes', 'Ҳа|Да'), ('no', 'Йўқ|Нет')]}
QM = {q['k']: q for q in SCR['QS']}
WAIT = 'Официальный текст анкеты не получен (dmed/norms/questionnaires/README.md; ТЗ, раздел 16, п. 6). Вопросы — из Прототипа (95-screening.js, QS). '
def scr(key, code, applies, bas, results=None, first=None, show=None, no_normal=None):
    q = QM[key]; fields = []
    if q.get('note'): fields.append({'code': 'note', 'type': 'note', 'label': T(q['note'])})
    qs = list(q['qs'])
    if first: qs.sort(key=lambda x: 0 if x['k'] in first else 1)
    for x in qs:
        by = DOC if x.get('by') == 'doc' else NURSE
        kw = {}
        if x.get('h'): kw['hint'] = T(x['h'])
        if show and x['k'] in show: kw['show_if'] = show[x['k']]
        if x.get('date'): f = fld(x['k'], 'date', T(x['q']), by, required=False, **kw)
        elif x.get('num'): f = fld(x['k'], 'number', T(x['q']), by, required=True, min=0, max=30, **kw)
        elif x.get('o') in ('YN', 'YNY'): f = fld(x['k'], 'yesno', T(x['q']), by, normal=None if (no_normal and x['k'] in no_normal) else ('no' if x['o'] == 'YN' else 'yes'), **kw)
        else: f = fld(x['k'], 'choice', T(x['q']), by, normal=x['o'][0][0], options=[{'code': c, 'label': T(l)} for c, l in x['o']], **kw)
        fields.append(f)
    d = {'code': code, 'version': 1, 'title': T(q['t']), 'basis': bas, 'applies': applies, 'fields': fields}
    if results: d['result'] = results
    save('forms', d)
    return d
scr('cvd', 'scr.cvd', {'age_min': 40, 'period_months': 12},
    basis('waiting_text', WAIT + 'Возраст и периодичность — по приказу (с 40 лет, ежегодно); в Прототипе — с 18 лет. Оценка риска Прототипа (cvdRisk) не перенесена: это счёт факторов, а приказ требует степень риска 5/10/20/30/40 %.', O175, 'прил. 6, п. 30'))
scr('onc', 'scr.onc', {'age_min': 3, 'age_max': 18, 'period_months': 12},
    basis('waiting_text', WAIT + 'Возраст — по приказу: дети 3–18 лет, только нечётные возраста (нечётность в applies не выражается — см. dict.screening.programs, поле ages); в Прототипе анкета задана взрослым. Порог приказа — 8 и более «да»; порог Прототипа (3) не перенесён; подсчёт ответов формат не выражает.', O175, 'прил. 6, п. 29'))
scr('brs', 'scr.breast', {'sex': 'f', 'age_min': 30, 'age_max': 65, 'period_months': 24},
    basis('waiting_text', WAIT + 'Возраст и периодичность — по приказу (женщины 30–65 лет, раз в 2 года); в Прототипе — все женщины с 18 лет. Балльной шкалы приказа (0–10 / 11–20 / 21–34) в Прототипе нет — баллы не выдуманы. Результат «изменения железы / лимфоузлов» — из Прототипа; исследование по возрасту (УЗИ 30–44, маммография 45–65) предлагает dict.screening.programs.', O175, 'прил. 6, п. 33'),
    results=[{'level': 'bad', 'when': {'any': [yes_('b5'), yes_('b6')]},
              'text': TR('Изменения молочной железы — маммография / УЗИ и маммолог', 'Сут безида ўзгариш — маммография/УТТ ва маммолог'), 'suggest': [{'referral': 'mamm'}]}])
no_meno = {'not': yes_('g2')}
scr('gyn', 'scr.gyn', {'sex': 'f', 'age_min': 18},
    basis('undetermined', WAIT + 'Возраст 18+ — из Прототипа: в выписках приказа № 175 общего гинекологического опросника нет (п. 32 прил. 6 описывает скрининг шейки матки в 30, 40 и 50 лет — см. dict.screening.programs). Правило Прототипа «мазок раз в 3 года в 30–65 лет» не перенесено: расходится с приказом. Вопрос о менопаузе поставлен первым: от него зависят три вопроса.'),
    first=['g2'], show={'g1': no_meno, 'g_lmp': no_meno, 'g4': no_meno}, no_normal=['g2', 'g3', 'g4', 'g6', 'g7', 'g8', 'g10'],
    results=[{'level': 'bad', 'when': yes_('g12'), 'text': TR('Контактное кровотечение — гинеколог', 'Контактли қон кетиш — гинеколог'), 'suggest': [{'referral': 'gyn'}]}])
scr('prs', 'scr.prostate', {'sex': 'm', 'age_min': 45},
    basis('undetermined', WAIT + 'Возраст 45+ и правила — допущение Прототипа (BRIEFING, раздел 5); в выписках прил. 6 приказа № 175 такого скрининга нет.'),
    results=[{'level': 'bad', 'when': {'any': [yes_('p5'), yes_('p7')]}, 'text': TR('Тревожные признаки — ПСА и уролог', 'Хавотирли белгилар — ПСА ва уролог'), 'suggest': [{'lab': 'lc_psa'}, {'referral': 'uro'}]}])
scr('hel', 'scr.helminth', {'age_min': 2, 'age_max': 10, 'period_months': 12},
    basis('waiting_text', WAIT + 'Возраст и периодичность — по приказу (дети 2–10 лет, ежегодно); в Прототипе — 3–14 лет. Порог Прототипа (3 и более «да») не перенесён: подсчёт ответов формат не выражает; приказ порога анкеты не задаёт (копрология — всем по списку).', O175, 'прил. 6, п. 28'))
scr('c3', 'scr.speech3', {'age_min': 3, 'age_max': 3},
    basis('undetermined', WAIT + 'Источник опросника не найден; возраст 3 года — из Прототипа.'),
    results=[{'level': 'warn', 'when': {'any': [{'field': 'd1', 'eq': 'no'}, {'field': 'd2', 'eq': 'no'}]}, 'text': TR('Оценка речевого развития (невролог / логопед)', 'Нутқ ривожланишини баҳолаш (невролог/логопед)'), 'suggest': [{'referral': 'neur'}]},
             {'level': 'ok', 'when': {'all': [yes_('d1'), yes_('d2')]}, 'text': TR('Соответствует возрасту', 'Ёшга мос')}])
