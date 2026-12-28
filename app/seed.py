from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app import database
from app.config import get_settings
from app.database import Base, init_db
from app.logging_config import configure_logging
from app.models import (
    ActivityRecord,
    Attendance,
    Debt,
    DisciplineRecord,
    Group,
    HomeworkRecord,
    Parent,
    ParentStudent,
    Student,
    Subject,
    Teacher,
    TeacherGroup,
    TestResult,
)
from app.services import calculate_test_score_from_percentage, recalculate_all_ratings

logger = logging.getLogger(__name__)


def database_is_empty() -> bool:
    with database.SessionLocal() as db:
        count = db.scalar(select(func.count(Student.id))) or 0
        return count == 0


def seed(*, reset: bool = True) -> None:
    if reset:
        Base.metadata.drop_all(bind=database.engine)
    init_db()

    settings = get_settings()
    campus = settings.campus_name
    db = database.SessionLocal()
    try:
        math = Subject(name="Mathematics")
        english = Subject(name="English")
        physics = Subject(name="Physics")
        db.add_all([math, english, physics])
        db.flush()

        group_a = Group(name="Algebra A1", course_name="Mathematics", branch_name=campus)
        group_b = Group(name="English B1", course_name="English", branch_name=campus)
        group_c = Group(
            name="Physics C1", course_name="Physics", branch_name="Riverside Campus"
        )
        db.add_all([group_a, group_b, group_c])
        db.flush()

        teachers = [
            Teacher(full_name="Maya Chen", phone="+1-555-0100"),
            Teacher(full_name="Omar Haddad", phone="+1-555-0101"),
        ]
        db.add_all(teachers)
        db.flush()
        db.add_all(
            [
                TeacherGroup(
                    teacher_id=teachers[0].id, group_id=group_a.id, subject_id=math.id
                ),
                TeacherGroup(
                    teacher_id=teachers[0].id, group_id=group_b.id, subject_id=english.id
                ),
                TeacherGroup(
                    teacher_id=teachers[1].id, group_id=group_c.id, subject_id=physics.id
                ),
            ]
        )

        student_rows = [
            ("EF-1001", "Amelia Brooks", "+1-555-0201", "+1-555-0301", group_a.id),
            ("EF-1002", "Noah Patel", "+1-555-0202", "+1-555-0302", group_a.id),
            ("EF-1003", "Sofia Alvarez", "+1-555-0203", "+1-555-0303", group_a.id),
            ("EF-2001", "Liam Chen", "+1-555-0204", "+1-555-0304", group_b.id),
            ("EF-2002", "Maya Johnson", "+1-555-0205", "+1-555-0305", group_b.id),
            ("EF-2003", "Ethan Kim", "+1-555-0206", "+1-555-0306", group_b.id),
            ("EF-3001", "Olivia Rossi", "+1-555-0207", "+1-555-0307", group_c.id),
            ("EF-3002", "Daniel Okonkwo", "+1-555-0208", "+1-555-0308", group_c.id),
            ("EF-3003", "Hannah Berg", "+1-555-0209", "+1-555-0309", group_c.id),
        ]
        students = [
            Student(
                student_code=code,
                full_name=name,
                phone=phone,
                parent_phone=parent_phone,
                group_id=group_id,
            )
            for code, name, phone, parent_phone, group_id in student_rows
        ]
        db.add_all(students)
        db.flush()

        parents = [
            Parent(full_name="Jordan Brooks", phone="+1-555-0301"),
            Parent(full_name="Priya Patel", phone="+1-555-0302"),
            Parent(full_name="Luis Alvarez", phone="+1-555-0303"),
            Parent(full_name="Wei Chen", phone="+1-555-0304"),
            Parent(full_name="Aisha Johnson", phone="+1-555-0305"),
            Parent(full_name="Min Kim", phone="+1-555-0306"),
            Parent(full_name="Luca Rossi", phone="+1-555-0307"),
            Parent(full_name="Chioma Okonkwo", phone="+1-555-0308"),
            Parent(full_name="Erik Berg", phone="+1-555-0309"),
        ]
        db.add_all(parents)
        db.flush()
        for parent, student in zip(parents, students):
            db.add(ParentStudent(parent_id=parent.id, student_id=student.id))

        today = date.today()
        attendance_plan = {
            "Amelia Brooks": ["present", "present", "late", "present", "present", "present", "excused", "present"],
            "Noah Patel": ["present", "present", "present", "present", "present", "present", "present", "present"],
            "Sofia Alvarez": ["present", "absent", "late", "present", "absent", "present", "late", "present"],
            "Liam Chen": ["present", "present", "present", "late", "present", "present", "present", "present"],
            "Maya Johnson": ["present", "present", "present", "present", "late", "present", "present", "present"],
            "Ethan Kim": ["present", "absent", "present", "present", "present", "excused", "present", "present"],
            "Olivia Rossi": ["present", "present", "present", "present", "present", "present", "late", "present"],
            "Daniel Okonkwo": ["present", "late", "present", "absent", "present", "present", "present", "late"],
            "Hannah Berg": ["present", "present", "present", "present", "present", "present", "present", "excused"],
        }
        for student in students:
            for index, status in enumerate(attendance_plan[student.full_name]):
                score = {"present": 3, "late": 2, "excused": 2, "absent": 0}[status]
                db.add(
                    Attendance(
                        student_id=student.id,
                        group_id=student.group_id,
                        lesson_date=today - timedelta(days=8 - index),
                        status=status,
                        score=score,
                        comment="Demo attendance",
                        created_by="Demo teacher",
                    )
                )

        subject_for_group = {
            group_a.id: math.id,
            group_b.id: english.id,
            group_c.id: physics.id,
        }
        test_plan = {
            "Amelia Brooks": [88, 91, 94],
            "Noah Patel": [96, 93, 97],
            "Sofia Alvarez": [72, 78, 82],
            "Liam Chen": [89, 92, 90],
            "Maya Johnson": [84, 86, 91],
            "Ethan Kim": [70, 74, 79],
            "Olivia Rossi": [93, 95, 96],
            "Daniel Okonkwo": [77, 80, 83],
            "Hannah Berg": [90, 88, 92],
        }
        for student in students:
            subject_id = subject_for_group[student.group_id]
            for index, percentage in enumerate(test_plan[student.full_name]):
                db.add(
                    TestResult(
                        student_id=student.id,
                        group_id=student.group_id,
                        subject_id=subject_id,
                        test_date=today - timedelta(days=14 - index * 5),
                        percentage=percentage,
                        score=calculate_test_score_from_percentage(percentage),
                        comment="Demo test",
                        created_by="Demo teacher",
                    )
                )

        homework_plan = {
            "Amelia Brooks": ["done", "done", "partial", "done"],
            "Noah Patel": ["done", "done", "done", "done"],
            "Sofia Alvarez": ["partial", "not_done", "done", "partial"],
            "Liam Chen": ["done", "partial", "done", "done"],
            "Maya Johnson": ["done", "done", "done", "partial"],
            "Ethan Kim": ["partial", "partial", "not_done", "done"],
            "Olivia Rossi": ["done", "done", "done", "done"],
            "Daniel Okonkwo": ["done", "partial", "done", "partial"],
            "Hannah Berg": ["done", "done", "partial", "done"],
        }
        for student in students:
            subject_id = subject_for_group[student.group_id]
            for index, status in enumerate(homework_plan[student.full_name]):
                score = {"done": 10, "partial": 6, "not_done": 0}[status]
                db.add(
                    HomeworkRecord(
                        student_id=student.id,
                        group_id=student.group_id,
                        subject_id=subject_id,
                        homework_date=today - timedelta(days=7 - index),
                        status=status,
                        score=score,
                        comment="Demo homework",
                    )
                )

        activity_points = {
            "Amelia Brooks": 13,
            "Noah Patel": 15,
            "Sofia Alvarez": 9,
            "Liam Chen": 12,
            "Maya Johnson": 14,
            "Ethan Kim": 8,
            "Olivia Rossi": 15,
            "Daniel Okonkwo": 11,
            "Hannah Berg": 13,
        }
        for student in students:
            db.add(
                ActivityRecord(
                    student_id=student.id,
                    group_id=student.group_id,
                    record_date=today,
                    points=activity_points[student.full_name],
                    comment="Class participation",
                )
            )

        discipline_points = {
            "Amelia Brooks": -1,
            "Noah Patel": 0,
            "Sofia Alvarez": -3,
            "Liam Chen": -1,
            "Maya Johnson": 0,
            "Ethan Kim": -2,
            "Olivia Rossi": 0,
            "Daniel Okonkwo": -1,
            "Hannah Berg": 0,
        }
        for student in students:
            db.add(
                DisciplineRecord(
                    student_id=student.id,
                    group_id=student.group_id,
                    record_date=today,
                    type="general",
                    points=discipline_points[student.full_name],
                    comment="Demo conduct note",
                )
            )

        db.add_all(
            [
                Debt(
                    student_id=students[0].id,
                    amount=Decimal("350.00"),
                    due_date=today + timedelta(days=7),
                    status="unpaid",
                    comment="Monthly tuition",
                ),
                Debt(
                    student_id=students[2].id,
                    amount=Decimal("500.00"),
                    due_date=today - timedelta(days=3),
                    status="overdue",
                    comment="Overdue tuition payment",
                ),
                Debt(
                    student_id=students[5].id,
                    amount=Decimal("275.00"),
                    due_date=today + timedelta(days=12),
                    status="unpaid",
                    comment="Materials fee",
                ),
            ]
        )

        db.commit()
        recalculate_all_ratings(db)
        logger.info("Demo database seeded with %s students", len(students))
        print("Demo database seeded successfully.")
        print("Run web: uvicorn app.main:app --reload")
        print("Run bot: python -m app.bot")
    except Exception:
        db.rollback()
        logger.exception("Failed to seed demo database")
        raise
    finally:
        db.close()


def ensure_demo_data() -> None:
    init_db()
    if database_is_empty():
        logger.info("Empty database detected; loading fictional demo data")
        seed(reset=False)


if __name__ == "__main__":
    configure_logging()
    seed(reset=True)
