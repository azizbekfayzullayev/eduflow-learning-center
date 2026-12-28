from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Debt, RatingResult, Student, TestResult
from app.services import (
    add_attendance,
    add_homework,
    add_test_result,
    create_debt,
    get_dashboard_stats,
    get_latest_rating,
    mark_debt_paid,
    search_students,
)


def _first_student(db_session) -> Student:
    student = db_session.scalar(select(Student).order_by(Student.id))
    assert student is not None
    return student


def test_seeded_ratings_exist(db_session):
    ratings = db_session.scalars(select(RatingResult)).all()
    students = db_session.scalars(select(Student)).all()
    assert len(students) == 9
    assert len(ratings) == 9
    assert all(0 <= row.total_score <= 100 for row in ratings)


def test_add_test_result_updates_rating(db_session):
    student = _first_student(db_session)
    before = get_latest_rating(db_session, student.id).total_score
    subject_id = db_session.scalar(
        select(TestResult.subject_id).where(TestResult.student_id == student.id)
    )

    add_test_result(
        db_session,
        student_id=student.id,
        subject_id=subject_id,
        percentage=99,
        comment="Service test",
    )
    after = get_latest_rating(db_session, student.id)
    assert after.total_score >= before
    assert after.test_score == 25


def test_add_attendance_and_homework(db_session):
    student = _first_student(db_session)
    subject_id = db_session.scalar(
        select(TestResult.subject_id).where(TestResult.student_id == student.id)
    )

    attendance = add_attendance(db_session, student.id, "late", "Arrived after warmup")
    homework = add_homework(db_session, student.id, subject_id, "partial", "Two problems left")

    assert attendance.status == "late"
    assert homework.score == 6


def test_invalid_attendance_status(db_session):
    student = _first_student(db_session)
    with pytest.raises(ValueError, match="Invalid attendance status"):
        add_attendance(db_session, student.id, "vacation")


def test_missing_student_raises(db_session):
    with pytest.raises(ValueError, match="Student not found"):
        add_test_result(db_session, student_id=9999, subject_id=1, percentage=80)


def test_debt_create_and_pay(db_session):
    student = _first_student(db_session)
    debt = create_debt(
        db_session,
        student_id=student.id,
        amount=Decimal("120.00"),
        due_date=date.today() + timedelta(days=5),
        comment="Lab fee",
    )
    assert debt.status == "unpaid"

    paid = mark_debt_paid(db_session, debt.id)
    assert paid.status == "paid"
    remaining = db_session.scalars(select(Debt).where(Debt.id == debt.id)).one()
    assert remaining.status == "paid"


def test_dashboard_stats_and_search(db_session):
    stats = get_dashboard_stats(db_session)
    assert stats["students_count"] == 9
    assert stats["groups_count"] == 3
    assert stats["avg_rating"] > 0

    matches = search_students(db_session, "Amelia")
    assert len(matches) == 1
    assert matches[0].student_code == "EF-1001"
