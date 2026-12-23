"""Clinical reference data and safety checks.

ILLUSTRATIVE ONLY. These thresholds and drug rules demonstrate how an application encodes clinical logic.
Real deployments take them from governed sources (laboratory reference ranges, a drug knowledge base) and
are reviewed by clinical safety staff."""
from __future__ import annotations

from dataclasses import dataclass

# LOINC code -> display, unit, plausible range (reject typos), normal range, critical thresholds
OBSERVATIONS: dict[str, dict] = {
    "8867-4": {"display": "Heart rate", "unit": "bpm", "plausible": (0, 300), "normal": (60, 100), "critical": (40, 130)},
    "8480-6": {"display": "Systolic blood pressure", "unit": "mmHg", "plausible": (30, 300), "normal": (90, 139), "critical": (70, 180)},
    "8462-4": {"display": "Diastolic blood pressure", "unit": "mmHg", "plausible": (10, 200), "normal": (60, 89), "critical": (40, 120)},
    "59408-5": {"display": "Oxygen saturation", "unit": "%", "plausible": (30, 100), "normal": (95, 100), "critical": (90, None)},
    "8310-5": {"display": "Body temperature", "unit": "Cel", "plausible": (25, 45), "normal": (36.1, 37.8), "critical": (35, 39.5)},
    "2339-0": {"display": "Glucose", "unit": "mg/dL", "plausible": (10, 1000), "normal": (70, 140), "critical": (54, 400)},
}


class ObservationError(ValueError):
    pass


def validate_observation(code: str, value: float, unit: str) -> dict:
    ref = OBSERVATIONS.get(code)
    if not ref:
        raise ObservationError(f"Unsupported observation code {code}.")
    if unit != ref["unit"]:
        raise ObservationError(f"{ref['display']} must be recorded in {ref['unit']}.")
    lo, hi = ref["plausible"]
    if not lo <= value <= hi:
        raise ObservationError(f"{value} {unit} is not a plausible {ref['display'].lower()}; check for a typing error.")
    return ref


def flag_observation(code: str, value: float) -> str:
    ref = OBSERVATIONS[code]
    low, high = ref["normal"]
    crit_low, crit_high = ref["critical"]
    if crit_low is not None and value < crit_low:
        return "critical-low"
    if crit_high is not None and value > crit_high:
        return "critical-high"
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "normal"


DRUG_CLASS = {
    "amoxicillin": "penicillin", "ampicillin": "penicillin", "penicillin v": "penicillin",
    "ibuprofen": "nsaid", "naproxen": "nsaid", "aspirin": "nsaid",
    "lisinopril": "ace inhibitor", "enalapril": "ace inhibitor",
    "metformin": "biguanide", "atorvastatin": "statin", "simvastatin": "statin",
    "warfarin": "anticoagulant", "paracetamol": "analgesic", "cetirizine": "antihistamine",
}
INTERACTIONS = {frozenset({"anticoagulant", "nsaid"}): "Increased bleeding risk when an anticoagulant is combined with an NSAID."}


@dataclass
class Warning:
    type: str  # allergy | duplicate | interaction | unknown-drug
    severity: str  # contraindicated | caution | info
    message: str

    def as_dict(self) -> dict:
        return {"type": self.type, "severity": self.severity, "message": self.message}


def _norm(s: str) -> str:
    s = s.strip().lower()
    return s[:-1] if s.endswith("s") and len(s) > 3 else s  # "NSAIDs" -> "nsaid"


def drug_class(name: str) -> str:
    return DRUG_CLASS.get(name.strip().lower(), "unknown")


def check_prescription(name: str, allergies: list[dict], active: list[tuple[str, str]]) -> list[Warning]:
    """`active` is [(drug name, drug class)] for the patient's current medications."""
    n, klass = name.strip().lower(), drug_class(name)
    out: list[Warning] = []
    if klass == "unknown":
        out.append(Warning("unknown-drug", "info", f"{name} is not in the interaction knowledge base; verify manually."))
    for a in allergies:
        sub = _norm(a.get("substance", ""))
        if sub and sub in {_norm(n), _norm(klass)}:
            reaction = a.get("reaction", "reaction not recorded")
            out.append(Warning("allergy", "contraindicated",
                               f"Documented allergy to {a['substance']} ({reaction}); {name} is contraindicated."))
    for other, other_class in active:
        if other.strip().lower() == n:
            out.append(Warning("duplicate", "caution", f"{name} is already an active medication."))
        elif klass != "unknown" and other_class == klass:
            out.append(Warning("duplicate", "caution", f"Duplicate therapy: {other} and {name} are both {klass}."))
        msg = INTERACTIONS.get(frozenset({klass, other_class}))
        if msg and klass != other_class:
            out.append(Warning("interaction", "caution", f"{msg} ({name} with {other})."))
    return out
