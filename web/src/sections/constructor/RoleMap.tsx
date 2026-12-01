import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, put } from '../../lib/api';
import type { CnPackageFull, MapRole, MapStage, RoleMapData } from '../../lib/constructor';
import { Btn, ErrorNote, Field, Note, Select, Skeleton, Status, Tag } from '../../ui/kit';

/* Rollar xaritasi: har bir rol uchun ish oʻrni boʻlimlari, bosqichlar, kartalar va savolnomalar — bir joyda. Matnlar va tartib shu yerning oʻzida tahrirlanadi;
   har bir oʻzgarish «ishchi paket»ka qoralama boʻlib tushadi: tekshiruv, izoh va eʼlon — paketda. */

type Json = Record<string, unknown>;
type Text = { ru?: string; uz?: string };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

function TitlePair({ id, value, onSave }: { id: string; value?: Text; onSave: (v: Text) => void }) {
  const [v, setV] = useState<Text>(value ?? {});
  const same = (v.ru ?? '') === (value?.ru ?? '') && (v.uz ?? '') === (value?.uz ?? '');
  return (
    <div className="row" data-title-pair={id}>
      <Field id={`${id}-uz`} label="uz" value={v.uz ?? ''} onChange={x => setV({ ...v, uz: x })} />
      <Field id={`${id}-ru`} label="ru" value={v.ru ?? ''} onChange={x => setV({ ...v, ru: x })} />
      {!same && <Btn level="secondary" icon="check" id={`${id}-save`} onClick={() => onSave(v)}>{t('map.saveTitle')}</Btn>}
    </div>
  );
}

export function RoleMap({ working, ensure, openEditor, openPackage }: { working: string | null; ensure: () => Promise<string>; openEditor: (code: string) => void; openPackage: () => void }) {
  const qc = useQueryClient();
  const map = useQuery({ queryKey: ['cn', 'map', working], queryFn: () => get<RoleMapData>(`/api/constructor/map${working ? `?package_id=${working}` : ''}`) });
  const pkg = useQuery({ queryKey: ['cn', 'pkg', working], queryFn: () => get<CnPackageFull>(`/api/constructor/packages/${working}`), enabled: !!working });
  const [sel, setSel] = useState('role.nurse');
  const [err, setErr] = useState('');
  /* Tavsifni oʻzgartirish: ishchi paket bor-yoʻqligini tekshiradi, tavsifning joriy (qoralama yoki eʼlon qilingan) matnini oladi, oʻzgartiradi va qoralamaga yozadi. */
  const edit = useMutation({
    mutationFn: async ({ code, fn }: { code: string; fn: (c: Json) => void }) => {
      const id = await ensure();
      const cur = (await get<CnPackageFull>(`/api/constructor/packages/${id}`)).drafts.find(d => d.code === code)?.content ?? (await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(code)}`)).content;
      const c = clone(cur);
      fn(c);
      await put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(code)}`, { content: c });
    },
    onSuccess: () => { setErr(''); void qc.invalidateQueries({ queryKey: ['cn'] }); },
    onError: e => setErr(errorText(e)),
  });
  /* Umumiy ish oʻrnidan ajratish: rolga oʻz ish oʻrni (boʻlimlar nusxasi bilan) beriladi — boshqa rollar oʻzgarmaydi. */
  const separate = useMutation({
    mutationFn: async (r: MapRole) => {
      const id = await ensure();
      const code = `wp.${r.code.replace('role.', '')}`;
      await put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(code)}`, { content: { code, version: 1, title: r.title, sections: clone(r.workplace!.sections) } });
      const role = (await get<{ content: Json }>(`/api/descriptions/${encodeURIComponent(r.code)}`)).content;
      await put(`/api/constructor/packages/${id}/drafts/${encodeURIComponent(r.code)}`, { content: { ...clone(role), workplace: code } });
    },
    onSuccess: () => { setErr(''); void qc.invalidateQueries({ queryKey: ['cn'] }); },
    onError: e => setErr(errorText(e)),
  });
  if (map.isPending) return <Skeleton rows={6} />;
  if (map.isError) return <ErrorNote error={map.error} retry={() => void map.refetch()} />;
  const data = map.data;
  const role: MapRole | undefined = data.roles.find(r => r.code === sel) ?? data.roles[0];
  const forms = data.forms;
  const changes = pkg.data?.drafts.length ?? 0;
  const run = (code: string, fn: (c: Json) => void) => edit.mutate({ code, fn });
  const shared = role?.workplace ? (data.workplace_users[role.workplace.code] ?? []).filter(x => x !== role.code) : [];

  const moveSection = (wp: string, i: number, d: number) => run(wp, c => { const s = c['sections'] as Json[]; const j = i + d; if (j >= 0 && j < s.length) [s[i], s[j]] = [s[j]!, s[i]!]; });
  const stepEdit = (card: string, i: number, fn: (s: Json) => void) => run(card, c => { fn((c['steps'] as Json[])[i]!); });

  return (
    <div className="role-map" data-role-map>
      <div className="row row--between" id="work-bar">
        <span>{working ? <Tag kind="info">{t('map.working', { n: changes })}</Tag> : <span className="muted small">{t('map.noWorking')}</span>}</span>
        {working && <Btn level="primary" id="map-publish" icon="check" onClick={openPackage}>{t('map.review')}</Btn>}
      </div>
      {err && <Note kind="danger" title={err} />}
      <div className="cols cols--tree">
        <nav aria-label={t('map.roles')} className="stack stack--tight">
          <p className="label-caps">{t('map.pick')}</p>
          {([['clinical', data.roles.filter(r => r.stages.length > 0 || r.moves.length > 0)], ['admin', data.roles.filter(r => r.stages.length === 0 && r.moves.length === 0)]] as const).map(([g, rs]) => <div key={g} className="stack stack--tight"><p className="label-caps small">{t(g === 'clinical' ? 'map.group.clinical' : 'map.group.admin')}</p>
          {[...rs].sort((a, b) => loc(a.title).localeCompare(loc(b.title))).map(r => (
            <button key={r.code} type="button" className="list-row" aria-current={r.code === role?.code ? 'true' : undefined} data-role-pick={r.code} onClick={() => setSel(r.code)}>
              <span className="grow stack stack--tight"><span className="strong">{loc(r.title)}</span><span className="small muted">{r.workplace ? r.workplace.sections.length : 0} {t('map.sectionsShort')} · {r.stages.length} {t('map.stagesShort')}</span></span>
              {(r.draft || r.workplace?.draft || r.stages.some(s => s.draft)) && <Status kind="warn">{t('map.changed')}</Status>}
            </button>))}</div>)}
        </nav>
        {role && (
          <div className="stack" data-role={role.code}>
            <h2>{loc(role.title)} <code className="tech mono small">{role.code}</code></h2>
            <p className="small muted tech">{t('map.permissions', { n: role.permissions.length })}: {role.permissions.join(', ')}</p>

            <section className="card stack" aria-label={t('map.workplace')} data-block="workplace"><h3>{t('map.workplace')}</h3>
              {!role.workplace ? <p className="muted">{t('map.noWorkplace')}</p> : <>
                <p className="small"><code className="tech mono">{role.workplace.code}</code> {role.workplace.draft && <Status kind="warn">{t('map.changed')}</Status>}</p>
                {shared.length > 0 && <Note kind="warn" title={t('map.shared', { list: shared.join(', ') })} text={t('map.sharedText')} />}
                {shared.length > 0 && <div className="row"><Btn level="secondary" icon="plus" id="map-separate" busy={separate.isPending} onClick={() => separate.mutate(role)}>{t('map.separate')}</Btn></div>}
                <ul className="plain-list stack stack--tight">{role.workplace.sections.map((s, i) => (
                  <li key={s.code} className="card stack stack--tight" data-section={s.code}>
                    <div className="row row--between"><span className="strong">{loc(s.title)} <code className="tech mono small">{s.code}</code></span>
                      <span className="row"><Btn level="text" onClick={() => moveSection(role.workplace!.code, i, -1)}>{t('cn.wp.up')}</Btn><Btn level="text" onClick={() => moveSection(role.workplace!.code, i, 1)}>{t('cn.wp.down')}</Btn>
                        <Btn level="text" onClick={() => run(role.workplace!.code, c => { (c['sections'] as Json[]).splice(i, 1); })}>{t('map.removeSection')}</Btn></span></div>
                    <TitlePair key={`${s.code}${loc(s.title)}`} id={`sec-${s.code}`} value={s.title} onSave={v => run(role.workplace!.code, c => { ((c['sections'] as Json[])[i] as Json)['title'] = v; })} />
                  </li>))}</ul>
                <NewSection onAdd={(code, ru, uz) => run(role.workplace!.code, c => { (c['sections'] as Json[]).push({ code, title: { ru, uz } }); })} existing={role.workplace.sections.map(s => s.code)} />
                <div className="row"><Btn level="secondary" icon="edit" onClick={() => openEditor(role.workplace!.code)}>{t('map.openEditor')}</Btn></div>
              </>}
            </section>

            <section className="card stack" aria-label={t('map.stages')} data-block="stages"><h3>{t('map.stages')}</h3>
              {role.stages.length === 0 && <p className="muted">{t('map.noStages')}</p>}
              {role.stages.map(st => <Stage key={st.card} st={st} forms={forms} run={run} stepEdit={stepEdit} openEditor={openEditor} />)}
            </section>

            <section className="card stack stack--tight" aria-label={t('map.moves')} data-block="moves"><h3>{t('map.moves')}</h3>
              {role.moves.length === 0 ? <p className="muted">{t('map.noMoves')}</p> : <table className="table"><thead><tr><th>{t('map.route')}</th><th>{t('map.step')}</th><th>SLA</th><th /></tr></thead>
                <tbody>{role.moves.map((m, i) => <tr key={i}><td className="small">{loc(m.route_title)}</td><td><code className="tech mono">{m.from} → {m.to}</code></td><td className="n">{m.sla ?? '—'}</td><td><Btn level="text" onClick={() => openEditor(m.route)}>{t('map.openRoute')}</Btn></td></tr>)}</tbody></table>}
            </section>
          </div>)}
      </div>
    </div>
  );
}

function NewSection({ onAdd, existing }: { onAdd: (code: string, ru: string, uz: string) => void; existing: string[] }) {
  const [f, setF] = useState({ code: '', ru: '', uz: '' });
  const ok = f.code.trim() && f.ru.trim() && f.uz.trim() && !existing.includes(f.code.trim());
  return (
    <div className="row" data-section-new>
      <Field id="mp-new-code" label={t('cn.field.code')} value={f.code} onChange={v => setF({ ...f, code: v.toLowerCase() })} mono pattern={/^[a-z0-9_]*$/} />
      <Field id="mp-new-uz" label="uz" value={f.uz} onChange={v => setF({ ...f, uz: v })} /><Field id="mp-new-ru" label="ru" value={f.ru} onChange={v => setF({ ...f, ru: v })} />
      <Btn level="secondary" icon="plus" id="mp-add-section" why={ok ? [] : [t('cn.field.code')]} whyLead={t('common.because')} onClick={() => { onAdd(f.code.trim(), f.ru, f.uz); setF({ code: '', ru: '', uz: '' }); }}>{t('cn.wp.add')}</Btn>
    </div>
  );
}

function Stage({ st, forms, run, stepEdit, openEditor }: { st: MapStage; forms: RoleMapData['forms']; run: (code: string, fn: (c: Json) => void) => void; stepEdit: (card: string, i: number, fn: (s: Json) => void) => void; openEditor: (code: string) => void }) {
  const [pick, setPick] = useState<Record<number, string>>({});
  return (
    <article className="stack" data-stage={st.card}>
      <div className="row row--between"><h4>{loc(st.title)} <code className="tech mono small">{st.card}</code> {st.draft && <Status kind="warn">{t('map.changed')}</Status>}</h4>
        <span className="small muted">{t('map.stage')}: <code className="tech mono">{st.stage}</code></span></div>
      <TitlePair key={`${st.card}${loc(st.title)}`} id={`card-${st.card}`} value={st.title} onSave={v => run(st.card, c => { c['title'] = v; })} />
      <ol className="plain-list stack stack--tight">{st.steps.map((s, i) => (
        <li key={`${s.code}${i}`} className="card stack stack--tight" data-step={s.code ?? undefined}>
          <div className="row row--between"><span><Tag kind="info">{i + 1}</Tag> <code className="tech mono">{s.code}</code>{s.block ? <> · <span className="small muted">{t('map.block')}: {s.block}</span></> : null}</span>
            <span className="row"><Btn level="text" onClick={() => run(st.card, c => { const a = c['steps'] as Json[]; if (i > 0) [a[i - 1], a[i]] = [a[i]!, a[i - 1]!]; })}>{t('cn.wp.up')}</Btn><Btn level="text" onClick={() => run(st.card, c => { const a = c['steps'] as Json[]; if (i < a.length - 1) [a[i + 1], a[i]] = [a[i]!, a[i + 1]!]; })}>{t('cn.wp.down')}</Btn>
              <Btn level="text" onClick={() => run(st.card, c => { (c['steps'] as Json[]).splice(i, 1); })}>{t('map.removeSection')}</Btn></span></div>
          <TitlePair key={`${i}${loc(s.title)}`} id={`step-${st.card}-${i}`} value={s.title} onSave={v => stepEdit(st.card, i, step => { step['title'] = v; })} />
          {s.forms.length > 0 && <div className="row" data-step-forms>{s.forms.map(f => (
            <span key={f.code} className="row" data-form-chip={f.code}><span className="tech"><Tag kind={f.exists ? 'ok' : 'danger'}>{f.code}</Tag></span><span className="small muted">{loc(f.title)} · {f.fields}</span>
              {f.draft && <Status kind="warn">{t('map.changed')}</Status>}
              {f.exists && !s.selected && <Btn level="text" icon="edit" data-edit-form={f.code} onClick={() => openEditor(f.code)}>{t('map.editQuestions')}</Btn>}
              {f.exists && s.selected && <Btn level="text" icon="edit" onClick={() => openEditor(f.code)}>{t('map.editQuestions')}</Btn>}
              {!s.selected && <Btn level="text" onClick={() => stepEdit(st.card, i, step => { step['forms'] = (step['forms'] as string[]).filter(x => x !== f.code); })}>{t('map.removeSection')}</Btn>}</span>))}</div>}
          {!s.selected && !s.block && <div className="row"><Select id={`add-${st.card}-${i}`} label={t('map.addForm')} value={pick[i] ?? ''} onChange={v => setPick({ ...pick, [i]: v })} options={[{ v: '', l: '—' }, ...forms.filter(f => !s.forms.some(x => x.code === f.code)).map(f => ({ v: f.code, l: `${f.code} · ${loc(f.title)}` }))]} />
            <Btn level="secondary" icon="plus" why={pick[i] ? [] : [t('map.addForm')]} whyLead={t('common.because')} onClick={() => { stepEdit(st.card, i, step => { step['forms'] = [...((step['forms'] as string[] | undefined) ?? []), pick[i]!]; }); setPick({ ...pick, [i]: '' }); }}>{t('map.add')}</Btn></div>}
        </li>))}</ol>
      <div className="row"><Btn level="secondary" icon="edit" onClick={() => openEditor(st.card)}>{t('map.openCard')}</Btn>{st.routes.map(r => <Btn key={r} level="text" onClick={() => openEditor(r)}>{t('map.openRoute')}: {r}</Btn>)}</div>
    </article>
  );
}
