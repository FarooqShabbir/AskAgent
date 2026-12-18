"""GPA / CGPA calculator using the FAST-NUCES grade-point scale.

Grade points come from the FAST-NUCES Grading Policy (BS/BBA scale; MS/PhD use the
same points with different labels). W, I, CR, S and U do not count towards GPA.
"""

from __future__ import annotations

from typing import Any

GRADE_POINTS: dict[str, float] = {
    "A+": 4.00, "A": 4.00, "A-": 3.67,
    "B+": 3.33, "B": 3.00, "B-": 2.67,
    "C+": 2.33, "C": 2.00, "C-": 1.67,
    "D+": 1.33, "D": 1.00,
    "F": 0.00, "FA": 0.00,
}
NON_GPA_GRADES = {"W", "I", "CR", "S", "U"}


def _norm_grade(g: str) -> str:
    return g.strip().upper().replace(" ", "")


def _semester(courses: list[dict[str, Any]]) -> tuple[float, float, list[dict[str, Any]], list[str]]:
    quality_points = 0.0
    credits = 0.0
    lines, skipped = [], []
    for c in courses:
        grade = _norm_grade(str(c.get("grade", "")))
        cr = float(c.get("credits", 0))
        name = c.get("course") or "course"
        if grade in NON_GPA_GRADES:
            skipped.append(f"{name} ({grade}) is not counted in GPA")
            continue
        if grade not in GRADE_POINTS:
            raise ValueError(f"Unknown grade '{c.get('grade')}'. Valid grades: {', '.join(GRADE_POINTS)}")
        if cr <= 0:
            raise ValueError(f"Credit hours for {name} must be positive")
        qp = GRADE_POINTS[grade] * cr
        quality_points += qp
        credits += cr
        lines.append({"course": name, "grade": grade, "credits": cr, "points": GRADE_POINTS[grade], "quality_points": round(qp, 2)})
    return quality_points, credits, lines, skipped


def gpa_calculator(
    operation: str,
    courses: list[dict[str, Any]] | None = None,
    previous_cgpa: float | None = None,
    previous_credits: float | None = None,
    target_cgpa: float | None = None,
    next_credits: float | None = None,
) -> dict[str, Any]:
    """Operations:
    - "sgpa": semester GPA from `courses` [{course, grade, credits}].
    - "cgpa": new CGPA after this semester's `courses`, given `previous_cgpa` and `previous_credits`.
    - "required_sgpa": SGPA needed over `next_credits` to reach `target_cgpa`, from `previous_cgpa`/`previous_credits`.
    """
    op = operation.lower().strip()
    if op == "sgpa":
        if not courses:
            raise ValueError("sgpa needs a list of courses with grade and credits")
        qp, cr, lines, skipped = _semester(courses)
        if cr == 0:
            raise ValueError("No GPA-bearing courses were given")
        return {"operation": "sgpa", "sgpa": round(qp / cr, 2), "credits": cr, "quality_points": round(qp, 2), "courses": lines, "notes": skipped}

    if op == "cgpa":
        if not courses or previous_cgpa is None or previous_credits is None:
            raise ValueError("cgpa needs courses, previous_cgpa and previous_credits")
        qp, cr, lines, skipped = _semester(courses)
        total_qp = previous_cgpa * previous_credits + qp
        total_cr = previous_credits + cr
        return {
            "operation": "cgpa",
            "sgpa": round(qp / cr, 2) if cr else None,
            "new_cgpa": round(total_qp / total_cr, 2),
            "total_credits": total_cr,
            "courses": lines,
            "notes": skipped,
        }

    if op == "required_sgpa":
        if None in (previous_cgpa, previous_credits, target_cgpa, next_credits):
            raise ValueError("required_sgpa needs previous_cgpa, previous_credits, target_cgpa and next_credits")
        needed = (target_cgpa * (previous_credits + next_credits) - previous_cgpa * previous_credits) / next_credits
        return {
            "operation": "required_sgpa",
            "required_sgpa": round(needed, 2),
            "achievable": needed <= 4.0,
            "note": "Maximum possible SGPA is 4.00" if needed > 4.0 else ("Target already secured" if needed <= 0 else ""),
        }

    raise ValueError(f"Unknown operation '{operation}'. Use sgpa, cgpa or required_sgpa.")


SCHEMA = {
    "name": "gpa_calculator",
    "description": (
        "Compute FAST-NUCES grade point averages. operation='sgpa' for a semester GPA from courses; "
        "'cgpa' for the updated cumulative GPA after a semester (needs previous_cgpa and previous_credits); "
        "'required_sgpa' for the semester GPA needed to reach a target CGPA. Grades use the FAST scale "
        "(A+/A=4.0, A-=3.67, B+=3.33, B=3.0, B-=2.67, C+=2.33, C=2.0, C-=1.67, D+=1.33, D=1.0, F=0). "
        "Pass null for parameters the operation does not need."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["sgpa", "cgpa", "required_sgpa"]},
            "courses": {
                "type": ["array", "null"],
                "items": {
                    "type": "object",
                    "properties": {
                        "course": {"type": "string"},
                        "grade": {"type": "string"},
                        "credits": {"type": "number"},
                    },
                    "required": ["course", "grade", "credits"],
                    "additionalProperties": False,
                },
            },
            "previous_cgpa": {"type": ["number", "null"]},
            "previous_credits": {"type": ["number", "null"]},
            "target_cgpa": {"type": ["number", "null"]},
            "next_credits": {"type": ["number", "null"]},
        },
        "required": ["operation", "courses", "previous_cgpa", "previous_credits", "target_cgpa", "next_credits"],
        "additionalProperties": False,
    },
}
