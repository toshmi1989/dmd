import { t, type Key } from '../../i18n';
import type { Patient } from '../../lib/visits';
import { Status, Tag } from '../../ui/kit';

const STAGE: Record<string, Key> = { registry: 'stage.registry', nurse: 'stage.nurse', doctor: 'stage.doctor', emergency: 'stage.emergency', done: 'stage.done' };
const SEX: Record<string, Key> = { f: 'patient.sex.f', m: 'patient.sex.m' };

/** Bemor sarlavhasi — doimiy: F.I.Sh., yosh, jins, allergiya, xavf guruhi, bosqich. */
export function PatientHead({ patient, stage, urgent, fixed }: { patient: Pick<Patient, 'full_name' | 'age' | 'sex' | 'allergies' | 'risk_group'>; stage: string; urgent?: boolean; fixed?: boolean }) {
  const item = (label: string, value: React.ReactNode) => <div className="phead__item"><span className="small">{label}</span><span>{value}</span></div>;
  return (
    <header className={`phead${fixed ? '' : ' phead--static'}`} aria-label={t('patient.header')}>
      <div className="grow"><p className="phead__name" data-patient-name>{patient.full_name}</p></div>
      {item(t('patient.age'), t('patient.ageValue', { n: patient.age }))}
      {item(t('patient.sex'), t(SEX[patient.sex] ?? 'patient.sex.f'))}
      {item(t('patient.allergy'), patient.allergies.length ? <Status kind="danger">{patient.allergies.join(', ')}</Status> : t('patient.allergy.none'))}
      {item(t('patient.risk'), patient.risk_group != null ? <Tag>{t('patient.riskValue', { n: patient.risk_group })}</Tag> : t('patient.risk.none'))}
      {item(t('patient.stage'), <span className="row">{urgent && <Status kind="danger">{t('queue.urgent')}</Status>}<Tag kind="accent">{t(STAGE[stage] ?? 'stage.other')}</Tag></span>)}
    </header>
  );
}
