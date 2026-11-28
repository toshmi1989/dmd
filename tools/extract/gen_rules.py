from common import *
import gen_dicts as D
CM = {c: T(l) for s in M['CSYS'] for c, l in s[2]}
OT = {o['code']: o for o in D.orders}
C = lambda c: {'field': 'form.doctor.complaints.' + c, 'eq': 'yes'}
CK = lambda c: 'form.doctor.complaints.' + c
F = lambda path, **kw: {'field': path, **kw}
VS, VD = 'form.nurse.vitals.sys', 'form.nurse.vitals.dia'
RISK, GLU, PHY, ANT = 'form.nurse.risk.', 'form.nurse.glucose.', 'form.doctor.physical.', 'form.nurse.anthropometry.'
ADULT = {'patient': 'age', 'gte': 18}
def sug(*items):
    out = []
    for kind, code in items:
        if kind == 'lab':
            assert code in OT, code; out.append({OT[code]['group']: code})
        elif kind == 'ref':
            assert code in D.SPEC_CODES, code; out.append({'referral': code})
        elif kind == 'dx':
            assert code in D.ICD_CODES, code; out.append({'dx': code})
    return {'suggest': out}
RULES = []
def rule(code, title, when, then, explain, tests, src, note=''):
    d = {'code': code, 'version': 1, 'title': title, 'basis': basis('institution_decision', f'Рабочее правило Прототипа ({src}), не утверждённый протокол. {note}'.strip()),
         'when': when, 'then': then, 'explain': explain, 'tests': tests}
    RULES.append(d); save('rules', d)
t = lambda given, expect, **patient: {'given': given, **({'patient': patient} if patient else {}), 'expect': expect}
join = lambda cs, lang: ', '.join(CM[c][lang].lower() if lang == 'ru' else CM[c][lang][0].lower() + CM[c][lang][1:] for c in cs)

# ---- исследование ← жалобы (BYC) ----
for key, cs in CARE['BYC'].items():
    name = key.replace('lc_', '')
    rule(f'rule.suggest.byc.{name}', {'ru': OT[key]['title']['ru'] + ' — по жалобам', 'uz': OT[key]['title']['uz'] + ' — shikoyatlar boʻyicha'},
         {'any': [C(c) for c in cs]}, [sug(('lab', key))], {'ru': 'по жалобам: ' + join(cs, 'ru'), 'uz': 'shikoyatlar boʻyicha: ' + join(cs, 'uz')},
         [t({CK(cs[0]): 'yes'}, True)] + ([t({CK(cs[-1]): 'yes', CK(cs[0]): 'no'}, True)] if len(cs) > 1 else []) + [t({CK(cs[0]): 'no'}, False), t({}, False)],
         '99-zcare.js стр. 381–384: BYC')
# ---- recs: «прочее» ----
SRC = 'осн. скрипт: recs, стр. 906–912'
rule('rule.suggest.chest', TR('Боль в груди: ЭКГ и кардиолог', 'Кўкрак оғриғи: ЭКГ ва кардиолог'), C('chest'), [sug(('lab', 'ecg'), ('ref', 'card'))], CM['chest'],
     [t({CK('chest'): 'yes'}, True), t({CK('chest'): 'no'}, False), t({}, False)], SRC)
rule('rule.suggest.rhythm', TR('Сердцебиение, перебои: ЭКГ, Холтер, ТТГ', 'Юрак уриши, узилишлар: ЭКГ, Холтер, ТТГ'), {'any': [C('palp'), C('interm')]}, [sug(('lab', 'ecg'), ('lab', 'holter'), ('lab', 'tsh'))],
     TR('нарушения ритма в жалобах; исключить тиреотоксикоз', 'шикоятларда ритм бузилиши; тиреотоксикозни истисно қилиш'),
     [t({CK('palp'): 'yes'}, True), t({CK('interm'): 'yes'}, True), t({CK('palp'): 'no', CK('interm'): 'no'}, False)], SRC)
rule('rule.suggest.abd', TR('Боль в животе: УЗИ брюшной полости, общий анализ крови', 'Қорин оғриғи: қорин бўшлиғи УТТ, умумий қон таҳлили'), C('abd'), [sug(('lab', 'usabd'), ('lab', 'oak'))], CM['abd'],
     [t({CK('abd'): 'yes'}, True), t({}, False)], SRC,
     'Перенесена только часть «по жалобе». Не выражено форматом: то же по диагнозу K2x/K5x/K7x/K8x; при «мышечной защите» в находках — срочно хирург, иначе гастроэнтеролог; совет по диете.')
rule('rule.suggest.dysuria', TR('Нарушение мочеиспускания: общий анализ мочи', 'Сийиш бузилиши: умумий сийдик таҳлили'), {'any': [C('dysur'), C('freq')]}, [sug(('lab', 'oam'))], CM['dysur'],
     [t({CK('dysur'): 'yes'}, True), t({CK('freq'): 'yes'}, True), t({}, False)], SRC, 'Не выражено форматом: то же по диагнозу N3x; уролог при рецидивирующей инфекции (по истории).')
rule('rule.suggest.headache_neuro', TR('Длительная головная боль при нормальном АД: невролог', 'АБ меъёрида узоқ давом этган бош оғриғи: невролог'),
     {'all': [C('headache'), {'not': F(VS, gte=140)}, F('form.doctor.complaints.headache_dur', **{'in': ['m1_6', 'm6plus']})]}, [sug(('ref', 'neur'))],
     TR('головная боль более 1 месяца при нормальном АД', 'АБ меъёрида 1 ойдан ортиқ бош оғриғи'),
     [t({CK('headache'): 'yes', 'form.doctor.complaints.headache_dur': 'm1_6', VS: 120}, True), t({CK('headache'): 'yes', 'form.doctor.complaints.headache_dur': 'm6plus'}, True),
      t({CK('headache'): 'yes', 'form.doctor.complaints.headache_dur': 'm1_6', VS: 150}, False), t({CK('headache'): 'yes', 'form.doctor.complaints.headache_dur': 'd1_3', VS: 120}, False)], SRC)
rule('rule.suggest.back_leg', TR('Боль в спине с иррадиацией в ногу: невролог', 'Оёққа тарқаладиган бел оғриғи: невролог'),
     {'all': [C('back'), F('form.doctor.complaints.back_b_irr', eq='leg')]}, [sug(('ref', 'neur'))], TR('иррадиация в ногу', 'оёққа иррадиация'),
     [t({CK('back'): 'yes', 'form.doctor.complaints.back_b_irr': 'leg'}, True), t({CK('back'): 'yes', 'form.doctor.complaints.back_b_irr': 'none'}, False), t({CK('back'): 'yes'}, False)], SRC,
     'Предложение препарата (ибупрофен) не перенесено: действие «рецепт» в правилах пока не определено.')
rule('rule.suggest.psy', TR('Тревожность, сниженное настроение: психотерапевт', 'Хавотир, кайфият пасайиши: психотерапевт'), {'any': [C('anx'), C('mood')]}, [sug(('ref', 'psy'))],
     {'ru': 'по жалобам: ' + join(['anx', 'mood'], 'ru'), 'uz': 'shikoyatlar boʻyicha: ' + join(['anx', 'mood'], 'uz')},
     [t({CK('anx'): 'yes'}, True), t({CK('mood'): 'yes'}, True), t({CK('anx'): 'no'}, False)], SRC)
# ---- находки физикального обследования → план ----
SRC = '99-zausc.js стр. 143–146'
W = lambda r, u: TR('осмотр: ' + r, 'кўрик: ' + u)
MULTI = 'Часть условия Прототипа опирается на поле с несколькими ответами ({}) и форматом не выражается — перенесена только часть по полям с одним ответом.'
rule('rule.suggest.exam.xray', TR('Лёгкие: рентгенография грудной клетки', 'Ўпка: кўкрак қафаси рентгенографияси'), {'any': [F(PHY + 'resp_pc', eq='dull'), F(PHY + 'resp_br', eq='bron')]}, [sug(('lab', 'xray'))],
     W('притупление перкуторного звука или бронхиальное дыхание', 'перкутор товуш тўмтоқлашган ёки бронхиал нафас'),
     [t({PHY + 'resp_pc': 'dull'}, True), t({PHY + 'resp_br': 'bron'}, True), t({PHY + 'resp_pc': 'clear', PHY + 'resp_br': 'ves'}, False)], SRC, MULTI.format('хрипы: влажные, крепитация'))
rule('rule.suggest.exam.spiro', TR('Лёгкие: спирометрия', 'Ўпка: спирометрия'), F(PHY + 'resp_pc', eq='box'), [sug(('lab', 'spiro'))], W('коробочный перкуторный звук', 'қутисимон перкутор товуш'),
     [t({PHY + 'resp_pc': 'box'}, True), t({PHY + 'resp_pc': 'clear'}, False), t({}, False)], SRC, MULTI.format('хрипы: сухие'))
rule('rule.suggest.exam.rhythm', TR('Сердце: нарушение ритма — ЭКГ, Холтер', 'Юрак: ритм бузилиши — ЭКГ, Холтер'), F(PHY + 'cv_rh', **{'in': ['irr', 'ext']}), [sug(('lab', 'ecg'), ('lab', 'holter'))], W('нарушение ритма', 'ритм бузилиши'),
     [t({PHY + 'cv_rh': 'irr'}, True), t({PHY + 'cv_rh': 'ext'}, True), t({PHY + 'cv_rh': 'reg'}, False)], SRC)
rule('rule.suggest.exam.heart_borders', TR('Сердце: расширение границ — ЭхоКГ', 'Юрак: чегаралар кенгайган — ЭхоКГ'), F(PHY + 'cv_bnd', **{'in': ['left', 'right', 'both']}), [sug(('lab', 'echo'))], W('расширение границ сердца', 'юрак чегаралари кенгайган'),
     [t({PHY + 'cv_bnd': 'left'}, True), t({PHY + 'cv_bnd': 'norm'}, False), t({}, False)], SRC, 'Правило «шум сердца → ЭхоКГ и кардиолог» не перенесено: шумы — поле с несколькими ответами.')
rule('rule.suggest.exam.liver', TR('Живот: гепатомегалия — УЗИ, печёночные пробы', 'Қорин: жигар катталашган — УТТ, жигар синамалари'), F(PHY + 'gi_liv', eq='big'), [sug(('lab', 'usabd'), ('lab', 'liver'))], W('гепатомегалия', 'жигар катталашган'),
     [t({PHY + 'gi_liv': 'big'}, True), t({PHY + 'gi_liv': 'norm'}, False)], SRC, MULTI.format('болезненность живота → УЗИ'))
rule('rule.warn.exam.peritoneal', TR('Живот: раздражение брюшины — срочно хирург', 'Қорин: қорин парда таъсирланиши — шошилинч жарроҳ'), F(PHY + 'gi_soft', eq='tense'),
     [{'warn': TR('Раздражение брюшины — срочная консультация хирурга', 'Қорин парда таъсирланиши — шошилинч жарроҳ маслаҳати')}], W('раздражение брюшины', 'қорин парда таъсирланиши'),
     [t({PHY + 'gi_soft': 'tense'}, True), t({PHY + 'gi_soft': 'soft'}, False)], SRC, MULTI.format('симптом Щёткина–Блюмберга'))
# ---- подсказки диагноза ----
SRC = 'осн. скрипт: dxSuggest, стр. 794–810'
AMB = {a[0]: T(a[1]) for a in M['AMB']}
def dx(name, code, when, explain, tests):
    rule(f'rule.dx.{name}', AMB[code] | {'ru': code + ' ' + AMB[code]['ru'], 'uz': code + ' ' + AMB[code]['uz']}, when, [sug(('dx', code))], explain, tests, SRC, 'Действие {"suggest":[{"dx": код}]} — подсказка диагноза; сервер его пока не исполняет.')
dx('pharyngitis', 'J02.9', {'all': [C('throat'), C('fever')]}, {'ru': join(['throat', 'fever'], 'ru'), 'uz': join(['throat', 'fever'], 'uz')},
   [t({CK('throat'): 'yes', CK('fever'): 'yes'}, True), t({CK('throat'): 'yes'}, False), t({CK('throat'): 'yes', CK('fever'): 'no'}, False)])
dx('obesity', 'E66.0', {'calc': 'bmi', 'gte': 30}, TR('ИМТ ≥ 30', 'ТВИ ≥ 30'), [t({'height': 170, 'weight': 90}, True), t({'height': 170, 'weight': 80}, False), t({'bmi': 30}, True), t({}, False)])
dx('cystitis', 'N30.0', {'any': [C('dysur'), C('freq')]}, {'ru': join(['dysur', 'freq'], 'ru'), 'uz': join(['dysur', 'freq'], 'uz')}, [t({CK('freq'): 'yes'}, True), t({CK('dysur'): 'no'}, False)])
dx('gerd', 'K21.9', C('hburn'), CM['hburn'], [t({CK('hburn'): 'yes'}, True), t({}, False)])
dx('gastritis', 'K29.5', {'all': [C('abd'), F('form.doctor.complaints.abd_ab_loc', eq='epigastric')]}, TR('боль в животе — эпигастрий', 'қорин оғриғи — эпигастрий'),
   [t({CK('abd'): 'yes', 'form.doctor.complaints.abd_ab_loc': 'epigastric'}, True), t({CK('abd'): 'yes', 'form.doctor.complaints.abd_ab_loc': 'suprapubic'}, False), t({CK('abd'): 'yes'}, False)])
dx('lumbalgia', 'M54.5', {'all': [C('back'), F('form.doctor.complaints.back_b_loc', eq='lumbar')]}, CM['back'],
   [t({CK('back'): 'yes', 'form.doctor.complaints.back_b_loc': 'lumbar'}, True), t({CK('back'): 'yes', 'form.doctor.complaints.back_b_loc': 'cervical'}, False)])
dx('osteochondrosis', 'M42.1', {'all': [C('back'), {'not': F('form.doctor.complaints.back_b_loc', eq='lumbar')}]}, CM['back'],
   [t({CK('back'): 'yes', 'form.doctor.complaints.back_b_loc': 'cervical'}, True), t({CK('back'): 'yes'}, True), t({CK('back'): 'yes', 'form.doctor.complaints.back_b_loc': 'lumbar'}, False), t({}, False)])
dx('tension_headache', 'G44.2', {'all': [C('headache'), {'not': F(VS, gte=140)}]}, TR('головная боль, АД в норме', 'бош оғриғи, АБ меъёрда'),
   [t({CK('headache'): 'yes', VS: 120}, True), t({CK('headache'): 'yes'}, True), t({CK('headache'): 'yes', VS: 145}, False)])
# ---- прогноз ----
SRC = '99-zcare.js: facts, progn, стр. 118–157; комментарий кода: «NOT a validated scale»'
LVL = 'Уровень «высокий» в Прототипе зависит от числа совпавших причин — формат подсчёт не выражает; правило срабатывает на уровне «внимание».'
BMI = lambda n: {'calc': 'bmi', 'gte': n}
c2, c3 = 'scr.cvd.c2', 'scr.cvd.c3'
gl_hi = {'any': [{'all': [F(GLU + 'gc', eq='fast'), F(GLU + 'glu', gte=6.1)]}, F(GLU + 'glu', gte=7.8)]}
low_act = F(RISK + 'act', lt=150)
w_high = {'any': [{'all': [{'patient': 'sex', 'eq': 'f'}, F(ANT + 'waist', gt=80)]}, {'all': [{'patient': 'sex', 'eq': 'm'}, F(ANT + 'waist', gt=94)]}]}
chol = F(c3, **{'in': ['hi', 'st']})
rule('rule.progn.dm2', TR('Прогноз: риск сахарного диабета 2 типа', 'Прогноз: 2-тур қандли диабет хавфи'),
     {'all': [ADULT, BMI(25), {'not': F(c2, eq='dm')}, {'any': [F(c2, eq='pre'), F(RISK + 'fdm', eq='yes'), gl_hi, low_act, w_high]}]},
     [{'warn': TR('Повышен риск сахарного диабета 2 типа', '2-тур қандли диабет хавфи ошган')}, sug(('lab', 'glu'), ('lab', 'glupp'), ('lab', 'hba1c')), {'education': ['food', 'act', 'wt', 'glu']}],
     TR('ИМТ ≥ 25 и хотя бы одно: предиабет (ответ), наследственность по диабету, глюкоза натощак ≥ 6,1 или любая ≥ 7,8, активность < 150 мин/нед, талия > 80 (ж) / > 94 (м)',
        'ТВИ ≥ 25 ва камида биттаси: предиабет (жавоб), ирсият: диабет, оч қоринга глюкоза ≥ 6,1 ёки ҳар қандай ≥ 7,8, фаоллик < 150 дақ/ҳафта, бел айланаси > 80 (аёл) / > 94 (эркак)'),
     [t({'bmi': 31, RISK + 'fdm': 'yes'}, True, sex='m', age=45), t({'bmi': 22, RISK + 'fdm': 'yes'}, False, sex='m', age=45), t({'bmi': 31, c2: 'pre'}, True, sex='f', age=50),
      t({'bmi': 31, c2: 'dm', RISK + 'fdm': 'yes'}, False, sex='f', age=50), t({'bmi': 27, GLU + 'glu': 6.5, GLU + 'gc': 'fast'}, True, sex='m', age=30),
      t({'bmi': 27, GLU + 'glu': 6.5, GLU + 'gc': 'random'}, False, sex='m', age=30), t({'bmi': 27, ANT + 'waist': 85}, True, sex='f', age=30), t({'bmi': 27, ANT + 'waist': 85}, False, sex='m', age=30),
      t({'bmi': 31}, False, sex='m', age=45), t({'bmi': 31, RISK + 'fdm': 'yes'}, False, sex='m', age=16)], SRC, LVL + ' То же правило в старой адресации — rule.dm2_risk.')
rule('rule.progn.cvd', TR('Прогноз: риск сердечно-сосудистых заболеваний при ожирении', 'Прогноз: семизликда юрак-қон томир касалликлари хавфи'),
     {'all': [ADULT, BMI(30), {'any': [F(RISK + 'smoke', eq='current'), chol, F('scr.angina.a1', eq='yes'), F('scr.angina.a2', eq='yes'), F('scr.angina.a4', eq='yes')]}]},
     [{'warn': TR('Ожирение + факторы риска: высокий риск сердечно-сосудистых заболеваний', 'Семизлик + хавф омиллари: юрак-қон томир касалликлари хавфи юқори')}, sug(('lab', 'lip'), ('lab', 'ecg')), {'education': ['food', 'act', 'wt', 'smoke']}],
     TR('ИМТ ≥ 30 и хотя бы одно: курение, повышенный холестерин, боль в груди / при нагрузке, одышка', 'ТВИ ≥ 30 ва камида биттаси: чекади, холестерин юқори, кўкракда оғриқ/юкламада, ҳансираш'),
     [t({'bmi': 32, RISK + 'smoke': 'current'}, True, age=50), t({'bmi': 32, RISK + 'smoke': 'former'}, False, age=50), t({'bmi': 28, RISK + 'smoke': 'current'}, False, age=50), t({'bmi': 32, 'scr.angina.a4': 'yes'}, True, age=50), t({'bmi': 32, c3: 'st'}, True, age=50)], SRC,
     LVL + ' В Прототипе текст называет совпавшие причины — подстановку в текст формат не выражает.')
rule('rule.progn.mets', TR('Прогноз: признаки метаболического синдрома', 'Прогноз: метаболик синдром белгилари'),
     {'all': [ADULT, w_high, {'any': [F(VS, gte=130), F(VD, gte=85), {'all': [F(GLU + 'gc', eq='fast'), F(GLU + 'glu', gte=5.6)]}, chol]}]},
     [{'warn': TR('Признаки метаболического синдрома', 'Метаболик синдром белгилари')}, sug(('lab', 'lip'), ('lab', 'glu')), {'education': ['food', 'act', 'wt']}],
     TR('талия > 80 (ж) / > 94 (м) и хотя бы одно: АД ≥ 130/85, глюкоза натощак ≥ 5,6, холестерин', 'бел айланаси > 80 (аёл) / > 94 (эркак) ва камида биттаси: АБ ≥ 130/85, глюкоза ≥ 5,6, холестерин'),
     [t({ANT + 'waist': 96, VS: 135}, True, sex='m', age=50), t({ANT + 'waist': 90, VS: 135}, False, sex='m', age=50), t({ANT + 'waist': 90, VS: 135}, True, sex='f', age=50),
      t({ANT + 'waist': 96, VS: 120, VD: 80}, False, sex='m', age=50), t({ANT + 'waist': 96, GLU + 'glu': 5.8, GLU + 'gc': 'fast'}, True, sex='m', age=50), t({ANT + 'waist': 96, c3: 'hi'}, True, sex='m', age=50)], SRC, LVL)
rule('rule.progn.copd', TR('Прогноз: риск ХОБЛ', 'Прогноз: ЎСОК хавфи'),
     {'all': [{'patient': 'age', 'gte': 40}, F(RISK + 'smoke', **{'in': ['current', 'former']}), {'any': [F('scr.angina.a4', eq='yes'), C('cough'), C('dysp')]}]},
     [{'warn': TR('Риск ХОБЛ (курение + одышка / кашель)', 'ЎСОК хавфи (чекиш + ҳансираш/йўтал)')}, sug(('lab', 'spiro')), {'education': ['smoke']}],
     TR('курит или курил ранее, возраст ≥ 40, одышка или кашель', 'чекади ёки аввал чеккан, ёши ≥ 40, ҳансираш ёки йўтал'),
     [t({RISK + 'smoke': 'former', CK('cough'): 'yes'}, True, age=55), t({RISK + 'smoke': 'current', 'scr.angina.a4': 'yes'}, True, age=40), t({RISK + 'smoke': 'current', CK('cough'): 'yes'}, False, age=39),
      t({RISK + 'smoke': 'never', CK('cough'): 'yes'}, False, age=55), t({RISK + 'smoke': 'current'}, False, age=55)], SRC)
rule('rule.progn.pcos', TR('Прогноз: риск СПКЯ и метаболических нарушений', 'Прогноз: тухумдон поликистози / метаболик бузилишлар хавфи'),
     {'all': [ADULT, {'patient': 'sex', 'eq': 'f'}, BMI(30), F('scr.gyn.g1', eq='irr')]},
     [{'warn': TR('Ожирение + нерегулярный цикл: риск СПКЯ и метаболических нарушений', 'Семизлик + номунтазам цикл: тухумдон поликистози / метаболик бузилишлар')}, sug(('ref', 'gyn'), ('lab', 'glu')), {'education': ['food', 'wt']}],
     TR('женщина, ИМТ ≥ 30, нерегулярный цикл', 'аёл, ТВИ ≥ 30, номунтазам цикл'),
     [t({'bmi': 31, 'scr.gyn.g1': 'irr'}, True, sex='f', age=28), t({'bmi': 31, 'scr.gyn.g1': 'reg'}, False, sex='f', age=28), t({'bmi': 27, 'scr.gyn.g1': 'irr'}, False, sex='f', age=28), t({'bmi': 31, 'scr.gyn.g1': 'irr'}, False, sex='m', age=28)], SRC)
# ---- расчёты: пачка-лет и категория активности ----
SRC = '99-zexam2.js стр. 34–38: pyText, actText'
PYN = 'Расчёт «пачка-лет = сигарет в день ÷ 20 × стаж» формат условий не выражает: правило читает готовое значение calc «pack_years», которого в исполнителе (CALCS) пока нет — до расширения правило не срабатывает.'
rule('rule.calc.pack_years.copd', TR('Пачка-лет ≥ 10: риск ХОБЛ', 'Пачка-йил ≥ 10: ЎСОК хавфи'), {'all': [{'calc': 'pack_years', 'gte': 10}, {'calc': 'pack_years', 'lt': 20}]},
     [{'warn': TR('Пачка-лет — риск ХОБЛ (≥10)', 'Пачка-йил — ЎСОК хавфи (≥10)')}], TR('пачка-лет от 10 до 20', 'пачка-йил 10 дан 20 гача'),
     [t({'pack_years': 12}, True), t({'pack_years': 10}, True), t({'pack_years': 9.5}, False), t({'pack_years': 20}, False), t({}, False)], SRC, PYN)
rule('rule.calc.pack_years.high', TR('Пачка-лет ≥ 20: высокий риск', 'Пачка-йил ≥ 20: юқори хавф'), {'calc': 'pack_years', 'gte': 20},
     [{'warn': TR('Пачка-лет — высокий (≥20 — показание к скринингу рака лёгкого)', 'Пачка-йил — юқори (ўпка саратони скрининги кўрсатмаси ≥20)')}], TR('пачка-лет 20 и более', 'пачка-йил 20 ва ундан ортиқ'),
     [t({'pack_years': 20}, True), t({'pack_years': 35}, True), t({'pack_years': 19.9}, False), t({}, False)], SRC, PYN)
rule('rule.calc.activity.low', TR('Физическая активность: низкая (< 150 мин/нед)', 'Жисмоний фаоллик: паст (< 150 дақ/ҳафта)'), F(RISK + 'act', lt=150),
     [{'warn': TR('Физическая активность: ' + ru(I['nActLow']), 'Жисмоний фаоллик: ' + I['nActLow'].split('|')[0])}, {'education': ['act']}], TR('ВОЗ: ≥150 мин умеренной активности в неделю', 'ЖССТ: ҳафтасига ≥150 дақиқа ўртача фаоллик'),
     [t({RISK + 'act': 90}, True), t({RISK + 'act': 0}, True), t({RISK + 'act': 150}, False), t({}, False)], SRC, 'Текст «не хватает N мин» — подстановка расчёта в текст, формат не выражает.')
rule('rule.calc.activity.ok', TR('Физическая активность: достаточная (≥ 150 мин/нед)', 'Жисмоний фаоллик: етарли (≥ 150 дақ/ҳафта)'), F(RISK + 'act', gte=150),
     [{'note': TR('Физическая активность: ' + ru(I['nActOk']), 'Жисмоний фаоллик: ' + I['nActOk'].split('|')[0])}], TR('ВОЗ: ≥150 мин умеренной активности в неделю', 'ЖССТ: ҳафтасига ≥150 дақиқа ўртача фаоллик'),
     [t({RISK + 'act': 150}, True), t({RISK + 'act': 149}, False), t({}, False)], SRC)
