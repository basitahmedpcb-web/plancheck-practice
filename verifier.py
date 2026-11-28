import json
from datetime import datetime


def _parse_dt(dt_str: str) -> datetime:
    return datetime.strptime(dt_str, "%Y-%m-%d %H:%M")


def verify_schedule(
    sessions: list[dict],
    busy_slots: list[dict],
    tasks: list[dict],
    deadline: str,
    max_hours_per_day: float,
) -> dict:
    errors = []
    calendar_conflict = False
    session_overlap = False
    hour_cap_exceeded = False
    deadline_missed = False
    dependency_broken = False

    deadline_dt = datetime.strptime(deadline, "%Y-%m-%d").replace(hour=23, minute=59)

    parsed_sessions = []
    for s in sessions:
        start_dt = _parse_dt(s["start"])
        end_dt = _parse_dt(s["end"])
        if end_dt <= start_dt:
            errors.append(f"Invalid time range for '{s['title']}': {s['start']} to {s['end']}")
        parsed_sessions.append({**s, "start_dt": start_dt, "end_dt": end_dt})

    # 1. Check overlaps against existing busy calendar events
    for s in parsed_sessions:
        for b in busy_slots:
            b_start = _parse_dt(b["start"])
            b_end = _parse_dt(b["end"])
            if s["start_dt"] < b_end and s["end_dt"] > b_start:
                calendar_conflict = True
                errors.append(
                    f"Calendar conflict: '{s['title']}' ({s['start']}–{s['end']}) "
                    f"overlaps with busy event '{b['summary']}' ({b['start']}–{b['end']})."
                )

    # 2. Check overlaps between study sessions themselves
    for i in range(len(parsed_sessions)):
        for j in range(i + 1, len(parsed_sessions)):
            s1, s2 = parsed_sessions[i], parsed_sessions[j]
            if s1["start_dt"] < s2["end_dt"] and s1["end_dt"] > s2["start_dt"]:
                session_overlap = True
                errors.append(
                    f"Double-booked session: '{s1['title']}' and '{s2['title']}' overlap."
                )

    # 3. Check daily hour cap and deadline
    hours_by_day: dict[str, float] = {}
    for s in parsed_sessions:
        if s["end_dt"] > deadline_dt:
            deadline_missed = True
            errors.append(
                f"Deadline missed: '{s['title']}' ends at {s['end']}, after {deadline}."
            )
        day_key = s["start_dt"].strftime("%Y-%m-%d")
        duration_hrs = (s["end_dt"] - s["start_dt"]).total_seconds() / 3600.0
        hours_by_day[day_key] = round(hours_by_day.get(day_key, 0.0) + duration_hrs, 2)

    for day, total_hrs in hours_by_day.items():
        if total_hrs > max_hours_per_day + 0.01:
            hour_cap_exceeded = True
            errors.append(
                f"Daily cap exceeded on {day}: {total_hrs}h scheduled (max allowed: {max_hours_per_day}h)."
            )

    # 4. Check task completion & prerequisite order
    task_windows: dict[int, dict] = {}
    for s in parsed_sessions:
        tid = s["task_id"]
        if tid not in task_windows:
            task_windows[tid] = {"start": s["start_dt"], "end": s["end_dt"]}
        else:
            task_windows[tid]["start"] = min(task_windows[tid]["start"], s["start_dt"])
            task_windows[tid]["end"] = max(task_windows[tid]["end"], s["end_dt"])

    for task in tasks:
        tid = task["id"]
        if tid not in task_windows:
            dependency_broken = True
            errors.append(f"Missing task: Task #{tid} ('{task['title']}') was not scheduled.")
            continue
        for prereq_id in task.get("depends_on", []):
            if prereq_id in task_windows:
                if task_windows[tid]["start"] < task_windows[prereq_id]["end"]:
                    dependency_broken = True
                    errors.append(
                        f"Order violation: Task #{tid} ('{task['title']}') starts before "
                        f"prerequisite Task #{prereq_id} finishes."
                    )

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "checks": {
            "no_calendar_conflicts": not calendar_conflict,
            "no_session_overlaps": not session_overlap,
            "daily_hour_cap_ok": not hour_cap_exceeded,
            "before_deadline": not deadline_missed,
            "dependencies_ok": not dependency_broken,
        },
    }


if __name__ == "__main__":
    busy = [{"summary": "Electronics Lab", "start": "2026-12-14 10:00", "end": "2026-12-14 13:00"}]
    tasks = [
        {"id": 1, "title": "Arrays & Linked Lists", "estimated_hours": 2.0, "depends_on": []},
        {"id": 2, "title": "Stacks & Queues", "estimated_hours": 2.0, "depends_on": [1]},
    ]

    bad_schedule = [
        {"task_id": 1, "title": "Arrays & Linked Lists", "start": "2026-12-14 11:00", "end": "2026-12-14 13:00"},
        {"task_id": 2, "title": "Stacks & Queues", "start": "2026-12-14 14:00", "end": "2026-12-14 16:00"},
    ]
    print("--- TEST 1 (Bad Schedule) ---")
    print(json.dumps(verify_schedule(bad_schedule, busy, tasks, "2026-12-18", 3.0), indent=2))

    good_schedule = [
        {"task_id": 1, "title": "Arrays & Linked Lists", "start": "2026-12-14 15:00", "end": "2026-12-14 17:00"},
        {"task_id": 2, "title": "Stacks & Queues", "start": "2026-12-15 15:00", "end": "2026-12-15 17:00"},
    ]
    print("\n--- TEST 2 (Good Schedule) ---")
    print(json.dumps(verify_schedule(good_schedule, busy, tasks, "2026-12-18", 3.0), indent=2))