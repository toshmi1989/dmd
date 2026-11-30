export type PilotMe = { survey_due: boolean; freeze_until: string | null; transfer_limit_s: number };
export type Remark = { id: string; created_at: string; kind: 'bug' | 'wish' | 'question'; severity: 'critical' | 'major' | 'minor'; text: string; where: string; role_code: string | null; node_id: string | null; data_loss: boolean; status: 'new' | 'in_work' | 'closed'; resolution: string; closed_at: string | null };
export type PilotConfig = { node_id: string | null; started_on: string | null; baseline_nurse_min: number | null; baseline_doctor_min: number | null; transfer_limit_s: number; freeze_until: string | null };
export type Criterion = { code: 'share' | 'no_loss' | 'nurse_time' | 'doctor_time' | 'critical_closed' | 'transfer'; state: 'ok' | 'fail' | 'no_data'; value: number | null; goal: number | null };
export type PilotReport = {
  since: string; visits: { total: number; signed: number; forms: number; auto_forms: number }; share: number | null; auto_share: number | null; stages: Record<string, { n: number; median_min: number }>;
  remarks: { total: number; per_user: number | null; by_severity: Record<string, number>; open: number; data_loss: number }; active_users: number;
  satisfaction: { avg: number | null; n: number }; transfer: { avg_s: number | null; n: number }; criteria: Criterion[]; success: boolean;
};
