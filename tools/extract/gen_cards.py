from common import *
st = lambda code, ru_, uz_, **kw: {'code': code, 'title': TR(ru_, uz_), **kw}
NF = ['form.nurse.purpose', 'form.nurse.vitals', 'form.nurse.anthropometry', 'form.nurse.triage', 'form.nurse.glucose', 'form.nurse.risk']
B = basis('undetermined', 'Порядок шагов — из Прототипа (ТЗ, Приложение Б.1, строка 3: 42-application.js стр. 88, NCARDS; антропометрия — внутри шага ЖВП, осн. скрипт стр. 1351; скрининг — 95-screening.js стр. 267).')
save('cards', {'code': 'card.nurse', 'version': 1, 'title': TR('Доврачебный осмотр', 'Шифокоргача кўрик'), 'basis': B, 'role': NURSE, 'stage': 'nurse', 'steps': [
  st('purpose', ru(I['cPurp']), I['cPurp'].split('|')[0], forms=[NF[0]]),
  st('vitals', ru(I['nVit']), I['nVit'].split('|')[0], forms=[NF[1]]),
  st('anthropometry', ru(I['nAnth']), I['nAnth'].split('|')[0], forms=[NF[2]], period_dict='dict.anthropometry.schedule'),
  st('triage', ru(I['nTri']), I['nTri'].split('|')[0], forms=[NF[3]]),
  st('glucose', 'Глюкоза (экспресс)', 'Глюкоза (экспресс)', forms=[NF[4]]),
  st('risk', ru(I['nRisk']), I['nRisk'].split('|')[0], forms=[NF[5]]),
  st('screening', 'Скрининг', 'Скрининг', select={'prefix': 'scr.'})]})
B2 = basis('undetermined', 'Порядок шагов — из Прототипа (ТЗ, Приложение Б.2, строка 18: 90-exam.js, CARDSL) и ТЗ 7.1 (история перед визитом: три карты целиком, просмотр обязателен).')
save('cards', {'code': 'card.doctor', 'version': 1, 'title': TR('Осмотр врача', 'Шифокор кўриги'), 'basis': B2, 'role': DOC, 'stage': 'doctor', 'history': {'require_seen': True, 'full': 3}, 'steps': [
  st('attention', 'Обратите внимание — данные медсестры', 'Эътибор беринг — ҳамшира маълумотлари', block='attention'),
  st('nurse', 'Доврачебный осмотр', 'Шифокоргача кўрик', forms=NF, readonly=True),
  st('screening', 'Скрининг', 'Скрининг', select={'prefix': 'scr.'}, readonly=True),
  st('complaints', ru(I['cCompl']), I['cCompl'].split('|')[0], forms=['form.doctor.complaints']),
  st('morbi', ru(I['cAm']), I['cAm'].split('|')[0], forms=['form.doctor.morbi']),
  st('vitae', ru(I['cAv']), I['cAv'].split('|')[0], forms=['form.doctor.vitae']),
  st('epid', 'Эпидемиологический анамнез', 'Эпидемиологик анамнез', forms=['form.doctor.epid']),
  st('objective', ru(I['cObj']), I['cObj'].split('|')[0], forms=['form.doctor.objective']),
  st('physical', 'Физикальное обследование', 'Физикал текширув', forms=['form.doctor.physical']),
  st('dx', 'Диагноз', 'Ташхис', block='dx'),
  st('plan', 'План и назначения', 'Режа ва тайинловлар', block='plan'),
  st('outcome', ru(I['outcome']), I['outcome'].split('|')[0], forms=['form.doctor.outcome']),
  st('sign', 'Подпись', 'Имзо', block='sign')]})
old = json.load(open('/home/user/dmd/descriptions/routes/route.clinic.visit.json', encoding='utf-8'))
n2d = next(x for x in old['transitions'] if x['from'] == 'nurse')
save('routes', {'code': 'route.clinic.visit', 'version': 2, 'title': old['title'], 'stages': ['registry', 'nurse', 'doctor', 'emergency', 'done'],
  'cards': {'nurse': 'card.nurse', 'doctor': 'card.doctor'},
  'transitions': [
    {'from': 'registry', 'to': 'nurse', 'who': ['role.registry']},
    {'from': 'nurse', 'to': 'doctor', 'who': ['role.nurse'], 'require': ['card.complete'], 'branch': [{'when': {'field': 'visit.danger', 'eq': 'yes'}, 'to': 'emergency'}], 'notify': n2d['notify'], 'sla_minutes': n2d['sla_minutes']},
    {'from': 'doctor', 'to': 'done', 'who': ['role.family_doctor'], 'require': ['card.complete', 'visit.dx', 'visit.signed']}]})
