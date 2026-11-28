import json, glob, os
SRC = {
 'form.nurse.purpose': ('42-application.js: `purpBody`, `PRE_C`, `PRE_D`; осн. скрипт: `PURPOSES`', '3, 4'),
 'form.nurse.vitals': ('осн. скрипт: `nBody(nvit)`, `NVIT`, `missOf`; 99-zexam2.js стр. 21', '3, 5'),
 'form.nurse.anthropometry': ('осн. скрипт: `nBody(anth)`', '3, 6'),
 'form.nurse.triage': ('осн. скрипт: `TRI`, `TRIV`, `NGEN`, `URG`, `nBody(tri)`; 99-zexam2.js стр. 22; 99-zcare.js стр. 32–34', '3, 7, 15'),
 'form.nurse.glucose': ('осн. скрипт: `NEXP`, `nBody(exp)`, `missOf`', '3'),
 'form.nurse.risk': ('осн. скрипт: `NRISK`, `nBody(risk)`; 99-zcare.js стр. 29–33; 99-zexam2.js стр. 24–38', '3, 7, 8'),
 'scr.angina': ('95-screening.js: `QS[ang]` — **файл существовал, не менялся**', '9, 10'),
 'scr.cvd': ('95-screening.js: `QS[cvd]`', '9'), 'scr.onc': ('95-screening.js: `QS[onc]`', '9, 10'), 'scr.breast': ('95-screening.js: `QS[brs]`, `qResult0`', '9, 10'),
 'scr.gyn': ('95-screening.js: `QS[gyn]`, `hidden`, `qResult0`', '9, 10, 11'), 'scr.prostate': ('95-screening.js: `QS[prs]`, `qResult0`', '9, 11'),
 'scr.helminth': ('95-screening.js: `QS[hel]`', '9'), 'scr.speech3': ('95-screening.js: `QS[c3]`, `YNY`, `qResult0`', '7, 9'),
 'form.doctor.complaints': ('осн. скрипт: `CSYS`, `FACETS`, `CFACETS`, `F_COMMON`, `NO_COMMON`; 90-exam.js: своя жалоба', '19'),
 'form.doctor.morbi': ('осн. скрипт: `AM`, `cardBody(am)`; 99-zexam2.js: `amPost`', '20'), 'form.doctor.vitae': ('осн. скрипт: `AV`, `cardBody(av)`', '21'),
 'form.doctor.epid': ('90-exam.js: `EPI`, `YN`', '22'), 'form.doctor.objective': ('осн. скрипт: `GEN`, `OSYS`, `NDV`; 95-screening.js: `SYS_BY_PROFILE`', '23'),
 'form.doctor.physical': ('99-zausc.js: `AUS`, `GR`, `GRN`', '24'), 'form.doctor.outcome': ('осн. скрипт: `viewEnd`, тексты `out1`–`out4`, `dangerQ`, `vstatQ`', '35'),
 'dict.redflags': ('осн. скрипт: `TRI`', '3, 15'), 'dict.urgency': ('осн. скрипт: `URG`, `NROUTE`', '15'),
 'dict.vitals.norms': ('осн. скрипт: `vcrit` (таблица `R`), `vitHint0`, `bmiCat`; 95-screening.js стр. 389–404: `bandOf`, `HR`, `RR`', '5'),
 'dict.anthropometry.schedule': ('ТЗ (решение заказчика); для сравнения — 99-zcare.js: `anthPeriod`, `PERN`', '6'),
 'dict.complaints': ('осн. скрипт: `CSYS`, `FACETS`, `CFACETS`, `F_COMMON`, `NO_COMMON`, `C2O`', '19, 23'),
 'dict.icd10': ('осн. скрипт: `ICDTXT` (428) + `AMB` (37 кодов, которых нет в `ICDTXT`)', '25'), 'dict.dx.sex': ('99-zcare.js стр. 272: `MALE_ONLY`, `FEMALE_ONLY`', '26'),
 'dict.orders': ('осн. скрипт: `LABS`, `FDK`; 96-lab.js: `LEG`, `lc_*`; 20-labdata.js: `LAB`, `LP`; 99-zexam2.js: `LG`, `LEGG`; 10-referral.js; 99-zcare.js стр. 376–378', '29, 30'),
 'dict.specialists': ('осн. скрипт: `REFS`; 95-screening.js стр. 133', '31'), 'dict.education': ('осн. скрипт: `NEDU`; 99-zcare.js стр. 111–116', '14'),
 'dict.inn': ('99-zcare.js: `INNT`, `FORM`, `FREQ`, `DAYS`', '32'), 'dict.abbr': ('99-abbr.js: `G`', '38'),
 'dict.screening.programs': ('ТЗ, Приложение Ж.3; dmed/norms/o175/part2.md, прил. 6, пп. 11–34', '9, 29; ТЗ 7.1 Б'),
 'dict.risk.groups': ('ТЗ, Приложение Ж.2; o175/part2.md, прил. 6, п. 24; названия — 95-screening.js: `GNAME`', '12'),
 'card.nurse': ('42-application.js стр. 88: `NCARDS`; осн. скрипт стр. 1351; 95-screening.js стр. 267', '3'), 'card.doctor': ('90-exam.js: `CARDSL`; ТЗ 7.1 А', '16, 17, 18'),
 'route.clinic.visit': ('осн. скрипт: `stageOf`, `nurseFinish`, `signVisit`; структура версии 2 задана координатором', '15, 35, 37'),
}
RS = [('rule.suggest.byc.', '99-zcare.js стр. 381–384: `BYC`', '29'), ('rule.suggest.exam.', '99-zausc.js стр. 143–146', '24, 29'), ('rule.warn.exam.', '99-zausc.js стр. 146', '24'),
      ('rule.suggest.', 'осн. скрипт: `recs`, стр. 906–912', '29'), ('rule.dx.', 'осн. скрипт: `dxSuggest`, стр. 794–810', '25'), ('rule.progn.', '99-zcare.js: `progn`, стр. 129–157', '13'),
      ('rule.calc.', '99-zexam2.js стр. 34–38: `pyText`, `actText`', '8'), ('rule.dm2_risk', '**файл существовал, не менялся**', '13')]
rows = []
for p in sorted(glob.glob('/home/user/dmd/descriptions/*/*.json')):
    kd = p.split('/')[-2]
    if kd in ('roles', 'workplaces', 'vectors'): continue
    d = json.load(open(p)); c = d['code']
    if c in ('dict.org.node_types', 'dict.staff.norms'): continue
    if 'fields' in d:
        q = sum(1 for f in d['fields'] if f['type'] not in ('section', 'note', 'calc')); n = f"{len(d['fields'])} полей (вопросов {q}, вариантов {sum(len(f.get('options', [])) for f in d['fields'])})"
        kind = 'форма'
    elif kd == 'rules': n = f"{len(d['tests'])} примеров"; kind = 'правило'
    elif kd == 'cards': n = f"{len(d['steps'])} шагов"; kind = 'карточка'
    elif kd == 'routes': n = f"{len(d['transitions'])} перехода"; kind = 'маршрут'
    else:
        n = f"{len(d['items'])} записей" if 'items' in d else '7 взрослых показателей, 5 степеней АД, 5 детских полос, 6 категорий ИМТ'; kind = 'справочник'
        if c == 'dict.complaints': n = f"13 систем, {sum(len(s['complaints']) for s in d['items'])} жалоб, {len(d['facets'])} уточнений"
    if c in SRC: s, b = SRC[c]
    else: s, b = next((x[1], x[2]) for x in RS if c.startswith(x[0]))
    rows.append(f'| `{c}` | {kind} | {s} | {n} | {b} |')
print('\n'.join(rows))
