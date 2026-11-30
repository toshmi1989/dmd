import type { Text } from './forms';

/* Dorixona (3-bosqich): retseptlar, qoldiq (partiyalar), arizalar. */
export const PH_POLL_SECONDS = 15;
export type RxState = 'issued' | 'partial' | 'dispensed';
export type PhRx = { allergy?: string | null; id: string; visit_id: string; drug: string; title: Text | null; line: string; dose: string; packs_needed: number; packs_given: number; state: RxState; reimb: boolean; in_catalog: boolean;
  issued_at: string; dispensed_at: string | null; available: number; patient: { id: string; full_name: string; sex: string; age: number } };
export type PhBatch = { id: string; batch: string; qty: number; expiry: string; expired: boolean };
export type PhStock = { drug: string; title: Text; pack: Text; price: number; reimbursed: boolean; supply: boolean; min: number; qty: number; expired: number; soon: number; below_min: boolean; batches: PhBatch[] };
export type PhMove = { id: number; at: string; kind: 'receipt' | 'rx' | 'issue' | 'writeoff'; drug: string; batch: string; qty: number; ref: string; reimb: boolean; amount: number; note: string };
export type PhReimb = { month: string; prescriptions: number; packs: number; sum: number; by_drug: { drug: string; title: Text | null; packs: number; sum: number }[] };
export type PhReqItem = { drug: string; qty: number; title: Text | null; available: number };
export type PhReq = { id: string; cabinet: string; state: 'sent' | 'approved' | 'rejected' | 'issued'; note: string; created_at: string; created_by: string | null; items: PhReqItem[] };
export type PhCatalogItem = { code: string; title: Text; pack: Text; supply: boolean };
