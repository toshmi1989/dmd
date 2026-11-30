export type Referral = {
  id: string; kind: 'consult' | 'hosp'; state: string; urgent: boolean; reason: string; patient: { id: string; full_name: string; sex: string; birth_date: string; age: number; allergies: string[] };
  from: { id: string; name: string }; to: { id: string; name: string }; created_at: string; updated_at: string; due_at: string | null; overdue: boolean;
};
export type ReferralFull = Referral & {
  side: 'from' | 'to'; route: string; package: { visits: { date: string; purpose: string | null; dx: { code: string; title: { ru?: string; uz?: string } }[]; attention: unknown[]; risk_group: number | null }[] };
  conclusion: { text: string; recommendations: string } | null; decline: { reason: string } | null; epicrisis: { diagnosis: string; outcome: string; treatment: string; recommendations: string } | null;
  steps: { from: string | null; to: string; at: string; role: string | null }[]; moves: { to: string; who: string[]; require: string[] }[];
};
export type NetCard = { patient: Referral['patient']; documents: { id: string; signed_at: string; text: { title: string; lines: string[] }[]; dx: { code: string }[] }[] };
export type Target = { id: string; name: string; type: string };
