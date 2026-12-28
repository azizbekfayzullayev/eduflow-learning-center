from __future__ import annotations

import asyncio
import logging
from datetime import date

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import database
from app.config import get_settings
from app.logging_config import configure_logging
from app.models import Group, Student, Subject
from app.presenters import format_student_dashboard
from app.seed import ensure_demo_data
from app.services import add_attendance, add_test_result, get_group_top

logger = logging.getLogger(__name__)
router = Router()


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Parent view", callback_data="parent_demo")],
            [InlineKeyboardButton(text="Teacher view", callback_data="teacher_demo")],
            [InlineKeyboardButton(text="Center rankings", callback_data="admin_top")],
        ]
    )


def back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Main menu", callback_data="main_menu")]]
    )


def welcome_text() -> str:
    app_name = get_settings().app_name
    return (
        f"{app_name}\n\n"
        "Learning center assistant for parents, teachers, and administrators.\n"
        "Choose a role to explore the demo flow."
    )


@router.message(CommandStart())
@router.message(Command("start"))
async def start(message: Message) -> None:
    await message.answer(welcome_text(), reply_markup=main_menu())


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Commands:\n"
        "/start — open the main menu\n"
        "/parent — browse a student dashboard\n"
        "/teacher — record a demo test or absence\n"
        "/top — show center rankings\n"
        "/help — show this message",
        reply_markup=main_menu(),
    )


@router.callback_query(F.data == "main_menu")
async def callback_main_menu(callback: CallbackQuery) -> None:
    if callback.message:
        await callback.message.edit_text(welcome_text(), reply_markup=main_menu())
    await callback.answer()


@router.message(Command("parent"))
async def parent_command(message: Message) -> None:
    await show_parent_demo(message)


@router.callback_query(F.data == "parent_demo")
async def parent_callback(callback: CallbackQuery) -> None:
    if callback.message:
        await show_parent_demo(callback.message, edit=True)
    await callback.answer()


async def show_parent_demo(message: Message, edit: bool = False) -> None:
    with database.SessionLocal() as db:
        students = db.scalars(select(Student).order_by(Student.full_name)).all()
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=student.full_name, callback_data=f"student:{student.id}"
                    )
                ]
                for student in students
            ]
            + [[InlineKeyboardButton(text="Main menu", callback_data="main_menu")]]
        )

    text = "Parent view\n\nSelect a student:"
    if not students:
        text = "Parent view\n\nNo students are loaded yet. Run python -m app.seed."
    if edit:
        await message.edit_text(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("student:"))
async def student_dashboard(callback: CallbackQuery) -> None:
    student_id = int(callback.data.split(":", 1)[1])
    with database.SessionLocal() as db:
        student = db.scalar(
            select(Student)
            .options(selectinload(Student.group))
            .where(Student.id == student_id)
        )
        if not student:
            await callback.answer("Student not found", show_alert=True)
            return
        text = format_student_dashboard(db, student)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Students", callback_data="parent_demo")],
            [InlineKeyboardButton(text="Main menu", callback_data="main_menu")],
        ]
    )
    if callback.message:
        await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.message(Command("teacher"))
async def teacher_command(message: Message) -> None:
    await show_teacher_demo(message)


@router.callback_query(F.data == "teacher_demo")
async def teacher_callback(callback: CallbackQuery) -> None:
    if callback.message:
        await show_teacher_demo(callback.message, edit=True)
    await callback.answer()


async def show_teacher_demo(message: Message, edit: bool = False) -> None:
    with database.SessionLocal() as db:
        groups = db.scalars(select(Group).order_by(Group.name)).all()
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=group.name, callback_data=f"group:{group.id}")]
                for group in groups
            ]
            + [[InlineKeyboardButton(text="Main menu", callback_data="main_menu")]]
        )

    text = "Teacher view\n\nSelect a group:"
    if edit:
        await message.edit_text(text, reply_markup=keyboard)
    else:
        await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("group:"))
async def group_dashboard(callback: CallbackQuery) -> None:
    group_id = int(callback.data.split(":", 1)[1])
    with database.SessionLocal() as db:
        group = db.get(Group, group_id)
        if not group:
            await callback.answer("Group not found", show_alert=True)
            return
        students = db.scalars(
            select(Student).where(Student.group_id == group_id).order_by(Student.full_name)
        ).all()
        top = get_group_top(db, group_id=group_id, limit=5)

        lines = [group.name, "", "Group ranking:"]
        if not top:
            lines.append("No ratings yet.")
        for row in top:
            lines.append(
                f"#{row.rank or '-'} {row.student.full_name} — {row.total_score}/100"
            )

        keyboard_rows = []
        for student in students:
            first_name = student.full_name.split()[0]
            keyboard_rows.append(
                [
                    InlineKeyboardButton(
                        text=f"Record 95% test: {first_name}",
                        callback_data=f"demo_test:{student.id}",
                    ),
                    InlineKeyboardButton(
                        text=f"Mark absent: {first_name}",
                        callback_data=f"demo_absent:{student.id}",
                    ),
                ]
            )
        keyboard_rows.append(
            [InlineKeyboardButton(text="Groups", callback_data="teacher_demo")]
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

    if callback.message:
        await callback.message.edit_text("\n".join(lines), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("demo_test:"))
async def demo_add_test(callback: CallbackQuery) -> None:
    student_id = int(callback.data.split(":", 1)[1])
    with database.SessionLocal() as db:
        student = db.scalar(
            select(Student)
            .options(selectinload(Student.group))
            .where(Student.id == student_id)
        )
        subject = db.scalar(select(Subject).order_by(Subject.id))
        if not student or not subject:
            await callback.answer("Required data was not found", show_alert=True)
            return
        add_test_result(
            db,
            student_id=student.id,
            subject_id=subject.id,
            percentage=95,
            comment="Recorded from the Telegram demo",
            test_date=date.today(),
        )
        text = format_student_dashboard(db, student)

    if callback.message:
        await callback.message.answer(
            "Test result saved. A parent notification would look like this:\n\n" + text
        )
    await callback.answer("Test saved")
    logger.info("Bot recorded demo test for student_id=%s", student_id)


@router.callback_query(F.data.startswith("demo_absent:"))
async def demo_add_absent(callback: CallbackQuery) -> None:
    student_id = int(callback.data.split(":", 1)[1])
    with database.SessionLocal() as db:
        student = db.scalar(
            select(Student)
            .options(selectinload(Student.group))
            .where(Student.id == student_id)
        )
        if not student:
            await callback.answer("Student not found", show_alert=True)
            return
        add_attendance(
            db,
            student_id=student.id,
            status="absent",
            comment="Marked absent from the Telegram demo",
            lesson_date=date.today(),
        )
        text = format_student_dashboard(db, student)

    if callback.message:
        await callback.message.answer(
            "Absence saved. A parent notification would look like this:\n\n" + text
        )
    await callback.answer("Attendance saved")
    logger.info("Bot recorded demo absence for student_id=%s", student_id)


@router.message(Command("top"))
async def top_command(message: Message) -> None:
    await show_top(message)


@router.callback_query(F.data == "admin_top")
async def top_callback(callback: CallbackQuery) -> None:
    if callback.message:
        await show_top(callback.message, edit=True)
    await callback.answer()


async def show_top(message: Message, edit: bool = False) -> None:
    with database.SessionLocal() as db:
        top = get_group_top(db, limit=10)
        lines = ["Center rankings", ""]
        if not top:
            lines.append("No ratings yet.")
        for row in top:
            lines.append(
                f"#{row.rank or '-'} {row.student.full_name} — {row.total_score}/100 — {row.status_label}"
            )
    text = "\n".join(lines)
    if edit:
        await message.edit_text(text, reply_markup=back_menu())
    else:
        await message.answer(text, reply_markup=back_menu())


async def main() -> None:
    configure_logging()
    ensure_demo_data()
    settings = get_settings()
    if not settings.bot_token_configured:
        logger.error(
            "BOT_TOKEN is missing. Copy .env.example to .env and set a token from BotFather."
        )
        raise SystemExit(1)

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher()
    dp.include_router(router)
    logger.info("Bot polling started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
