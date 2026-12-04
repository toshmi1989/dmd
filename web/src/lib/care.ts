import type { Text } from './forms';

export type CareEvent = { id: string; kind: 'patronage' | 'dispensary' | 'vaccination'; code: string; label: string; due_date: string; state: 'planned' | 'done' | 'missed' | 'cancelled'; risk: string | null; overdue: boolean; missed_late: boolean; patient_id: string;
  patient?: { id: string; full_name: string; sex: string; age: number; pregnant: boolean; allergies: string[] }; record?: Record<string, unknown> | null };
export type Pregnancy = { id: string; registered_on: string; edd: string; weeks_at_reg: number; late: boolean; risk: string; state: string; weeks_now: number | null; ended_on: string | null; outcome: string; child_patient_id: string | null };
export type DispItem = { id: string; nosology: string; icd: string; per_year: number; started_on: string; state: 'active' | 'exited'; basis: string; exited_on: string | null; exit_reason: string };
export type Vacc = { id: string; vaccine: string; dose_no: number; state: 'done' | 'refused' | 'exempt'; given_on: string | null; series: string; expiry: string | null; reaction: string; reason: string; review_on: string | null };
export type VacPlan = { vaccine: string; title: Text; dose_no: number; label: string; due: string; state: 'done' | 'refused' | 'exempt' | 'overdue' | 'soon' | 'planned'; given_on: string | null; review_on: string | null };
export type CareCard = { patient: { id: string; full_name: string; sex: string; age: number; birth_date: string; pregnant: boolean }; events: CareEvent[]; pregnancies: Pregnancy[]; dispensary: { items: DispItem[]; multimorbid: boolean; single_plan: boolean }; vaccinations: Vacc[];
  vac_plan: VacPlan[]; vac_calendar: { draft: boolean; basis: { ref?: string; note?: string } | null; source_url: string | null } };
export type Nosology = { code: string; no: number; icd: string[]; title: Text; min_per_year: number; duration: Text };
export type Outreach = { month: string; planned: number; done: number; cancelled: number; min_required: number; meets_minimum: boolean; served: number; items: { id: string; day: string; mahalla: string; state: string; reason: string; order_no: string; staff: string[]; services: string[]; report: { served: number } | null }[] };
