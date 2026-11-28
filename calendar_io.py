import os
import tempfile
from datetime import date, datetime
from icalendar import Calendar, Event
from pypdf import PdfReader


def extract_pdf_text(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def _to_naive_datetime(value) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    return datetime.fromisoformat(str(value)).replace(tzinfo=None)


def parse_busy_events(ics_content: bytes | str) -> list[dict]:
    if isinstance(ics_content, str):
        ics_content = ics_content.encode("utf-8")

    cal = Calendar.from_ical(ics_content)
    busy_slots = []

    for component in cal.walk():
        if component.name == "VEVENT":
            summary = str(component.get("summary", "Busy Event"))
            dtstart = _to_naive_datetime(component.get("dtstart").dt)
            raw_end = component.get("dtend")
            dtend = _to_naive_datetime(raw_end.dt) if raw_end else dtstart

            busy_slots.append({
                "summary": summary,
                "start": dtstart.strftime("%Y-%m-%d %H:%M"),
                "end": dtend.strftime("%Y-%m-%d %H:%M"),
            })

    return sorted(busy_slots, key=lambda x: x["start"])


def generate_schedule_ics(sessions: list[dict]) -> str:
    """Build an iCalendar (.ics) string completely in memory with no disk writes."""
    cal = Calendar()
    cal.add("prodid", "-//PlanCheck Study & Project Scheduler//EN")
    cal.add("version", "2.0")

    for session in sessions:
        event = Event()
        event.add("summary", f"[PlanCheck] {session['title']}")
        event.add("dtstart", datetime.strptime(session["start"], "%Y-%m-%d %H:%M"))
        event.add("dtend", datetime.strptime(session["end"], "%Y-%m-%d %H:%M"))
        event.add("description", f"Task ID: {session.get('task_id', '')}")
        cal.add_component(event)

    return cal.to_ical().decode("utf-8")


def export_schedule_to_ics(
    sessions: list[dict], output_path: str | None = None
) -> str:
    if output_path is None:
        output_path = os.path.join(tempfile.gettempdir(), "plancheck_schedule.ics")

    ics_text = generate_schedule_ics(sessions)
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        f.write(ics_text)

    return output_path


if __name__ == "__main__":
    sample_ics = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
SUMMARY:University Electronics Lab
DTSTART:20261214T100000
DTEND:20261214T130000
END:VEVENT
END:VCALENDAR"""

    busy = parse_busy_events(sample_ics)
    print("Parsed busy slots:", busy)

    sample_plan = [
        {
            "task_id": 1,
            "title": "Review Arrays and Linked Lists",
            "start": "2026-12-14 15:00",
            "end": "2026-12-14 17:00",
        }
    ]
    saved_file = export_schedule_to_ics(sample_plan)
    print(f"Exported sample calendar to: {saved_file}")