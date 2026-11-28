import json
import os
from datetime import datetime
from dotenv import load_dotenv
from groq import Groq
from verifier import verify_schedule

load_dotenv()

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))
MODEL_ID = "openai/gpt-oss-120b"


def _call_llm_json(prompt: str, temperature: float = 0.2) -> dict:
    response = client.chat.completions.create(
        model=MODEL_ID,
        messages=[
            {
                "role": "system",
                "content": "You output ONLY raw, valid JSON with no markdown fences or commentary.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=temperature,
        max_completion_tokens=4096,
        reasoning_effort="low",
    )
    raw = (response.choices[0].message.content or "").strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1:
        raw = raw[start : end + 1]
    return json.loads(raw)


def extract_tasks(
    goal_text: str, start_date: str, deadline: str, max_hours_per_day: float
) -> dict:
    d1 = datetime.strptime(start_date, "%Y-%m-%d")
    d2 = datetime.strptime(deadline, "%Y-%m-%d")
    total_days = max(1, (d2 - d1).days + 1)
    safe_budget = round(total_days * max_hours_per_day * 0.85, 1)

    prompt = f"""You are PlanCheck's planning engine. Break the user's goal into 4 to 6 concrete, ordered tasks.
Return ONLY valid JSON matching this exact schema:
{{
  "goal_summary": "short one-line summary",
  "tasks": [
    {{
      "id": 1,
      "title": "Task name",
      "estimated_hours": 2.0,
      "depends_on": []
    }}
  ]
}}

Rules:
- Create 4 to 6 high-impact tasks.
- The SUM of estimated_hours across ALL tasks MUST NOT exceed {safe_budget} hours total (since there are {total_days} days at max {max_hours_per_day}h/day).
- Each individual task must be between 1.0 and {max_hours_per_day} hours.
- Order tasks logically so prerequisites come first, referencing earlier task IDs in "depends_on".

Goal / Syllabus: {goal_text}
Start Date: {start_date}
Target Deadline: {deadline}
Max Hours Per Day: {max_hours_per_day}
"""
    return _call_llm_json(prompt, temperature=0.3)


def build_verified_schedule(
    tasks: list[dict],
    busy_slots: list[dict],
    start_date: str,
    deadline: str,
    max_hours_per_day: float,
    max_retries: int = 3,
) -> dict:
    attempt_logs = []
    previous_errors = []
    latest_sessions = []
    latest_verification = {}

    for attempt in range(1, max_retries + 1):
        feedback_block = ""
        if previous_errors:
            formatted_errors = "\n".join(f"- {err}" for err in previous_errors)
            feedback_block = f"""
CRITICAL — Your previous schedule failed deterministic verification with these exact errors:
{formatted_errors}
Fix EVERY error above in this new schedule.
"""

        prompt = f"""You are PlanCheck's scheduling engine. Schedule ALL {len(tasks)} tasks below into conflict-free sessions.
Return ONLY valid JSON matching this exact schema:
{{
  "sessions": [
    {{
      "task_id": 1,
      "title": "Task name",
      "start": "YYYY-MM-DD HH:MM",
      "end": "YYYY-MM-DD HH:MM"
    }}
  ]
}}

Hard Constraints:
1. You MUST include every single task (task_id 1 through {len(tasks)}) in the "sessions" list.
2. Schedule only between {start_date} and {deadline} (inclusive), using hours between 09:00 and 22:00.
3. NEVER overlap with any busy calendar slot below.
4. NEVER overlap two scheduled sessions with each other.
5. Total scheduled hours on any single date MUST NOT exceed {max_hours_per_day} hours.
6. Finish all prerequisite tasks ("depends_on") BEFORE starting dependent tasks.
{feedback_block}
Tasks to Schedule:
{json.dumps(tasks, indent=2)}

Existing Busy Calendar Slots (DO NOT OVERLAP):
{json.dumps(busy_slots, indent=2)}
"""

        data = _call_llm_json(prompt, temperature=0.2)
        latest_sessions = data.get("sessions", [])
        latest_verification = verify_schedule(
            sessions=latest_sessions,
            busy_slots=busy_slots,
            tasks=tasks,
            deadline=deadline,
            max_hours_per_day=max_hours_per_day,
        )

        attempt_logs.append({
            "attempt": attempt,
            "passed": latest_verification["passed"],
            "errors": latest_verification["errors"],
        })

        if latest_verification["passed"]:
            break

        previous_errors = latest_verification["errors"]

    return {
        "sessions": latest_sessions,
        "verification": latest_verification,
        "attempt_logs": attempt_logs,
    }


if __name__ == "__main__":
    from calendar_io import export_schedule_to_ics, parse_busy_events

    sample_ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
SUMMARY:University Electronics Lab
DTSTART:20261214T100000
DTEND:20261214T130000
END:VEVENT
END:VCALENDAR"""

    busy = parse_busy_events(sample_ics)
    plan = extract_tasks(
        goal_text="Review arrays and linked lists, practice stacks and queues, and solve 1 past paper.",
        start_date="2026-12-14",
        deadline="2026-12-17",
        max_hours_per_day=3.0,
    )
    print("Planned Tasks:", json.dumps(plan, indent=2))

    result = build_verified_schedule(
        tasks=plan["tasks"],
        busy_slots=busy,
        start_date="2026-12-14",
        deadline="2026-12-17",
        max_hours_per_day=3.0,
    )
    print("Verification:", json.dumps(result["verification"], indent=2))
    print("Attempts:", json.dumps(result["attempt_logs"], indent=2))
    if result["verification"]["passed"]:
        export_schedule_to_ics(result["sessions"])
        print("Saved conflict-free schedule to plancheck_schedule.ics")