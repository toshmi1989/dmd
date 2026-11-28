from common import *
from gen_forms import UND, F_SEX, yes_
FC = {'onset': ['sudden', 'gradual'], 'dur': ['d1_3', 'd4_7', 'w1_4', 'm1_6', 'm6plus'], 'int': ['mild', 'moderate', 'severe'], 'dyn': ['worse', 'same', 'better'],
      'cough_t': ['dry', 'wet'], 'sput': ['mucous', 'purulent', 'bloody'], 'temp': ['t37_38', 't38_39', 't39plus'], 'ha_loc': ['occipital', 'frontal', 'temporal', 'diffuse'],
      'ha_tr': ['bp', 'stress', 'morning', 'none'], 'ch_ch': ['pressing', 'stabbing', 'burning'], 'ch_tr': ['exertion', 'rest'], 'ch_irr': ['left_arm', 'jaw', 'none'],
      'ch_len': ['lt5', 'm5_20', 'gt20'], 'ab_loc': ['epigastric', 'right_hypochondrium', 'left_hypochondrium', 'periumbilical', 'right_iliac', 'left_iliac', 'suprapubic'],
      'ab_tr': ['after_meal', 'fasting', 'unrelated'], 'dy_tr': ['exertion', 'rest', 'night'], 'ed_loc': ['legs', 'face', 'generalized'],
      'j_loc': ['knees', 'hips', 'hands', 'shoulders', 'multiple'], 'b_loc': ['cervical', 'thoracic', 'lumbar'], 'b_irr': ['leg', 'none'], 'side': ['right', 'left', 'both']}
FAC = M['FACETS']
assert ru(FAC['dur'][1][0]) == '1–3 дня' and ru(FAC['ab_loc'][1][0]) == 'Эпигастрий' and ru(FAC['b_loc'][1][2]) == 'Поясничный' and ru(FAC['ch_tr'][1][1]) == 'В покое' and ru(FAC['ch_len'][1][2]) == 'более 20 мин' and ru(FAC['b_irr'][1][0]) == 'В ногу' and ru(FAC['cough_t'][1][1]) == 'С мокротой'
def facets_of(c):
    return M['CFACETS'].get(c, []) + [f for f in M['F_COMMON'] if f not in M['NO_COMMON'].get(c, [])]

# ---------- form.doctor.complaints ----------
cf = [fld('none', 'yesno', TI('noCompl'), DOC, required=False)]
for s in M['CSYS']:
    fem = len(s) > 3 and s[3] == 'F'
    sec = {'code': 'sec_' + s[0], 'type': 'section', 'label': T(s[1])}
    if fem: sec['show_if'] = F_SEX
    cf.append(sec)
    for c, lab in s[2]:
        cf.append(fld(c, 'yesno', T(lab), DOC, required=False, normal='no', show_if=F_SEX if fem else None))
        for f in facets_of(c):
            cond = yes_(c)
            if len(FAC[f]) > 2:      # уточнение зависит от другого уточнения (мокрота — при кашле с мокротой)
                dep, val = FAC[f][2], FAC[f][3]
                cond = {'all': [yes_(c), {'field': f'{c}_{dep}', 'eq': FC[dep][[ru(x) for x in FAC[dep][1]].index(ru(val))]}]}
            cf.append(fld(f'{c}_{f}', 'choice', T(FAC[f][0]), DOC, required=False, show_if=cond, options=opts(FAC[f][1], FC[f])))
cf.append(fld('other', 'text', TR('Другая жалоба (своими словами)', 'Бошқа шикоят (ўз сўзлари билан)'), DOC, required=False))
save('forms', {'code': 'form.doctor.complaints', 'version': 1, 'title': TI('cCompl'),
  'basis': UND('осн. скрипт: CSYS, FACETS, CFACETS, F_COMMON, NO_COMMON, cardBody(compl); 90-exam.js: customComplHtml'), 'fields': cf})

# ---------- form.doctor.morbi ----------
A = M['AM']
tr_yes = {'field': 'tr', 'in': ['self', 'prescribed']}
save('forms', {'code': 'form.doctor.morbi', 'version': 1, 'title': TI('cAm'),
  'basis': UND('осн. скрипт: AM, cardBody(am), missOf(am); 99-zexam2.js: amPost (несколько причин)'),
  'fields': [
    fld('ep', 'choice', T(A['ep'][0]), DOC, required=True, options=opts(A['ep'][1], ['first', 'repeat', 'exacerbation'])),
    fld('cause', 'multi', T(A['cause'][0]), DOC, required=False, options=opts(A['cause'][1], ['cold', 'contact', 'stress', 'exertion', 'diet', 'missed_meds', 'unknown'])),
    fld('tr', 'choice', T(A['tr'][0]), DOC, required=False, options=opts(A['tr'][1], ['none', 'self', 'prescribed'])),
    fld('eff', 'choice', T(A['eff'][0]), DOC, required=False, show_if=tr_yes, options=opts(A['eff'][1], ['effective', 'partial', 'none'])),
    fld('adh', 'choice', T(A['adh'][0]), DOC, required=False, options=opts(A['adh'][1], ['regular', 'irregular', 'not_taking'])),
    fld('note', 'text', TI('note'), DOC, required=False),
  ]})

# ---------- form.doctor.vitae ----------
V_ = M['AV']; upd = {'field': 'mode', 'eq': 'upd'}
save('forms', {'code': 'form.doctor.vitae', 'version': 1, 'title': TI('cAv'),
  'basis': UND('осн. скрипт: AV, cardBody(av), missOf(av); 99-zexam2.js: avPost'),
  'fields': [
    fld('mode', 'choice', TI('cAv'), DOC, required=True, options=opts([I['avSame'], I['avUpd']], ['same', 'upd'])),
    fld('smoke', 'choice', T(V_['smoke'][0]), DOC, required=False, show_if=upd, options=opts(V_['smoke'][1], ['never', 'current', 'former'])),
    fld('alco', 'choice', T(V_['alco'][0]), DOC, required=False, show_if=upd, options=opts(V_['alco'][1], ['none', 'occasional', 'regular'])),
    fld('act', 'choice', T(V_['act'][0]), DOC, required=False, show_if=upd, options=opts(V_['act'][1], ['sufficient', 'low'])),
    fld('salt', 'choice', T(V_['salt'][0]), DOC, required=False, show_if=upd, options=opts(V_['salt'][1], ['normal', 'excess'])),
  ]})

# ---------- form.doctor.epid ----------
ef = []
YN3 = EXAM['YN']
for q in EXAM['EPI']:
    if q['t'] == 'yn':
        ef.append(fld(q['k'], 'choice', T(q['l']), DOC, required=True, normal='no', options=[{'code': c, 'label': T(l)} for c, l in YN3]))
        if q.get('more'):
            m = next(x for x in EXAM['EPI'] if x['k'] == q['more'])
            ef.append(fld(m['k'], 'text', T(m['l']), DOC, required=False, show_if=yes_(q['k'])))
    elif not q.get('hide'):
        ef.append(fld(q['k'], 'text', T(q['l']), DOC, required=False))
save('forms', {'code': 'form.doctor.epid', 'version': 1, 'title': T(I.get('cEpi', 'Эпидемиологик анамнез|Эпидемиологический анамнез')),
  'basis': UND('90-exam.js: EPI, YN, epiBody, missOf(epi)'), 'fields': ef})

# ---------- form.doctor.objective ----------
OF = {'skin': ['pale', 'jaundice', 'cyanosis', 'rash', 'leg_edema', 'face_edema', 'dry'], 'lymph': ['cervical', 'submandibular', 'axillary', 'tender'],
      'ent': ['throat_hyperemia', 'tonsils_enlarged', 'tonsil_plaque', 'nasal_obstruction', 'nasal_discharge', 'eardrum_hyperemia'],
      'resp': ['harsh', 'weak', 'dry_rales', 'wet_rales', 'crepitation', 'dullness', 'exp_dyspnea'],
      'cv': ['muffled', 'irregular', 'accent2_aorta', 'systolic_murmur', 'tachycardia', 'bradycardia', 'jvd'],
      'gi': ['epigastric_tender', 'rhyp_tender', 'riliac_tender', 'bloating', 'hepatomegaly', 'guarding', 'blumberg', 'murphy'],
      'uro': ['cva_right', 'cva_left', 'suprapubic_tender'], 'endo': ['thyroid_enlarged', 'nodule', 'tremor', 'exophthalmos'],
      'msk': ['joint_swelling', 'joint_deformity', 'limited_motion', 'paravertebral_tender', 'lasegue'],
      'neuro': ['face_asymmetry', 'speech', 'paresis', 'romberg', 'nystagmus', 'meningeal'], 'eye': ['conj_hyperemia', 'icteric_sclera', 'low_acuity'],
      'psy': ['anxiety', 'low_mood', 'memory'], 'breast': ['lump', 'asymmetry', 'nipple_discharge', 'skin_change', 'axillary_nodes'],
      'gynsys': ['discharge', 'bloody_discharge', 'lower_abd_pain', 'need_gyn'], 'malegu': ['difficult_urination', 'frequent_urination', 'inflammation', 'mass'],
      'devel': ['growth_mismatch', 'speech_delay', 'psychomotor_delay', 'vaccination_gap'], 'geri': ['memory_loss', 'unsteady_gait', 'fall_risk', 'vision_hearing_loss']}
age = lambda op, n: {'patient': 'age', op: n}
M_SEX = {'patient': 'sex', 'eq': 'm'}
PROFILE = {'breast': {'all': [F_SEX, age('gte', 18)]}, 'gynsys': {'all': [F_SEX, age('gte', 18)]}, 'malegu': {'all': [M_SEX, age('gte', 40)]}, 'devel': age('lt', 18), 'geri': age('gte', 65)}
for s in SCR['SYS_BY_PROFILE']:     # условия сверены с кодом Прототипа
    exp = {'breast': 'f => f.F && f.adult', 'gynsys': 'f => f.F && f.adult', 'malegu': 'f => f.M && f.age >= 40', 'devel': 'f => f.child', 'geri': 'f => f.age >= 65'}[s['id']]
    assert s['ok'] == 'FN:' + exp, s['ok']
G_ = M['GEN']
LV3 = [None, 'warn', 'danger']
of = [
  {'code': 'sec_general', 'type': 'section', 'label': TR('Общий осмотр', 'Умумий кўрик')},
  fld('state', 'choice', T(G_['state'][0]), DOC, required=True, normal='satisfactory', options=opts(G_['state'][1], ['satisfactory', 'moderate', 'severe'], LV3)),
  fld('cons', 'choice', T(G_['cons'][0]), DOC, required=True, normal='clear', options=opts(G_['cons'][1], ['clear', 'confused', 'depressed'], LV3)),
  fld('body', 'choice', T(G_['body'][0]), DOC, required=False, options=opts(G_['body'][1], ['normosthenic', 'asthenic', 'hypersthenic'])),
  {'code': 'sec_systems', 'type': 'section', 'label': TR('Системы', 'Тизимлар'), 'hint': TI('objHint')},
]
ST = [{'code': 'norm', 'label': TI('norm')}, {'code': 'path', 'label': TI('path'), 'level': 'warn'}] + [{'code': c, 'label': T(l)} for c, l in M['NDV']]
OBJ_SYS = []
for o in M['OSYS'] + [s['row'] for s in SCR['SYS_BY_PROFILE']]:
    sid, cond = o[0], PROFILE.get(o[0])
    path = {'field': sid, 'eq': 'path'}
    of.append(fld(sid, 'choice', T(o[1]), DOC, required=False, normal='norm', options=ST, hint=T(o[2]), show_if=cond))
    of.append(fld(sid + '_f', 'multi', TR('Находки', 'Топилмалар'), DOC, required=False, show_if=path, options=opts(o[3], OF[sid])))
    of.append(fld(sid + '_note', 'text', TI('note'), DOC, required=False, show_if=path))
    OBJ_SYS.append((sid, o))
save('forms', {'code': 'form.doctor.objective', 'version': 1, 'title': TI('cObj'),
  'basis': UND('осн. скрипт: GEN, OSYS, NDV, cardBody(obj), missOf(obj); 95-screening.js: SYS_BY_PROFILE (системы по полу и возрасту)'), 'fields': of})

# ---------- form.doctor.physical ----------
PH = {'resp': TR('Лёгкие', 'Ўпка'), 'cv': TR('Сердце', 'Юрак'), 'gi': TR('Живот', 'Қорин')}
pf = []
for sid in ['resp', 'cv', 'gi']:
    pf.append({'code': 'sec_' + sid, 'type': 'section', 'label': PH[sid]})
    for key, lab, options, multi, normal in AUSC['AUS'][sid]:
        grp = AUSC['GRN'][AUSC['GR'].get(key, 'aus')]
        o = [{'code': c, 'label': T(l)} for c, l, _ in options]
        kw = {'hint': T(grp)}
        if multi: pf.append(fld(f'{sid}_{key}', 'multi', T(lab), DOC, required=False, options=o, **kw))
        else: pf.append(fld(f'{sid}_{key}', 'choice', T(lab), DOC, required=False, normal=normal, options=o, **kw))
save('forms', {'code': 'form.doctor.physical', 'version': 1, 'title': TR('Физикальное обследование', 'Физикал текширув'),
  'basis': UND('99-zausc.js: AUS, NORMAL, GR, GRN'), 'fields': pf})

# ---------- form.doctor.outcome ----------
inter = {'field': 'vstat', 'eq': 'interrupted'}
save('forms', {'code': 'form.doctor.outcome', 'version': 1, 'title': TI('outcome'),
  'basis': UND('осн. скрипт: viewEnd, missOf(sign), тексты out1–out4, dangerQ, vstatQ, irrPh, nextVisit'),
  'fields': [
    fld('out', 'choice', TI('outcome'), DOC, required=False, options=opts([I['out1'], I['out2'], I['out3'], I['out4']], ['ambulatory', 'observation', 'referral', 'hospitalization'])),
    fld('danger', 'choice', TI('dangerQ'), DOC, required=False, options=opts(['Ҳа|Да', 'Йўқ|Нет', 'Тегишли эмас|Не применимо'], ['yes', 'no', 'na'])),
    fld('vstat', 'choice', TI('vstatQ'), DOC, required=False, options=opts(['Якунланган|Завершён', 'Узилган|Прерван'], ['completed', 'interrupted'])),
    fld('irr', 'text', TI('irrPh'), DOC, required=False, show_if=inter, require_if=inter),
    fld('next', 'date', TI('nextVisit'), DOC, required=False),
  ]})
