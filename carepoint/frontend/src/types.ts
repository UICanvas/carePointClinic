export type Role = "patient" | "clinician" | "admin";
export type Flag = "normal" | "low" | "high" | "critical-low" | "critical-high";

export interface User { id: number; email: string; role: Role; full_name: string; active: boolean }
export interface Allergy { substance: string; reaction?: string }
export interface Patient {
  id: number; mrn: string; full_name: string; date_of_birth: string; sex: string;
  allergies: Allergy[]; conditions: string[]; primary_clinician_id: number; primary_clinician_name: string;
}
export interface Observation {
  id: number; code: string; display: string; value: number; unit: string; flag: Flag; critical: boolean; effective_at: string;
}
export interface DrugWarning { type: string; severity: "contraindicated" | "caution" | "info"; message: string }
export interface Medication {
  id: number; name: string; drug_class: string; dose: string; frequency: string; status: string;
  started_at: string; warnings: DrugWarning[]; override_reason: string | null;
}
export interface Note {
  id: number; author_name: string; created_at: string; text: string;
  draft_summary: string | null; summary_status: "none" | "draft" | "approved"; ai_generated: boolean;
}
export interface Appointment {
  id: number; patient_id: number; patient_name: string; clinician_id: number; clinician_name: string;
  start: string; end: string; reason: string; status: string;
}
export interface Clinician { id: number; full_name: string }
export interface AuditEvent {
  id: number; ts: string; actor_name: string | null; actor_role: string; action: string;
  patient_id: number | null; outcome: string; detail: string;
}
export interface Alert { patient_id: number; patient_name: string; observation: Observation }
export interface Slots { date: string; slots: string[] }
export interface IntegrityReport { ok: boolean; checked: number; broken_at: number | null }

/** Observation types the clinician can record (mirrors the server's reference table). */
export const OBSERVATION_TYPES = [
  { code: "8867-4", label: "Heart rate", unit: "bpm" },
  { code: "8480-6", label: "Systolic blood pressure", unit: "mmHg" },
  { code: "8462-4", label: "Diastolic blood pressure", unit: "mmHg" },
  { code: "59408-5", label: "Oxygen saturation", unit: "%" },
  { code: "8310-5", label: "Body temperature", unit: "Cel" },
  { code: "2339-0", label: "Glucose", unit: "mg/dL" },
] as const;
