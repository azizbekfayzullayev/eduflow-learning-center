from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Attendance, Debt, Student, TestResult
from app.services import get_latest_rating


def money(amount) -> str:
    settings = get_settings()
    value = Decimal(str(amount or 0))
    formatted = f"{value:,.2f}"
    return f"{settings.currency_symbol}{formatted}"


def attendance_label(status: str) -> str:
    return {
        "present": "Present",
        "absent": "Absent",
        "late": "Late",
        "excused": "Excused",
    }.get(status, status)


def homework_label(status: str) -> str:
    return {
        "done": "Completed",
        "partial": "Partial",
        "not_done": "Missing",
    }.get(status, status)


def status_tone(label: str) -> str:
    return {
        "Excellent": "excellent",
        "Good": "good",
        "Satisfactory": "ok",
        "Needs attention": "warn",
        "paid": "good",
        "unpaid": "ok",
        "overdue": "warn",
        "active": "good",
    }.get(label, "ok")


def format_student_dashboard(db: Session, student: Student) -> str:
    settings = get_settings()
    rating = get_latest_rating(db, student.id)

    latest_tests = db.scalars(
        select(TestResult)
        .where(TestResult.student_id == student.id)
        .order_by(TestResult.test_date.desc(), TestResult.id.desc())
        .limit(3)
    ).all()
    latest_attendance = db.scalar(
        select(Attendance)
        .where(Attendance.student_id == student.id)
        .order_by(Attendance.lesson_date.desc(), Attendance.id.desc())
    )
    active_debts = db.scalars(
        select(Debt).where(Debt.student_id == student.id, Debt.status != "paid")
    ).all()

    test_lines = [
        f"• {test.subject.name}: {test.percentage}% ({test.score}/25)"
        for test in latest_tests
    ]
    if not test_lines:
        test_lines.append("• No test results yet")

    debt_total = sum((debt.amount for debt in active_debts), Decimal("0"))
    debt_line = "Tuition balance: clear"
    if debt_total:
        debt_line = f"Tuition balance: {money(debt_total)}"

    attendance_line = "Latest attendance: none recorded"
    if latest_attendance:
        attendance_line = f"Latest attendance: {attendance_label(latest_attendance.status)}"

    group_name = student.group.name if student.group else "Unassigned"
    return (
        f"{settings.app_name}\n\n"
        f"Student: {student.full_name}\n"
        f"Group: {group_name}\n\n"
        f"Recent tests:\n{chr(10).join(test_lines)}\n"
        f"{attendance_line}\n\n"
        f"Score breakdown:\n"
        f"Attendance: {rating.attendance_score}/30\n"
        f"Tests: {rating.test_score}/25\n"
        f"Activity: {rating.activity_score}/15\n"
        f"Conduct: {rating.discipline_score}/10\n"
        f"Homework: {rating.homework_score}/10\n"
        f"Progress: {rating.development_score}/10\n\n"
        f"Overall rating: {rating.total_score}/100\n"
        f"Status: {rating.status_label}\n"
        f"Group rank: {rating.rank or '-'}\n\n"
        f"{debt_line}"
    )
