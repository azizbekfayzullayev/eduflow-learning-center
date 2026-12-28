from sqlalchemy import func, select

from app.models import Group, Parent, Student, Teacher
from app.seed import seed


def test_seed_creates_fictional_demo_data(db_session):
    students = db_session.scalars(select(Student)).all()
    groups = db_session.scalars(select(Group)).all()
    teachers = db_session.scalars(select(Teacher)).all()
    parents = db_session.scalars(select(Parent)).all()

    assert len(students) == 9
    assert len(groups) == 3
    assert len(teachers) == 2
    assert len(parents) == 9
    assert all(student.student_code.startswith("EF-") for student in students)
    assert all(group.branch_name in {"Main Campus", "Riverside Campus"} for group in groups)
    assert all(student.phone.startswith("+1-555-") for student in students)


def test_seed_reset_is_idempotent(demo_db, db_session):
    seed(reset=True)
    db_session.expire_all()
    count = db_session.scalar(select(func.count(Student.id)))
    assert count == 9
