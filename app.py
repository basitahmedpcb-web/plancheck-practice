import io
import os
from datetime import date
from flask import Flask, jsonify, render_template, request
from agent import build_verified_schedule, extract_tasks
from calendar_io import export_schedule_to_ics, extract_pdf_text, parse_busy_events

app = Flask(__name__)


@app.route("/")
def index():
    return render_template("index.html", today=date.today().strftime("%Y-%m-%d"))


@app.route("/generate", methods=["POST"])
def generate():
    try:
        goal_text = (request.form.get("goal_text") or "").strip()
        start_date = (request.form.get("start_date") or date.today().strftime("%Y-%m-%d")).strip()
        deadline = (request.form.get("deadline") or "").strip()
        max_hours = float(request.form.get("max_hours") or 3.0)

        # Optional PDF syllabus upload
        pdf_file = request.files.get("syllabus_pdf")
        if pdf_file and pdf_file.filename:
            pdf_text = extract_pdf_text(io.BytesIO(pdf_file.read()))
            if pdf_text:
                goal_text = f"{goal_text}\n\nUploaded Document Content:\n{pdf_text[:6000]}".strip()

        if not goal_text or not deadline:
            return jsonify({"error": "Please provide both a goal/syllabus and a target deadline."}), 400

        # Stage 01: Reason (Break goal into ordered tasks)
        plan = extract_tasks(
            goal_text=goal_text,
            start_date=start_date,
            deadline=deadline,
            max_hours_per_day=max_hours,
        )
        tasks = plan.get("tasks", [])

        # Stage 02: Connect (Read existing busy events from optional .ics file)
        busy_slots = []
        ics_file = request.files.get("busy_ics")
        if ics_file and ics_file.filename:
            busy_slots = parse_busy_events(ics_file.read())

        # Stage 03 & 04: Act & Prove (Schedule + Deterministic Verification Loop)
        result = build_verified_schedule(
            tasks=tasks,
            busy_slots=busy_slots,
            start_date=start_date,
            deadline=deadline,
            max_hours_per_day=max_hours,
        )

        ics_content = ""
        if result["verification"].get("passed"):
            ics_path = export_schedule_to_ics(result["sessions"], "plancheck_schedule.ics")
            with open(ics_path, "r", encoding="utf-8") as f:
                ics_content = f.read()

        return jsonify({
            "reason": plan,
            "connect": {"busy_slots": busy_slots},
            "act": {"sessions": result["sessions"]},
            "prove": {
                "verification": result["verification"],
                "attempt_logs": result["attempt_logs"],
            },
            "ics_content": ics_content,
        })

    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)