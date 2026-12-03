import type { FormDesc, Run, Text } from './forms';

/* Buyurtmalar va natijalar (3-bosqich): laboratoriya. Server hisoblagan bayroqlar va hisoblangan qiymatlar mijozda qayta hisoblanmaydi. */
export const ORDER_POLL_SECONDS = 15;
export type Flag = 'N' | 'L' | 'H' | 'A';
export type LabRef = { lo?: number; hi?: number; sel?: { code: string; title: Text; normal: boolean }[]; text_only?: boolean };
export type LabParam = { code: string; title: Text; unit: string; ref: LabRef; ref_text?: Text | null; loinc?: string; calc?: string | null; decimals?: number | null; value: number | string | null; flag: Flag | null };
export type LabTube = { color: string; blood: boolean; short: Text; note: Text };
export type LabTest = { code: string; title: Text; material: Text | null; tube: LabTube | null; tube_code?: string | null; tat: Text | null; prep: Text[]; levels: string[]; params: LabParam[] };
export type RefContext = {
  purpose?: string; reason?: { text?: Text | string | null } | null; diagnosis: { code: string; title: Text; kind?: string }[]; complaints: Text[];
  booking?: { doctor: { name: Text }; room: string; date: string; time: string } | null;
  vitals: { sys?: number | null; dia?: number | null; hr?: number | null; temp?: number | null; height?: number | null; weight?: number | null; bmi?: number | null };
};
export type PriorOrder = { id: string; date: string; abnormal?: number | null; conclusion?: string | null };
export type OrderBrief = {
  context?: RefContext | null; prior_orders?: PriorOrder[];
  id: string; visit_id: string; kind: string; code: string; state: 'ordered' | 'collected' | 'sent' | 'received' | 'rejected' | 'draft' | 'resulted' | 'confirmed' | 'reviewed'; urgent: boolean; titles: Text[];
  patient: { id: string; full_name: string; sex: string; age: number }; ordered_at: string; reviewed: boolean; confirmed_at: string | null;
};
export type Protocol = { module: string; code: string; title: Text; form: FormDesc; answers: Record<string, string | number>; run: Run; conclusion?: string | null; rec?: string | null; urgent: boolean; doctor?: string | null; document_id?: string | null; next?: string | null; tool?: ProtocolTool | null };
/* Tuzilmali bayonnoma vositasi (web/fd-tool): qaysi modul va bayonnoma; saqlangan holat — vositaning oʻzi talqin qiladi. */
export type ProtocolTool = { mod: string; proto: string; def?: Record<string, unknown> | null; state: Record<string, unknown> | null; text?: string | null; signed_at?: string | null; patient: { name: string; dob: string; sex: string; org: string } };
export type TraceStep = { step: string; at: string; by: string | null; node_id: string | null; data: Record<string, unknown> | null };
export type Criterion = { code: string; title: Text };
export type LabProcess = { centrifuge_after_minutes: number; reject_after_hours: number; temp_range: { min: number; max: number }; rejection: Criterion[] };
export type TransferOrder = { id: string; barcode: string | null; state: string; code: string; age_hours: number; too_old: boolean; titles: Text[] };
export type TransferSheet = { id: string; urgent: boolean; temp_sent: number; temp_sent_ok: boolean; created_at: string; received_at: string | null; temp_received: number | null; temp_received_ok: boolean | null; orders: TransferOrder[] };
export type PendingSample = OrderBrief & { barcode: string | null; needs_centrifuge: boolean; age_minutes: number };
export type QcRecord = { id: string; day: string; kind: string; ok: boolean; note: string; at: string };
export type OrderDetail = OrderBrief & { barcode?: string | null; trace?: TraceStep[]; rejection?: { criterion: string; title: Text; note: string } | null; needs_centrifuge?: boolean; age_hours?: number | null; protocol?: Protocol; prior?: { id: string; date: string; conclusion: string }[]; tests: LabTest[]; elsewhere: boolean; levels: { code: string; title: Text }[]; valid_until: string | null; confirmed: boolean; collected_at: string | null; resulted_at: string | null; reviewed_at: string | null };
export type LabValues = Record<string, Record<string, string | number>>;
