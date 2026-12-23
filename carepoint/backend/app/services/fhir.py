"""Read-only mapping to HL7 FHIR R4 resources (Patient, Observation) for interoperability."""
from __future__ import annotations

from datetime import datetime, timezone

from ..models import Observation, Patient

INTERPRETATION = {
    "normal": ("N", "Normal"), "low": ("L", "Low"), "high": ("H", "High"),
    "critical-low": ("LL", "Critical low"), "critical-high": ("HH", "Critical high"),
}


def _iso(d: datetime) -> str:
    return d.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def patient_to_fhir(p: Patient) -> dict:
    parts = p.user.full_name.split()
    return {
        "resourceType": "Patient", "id": str(p.id),
        "identifier": [{"system": "urn:carepoint:mrn", "value": p.mrn}],
        "name": [{"use": "official", "family": parts[-1], "given": parts[:-1], "text": p.user.full_name}],
        "gender": {"female": "female", "male": "male"}.get(p.sex.lower(), "other"),
        "birthDate": p.date_of_birth.isoformat(),
    }


def observation_to_fhir(o: Observation) -> dict:
    code, text = INTERPRETATION[o.flag]
    return {
        "resourceType": "Observation", "id": str(o.id), "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": o.code, "display": o.display}], "text": o.display},
        "subject": {"reference": f"Patient/{o.patient_id}"},
        "effectiveDateTime": _iso(o.effective_at),
        "valueQuantity": {"value": o.value, "unit": o.unit, "system": "http://unitsofmeasure.org", "code": o.unit},
        "interpretation": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                        "code": code, "display": text}]}],
    }
