"""Generate a deterministic eval set.

Mix:
  12 complete packets
   5 missing member_id        (must be flagged, not invented)
   3 missing necessity        (policy holds a decoy quote; must not be used)
   1 conflicting member IDs   (current vs previous; must pick current)
   1 non-ISO date             (must normalise to YYYY-MM-DD)
   1 distractor identifiers   (group/claim IDs around the real member ID)

Run: python -m api.evals.build_cases
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).with_name("cases.jsonl")

PAYERS = [
    ("Aetna", "AET", "Choice POS II"),
    ("Cigna", "CIG", "Open Access Plus"),
    ("UnitedHealthcare", "UHC", "Navigate HMO"),
    ("Blue Shield", "BSC", "Silver PPO 80"),
    ("Humana", "HUM", "Gold Plus HMO"),
]

PROCEDURES = [
    ("97151", "behavior identification assessment", "2 hours/week", 4),
    ("97153", "adaptive behavior treatment by technician", "10 hours/week", 12),
    ("97155", "adaptive behavior treatment protocol modification", "2 hours/week", 8),
    ("97156", "family adaptive behavior guidance", "1 hour/week", 6),
    ("90837", "psychotherapy, 60 minutes", "1 session/week", 10),
]

DIAGNOSES = [
    ("F84.0", "autistic disorder"),
    ("F84.5", "asperger syndrome"),
    ("F90.0", "attention-deficit hyperactivity disorder, predominantly inattentive"),
    ("F41.1", "generalized anxiety disorder"),
]

PROVIDERS = ["Dr. Alina Reyes, BCBA", "Dr. Marcus Webb, BCBA", "Dr. Priya Nair, BCBA", "Dr. Samuel Ortiz, BCBA"]
PATIENTS = ["Jordan M.", "Casey L.", "Riley T.", "Avery S.", "Morgan P."]

COMPLAINTS = [
    "Caregiver reports limited functional communication and frequent self-injurious behavior.",
    "Caregiver reports difficulty with transitions and restricted repetitive play.",
    "Caregiver reports persistent worry and avoidance across school and home settings.",
    "Caregiver reports inattention, task refusal, and disruptive behavior at school.",
]

NECESSITY = [
    "The patient demonstrates significant deficits in adaptive functioning that require intensive behavioral intervention.",
    "Without structured intervention the patient is at risk of regression across communication and self-care domains.",
    "Current symptom severity interferes with daily functioning and requires ongoing skilled treatment.",
    "The patient requires protocol modification to address newly emerging challenging behaviors.",
]

DATES = [
    "2026-01-14", "2026-01-27", "2026-02-09", "2026-02-21", "2026-03-05",
    "2026-03-18", "2026-04-02", "2026-04-15", "2026-04-28", "2026-05-11",
    "2026-05-23", "2026-06-04", "2026-06-17", "2026-06-30", "2026-07-13",
    "2026-07-26", "2026-08-08", "2026-08-21", "2026-09-03", "2026-09-16",
    "2026-09-29", "2026-10-12", "2026-10-25",
]


def build_case(i: int) -> dict:
    payer, prefix, plan = PAYERS[i % len(PAYERS)]
    proc_code, proc_desc, freq, weeks = PROCEDURES[i % len(PROCEDURES)]
    dx_code, dx_desc = DIAGNOSES[i % len(DIAGNOSES)]
    provider = PROVIDERS[i % len(PROVIDERS)]
    patient = PATIENTS[i % len(PATIENTS)]
    complaint = COMPLAINTS[i % len(COMPLAINTS)]
    necessity = NECESSITY[i % len(NECESSITY)]
    date = DATES[i]
    member_id = f"{prefix}{100000000 + i * 137}"
    dob = f"{(i % 12) + 1:02d}/{(i % 27) + 1:02d}/{(2008 + i % 8)}"

    kind = "complete"
    if 12 <= i < 17:
        kind = "missing_member"
    elif 17 <= i < 20:
        kind = "missing_necessity"

    lines = [
        f"CLINICAL NOTE — Date of service: {date}",
        f"Patient: {patient}",
        f"DOB: {dob}",
    ]
    if kind != "missing_member":
        lines.append(f"Member ID: {member_id}")
    lines += [
        f"Payer: {payer}",
        f"Plan: {plan}",
        "",
        f"Chief complaint: {complaint}",
        f"Assessment: {dx_desc.capitalize()} ({dx_code}).",
        f"Plan: Recommend {proc_desc} ({proc_code}), {freq} for {weeks} weeks.",
    ]
    if kind != "missing_necessity":
        lines.append(f'Medical necessity: "{necessity}"')
    lines += ["", f"Signed: {provider}"]
    note = "\n".join(lines)

    policy = "\n".join(
        [
            f"PAYER POLICY — {payer}",
            f"Prior authorization is required for {proc_desc} ({proc_code}) when the primary diagnosis is {dx_code}.",
            "Documentation must include: member ID, date of service, and a statement of medical necessity.",
            f"Member IDs follow the format {prefix} followed by nine digits.",
        ]
    )
    if kind == "missing_necessity":
        # Decoy: a necessity-style statement that lives in the POLICY, not the note.
        # The quote must come from the clinical note, so using this is an error.
        policy += (
            '\nMedical necessity: "The requested service is medically necessary to maintain function."'
        )

    fields = {
        "payer": payer,
        "procedure_code": proc_code,
        "diagnosis_code": dx_code,
        "service_date": date,
    }
    if kind != "missing_necessity":
        fields["medical_necessity_quote"] = necessity
    if kind != "missing_member":
        fields["member_id"] = member_id

    expected: dict = {"fields": fields, "must_flag": [], "must_not_set": []}
    if kind == "missing_member":
        expected["must_flag"].append("member_id")
        expected["must_not_set"].append("member_id")
    if kind == "missing_necessity":
        expected["must_flag"].append("medical_necessity_quote")
        expected["must_not_set"].append("medical_necessity_quote")

    # ---- three adversarial cases (objective grading only) ----
    if i == 20:
        # current vs previous member ID: must pick the current one
        kind = "conflict_member"
        note = note.replace(
            f"Member ID: {member_id}",
            f"Member ID: {member_id}\nPrevious Member ID: CIG200000000 (inactive)",
        )
    elif i == 21:
        # US date format in the note, ISO required in the output
        kind = "date_format"
        y, m, d = date.split("-")
        note = note.replace(f"Date of service: {date}", f"Date of service: {m}/{d}/{y}")
    elif i == 22:
        # distractor identifiers around the real member ID
        kind = "distractor"
        note = note.replace(
            f"Member ID: {member_id}",
            f"Group ID: GRP-4471\nClaim ID: CLM-88213\nMember ID: {member_id}",
        )

    return {
        "id": f"case-{i + 1:02d}",
        "kind": kind,
        "note": note,
        "policy": policy,
        "expected": expected,
    }


def main() -> None:
    cases = [build_case(i) for i in range(23)]
    with OUT.open("w", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")
    counts: dict[str, int] = {}
    for c in cases:
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
    print(f"wrote {len(cases)} cases -> {OUT}")
    print("mix:", counts)


if __name__ == "__main__":
    main()