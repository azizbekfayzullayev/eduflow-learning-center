from unittest.mock import AsyncMock

import pytest
from sqlalchemy import func, select

from app.bot import (
    demo_add_absent,
    demo_add_test,
    group_dashboard,
    help_command,
    parent_callback,
    show_parent_demo,
    show_teacher_demo,
    show_top,
    start,
    student_dashboard,
    welcome_text,
)
from app.models import Attendance, Student, TestResult


def make_message() -> AsyncMock:
    message = AsyncMock()
    message.answer = AsyncMock()
    message.edit_text = AsyncMock()
    return message


def make_callback(data: str) -> AsyncMock:
    callback = AsyncMock()
    callback.data = data
    callback.message = make_message()
    callback.answer = AsyncMock()
    return callback


@pytest.mark.asyncio
async def test_start_shows_generic_welcome(demo_db):
    message = make_message()
    await start(message)
    message.answer.assert_awaited()
    text = message.answer.await_args.args[0]
    assert "EduFlow" in text
    assert "Learning center assistant" in text


@pytest.mark.asyncio
async def test_help_lists_commands(demo_db):
    message = make_message()
    await help_command(message)
    text = message.answer.await_args.args[0]
    assert "/parent" in text
    assert "/teacher" in text


@pytest.mark.asyncio
async def test_parent_and_student_dashboard(demo_db, db_session):
    message = make_message()
    await show_parent_demo(message)
    text = message.answer.await_args.args[0]
    assert "Select a student" in text

    student = db_session.scalar(select(Student).order_by(Student.id))
    callback = make_callback(f"student:{student.id}")
    await student_dashboard(callback)
    preview = callback.message.edit_text.await_args.args[0]
    assert student.full_name in preview
    assert "Overall rating" in preview


@pytest.mark.asyncio
async def test_parent_callback_edits_message(demo_db):
    callback = make_callback("parent_demo")
    await parent_callback(callback)
    callback.message.edit_text.assert_awaited()
    callback.answer.assert_awaited()


@pytest.mark.asyncio
async def test_teacher_group_and_rankings(demo_db):
    message = make_message()
    await show_teacher_demo(message)
    assert "Select a group" in message.answer.await_args.args[0]

    callback = make_callback("group:1")
    await group_dashboard(callback)
    text = callback.message.edit_text.await_args.args[0]
    assert "Group ranking" in text

    top_message = make_message()
    await show_top(top_message)
    assert "Center rankings" in top_message.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_demo_test_and_absence_write_records(demo_db, db_session):
    student = db_session.scalar(select(Student).order_by(Student.id))
    tests_before = db_session.scalar(
        select(func.count(TestResult.id)).where(TestResult.student_id == student.id)
    )
    attendance_before = db_session.scalar(
        select(func.count(Attendance.id)).where(Attendance.student_id == student.id)
    )

    test_callback = make_callback(f"demo_test:{student.id}")
    await demo_add_test(test_callback)
    absent_callback = make_callback(f"demo_absent:{student.id}")
    await demo_add_absent(absent_callback)

    db_session.expire_all()
    tests_after = db_session.scalar(
        select(func.count(TestResult.id)).where(TestResult.student_id == student.id)
    )
    attendance_after = db_session.scalar(
        select(func.count(Attendance.id)).where(Attendance.student_id == student.id)
    )
    assert tests_after == tests_before + 1
    assert attendance_after == attendance_before + 1
    test_callback.message.answer.assert_awaited()
    absent_callback.message.answer.assert_awaited()


@pytest.mark.asyncio
async def test_missing_student_alerts(demo_db):
    callback = make_callback("student:9999")
    await student_dashboard(callback)
    callback.answer.assert_awaited()
    assert callback.answer.await_args.kwargs.get("show_alert") is True


def test_welcome_text_is_generic():
    text = welcome_text()
    assert "EduFlow" in text
    assert "Choose a role" in text
