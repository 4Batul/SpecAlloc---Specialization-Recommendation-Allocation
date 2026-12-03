"""Merit and preference based allocation. Pure functions, no database access.

This module is deliberately separate from the AI model: the model only
recommends; allocation uses eligibility, merit, ranked preferences and seats.

Algorithm (serial allocation in merit order)
1. A student is eligible for a specialization if CGPA >= min_cgpa and the mark
   in the specialization's key subject >= min_key_marks.
2. Students are ordered by CGPA (highest first). Ties are broken by the mark in
   the key subject of the student's first preference, then by the time the
   preferences were submitted (earlier first), then by student id.
3. Going through students in that order, each student gets the highest-ranked
   preference that they are eligible for and that still has a free seat.
4. Students with no preference, or with no eligible preference that has a free
   seat, are marked Unallocated (the administrator can handle them manually).
"""
from typing import Dict, List


def is_eligible(student: dict, spec: dict) -> (bool, str):
    if student["cgpa"] < spec["min_cgpa"]:
        return False, f"CGPA below {spec['min_cgpa']:.2f}"
    key = spec["key_subject"]
    if spec["min_key_marks"] > 0 and student["marks"][key] < spec["min_key_marks"]:
        return False, f"{key.capitalize()} marks below {spec['min_key_marks']:g}"
    return True, ""


def allocate(students: List[dict], specs: Dict[int, dict],
             prefs: Dict[str, List[int]]) -> List[dict]:
    """students: [{student_id, cgpa, marks{}, submitted_at}]
    specs: {spec_id: {name, seats, min_cgpa, key_subject, min_key_marks}}
    prefs: {student_id: [spec_id rank1, rank2, rank3]}
    Returns one result dict per student."""
    seats_left = {sid: int(s["seats"]) for sid, s in specs.items()}

    def sort_key(st):
        p = prefs.get(st["student_id"], [])
        first = specs.get(p[0]) if p else None
        tie = st["marks"][first["key_subject"]] if first else 0
        return (-st["cgpa"], -tie, st.get("submitted_at") or "9999", st["student_id"])

    results = []
    for st in sorted(students, key=sort_key):
        plist = [p for p in prefs.get(st["student_id"], []) if p in specs]
        res = {"student_id": st["student_id"], "merit": float(st["cgpa"]),
               "spec_id": None, "status": "Unallocated", "pref_rank": None, "remarks": ""}
        if not plist:
            res["remarks"] = "No preferences submitted."
            results.append(res)
            continue
        notes = []
        for rank, spec_id in enumerate(plist, start=1):
            spec = specs[spec_id]
            ok, why = is_eligible(st, spec)
            if not ok:
                notes.append(f"Pref {rank} ({spec['name']}): not eligible ({why}).")
                continue
            if seats_left[spec_id] <= 0:
                notes.append(f"Pref {rank} ({spec['name']}): no seats left.")
                continue
            seats_left[spec_id] -= 1
            res.update(spec_id=spec_id, status="Allocated", pref_rank=rank)
            notes.append(f"Allocated to preference {rank} ({spec['name']}).")
            break
        else:
            notes.append("No eligible preference with a free seat.")
        res["remarks"] = " ".join(notes)
        results.append(res)
    return results
