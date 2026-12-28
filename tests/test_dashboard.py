from sqlalchemy import select

from app.models import Debt, Student, TestResult


def test_dashboard_page(client):
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "EduFlow" in response.text
    assert "Top ratings" in response.text
    assert "Learning Center Hub" in response.text
    assert "#1" in response.text
    assert "#2" in response.text


def test_students_page_and_search(client):
    response = client.get("/students")
    assert response.status_code == 200
    assert "Amelia Brooks" in response.text

    filtered = client.get("/students", params={"q": "Olivia"})
    assert filtered.status_code == 200
    assert "Olivia Rossi" in filtered.text
    assert "Amelia Brooks" not in filtered.text


def test_student_detail_page(client):
    listing = client.get("/students")
    assert listing.status_code == 200

    response = client.get("/students/1")
    assert response.status_code == 200
    assert "Parent Telegram summary" in response.text
    assert "Score breakdown" in response.text


def test_student_detail_404(client):
    response = client.get("/students/9999")
    assert response.status_code == 404
    assert "Student not found" in response.text


def test_teacher_and_debts_pages(client):
    teacher = client.get("/teacher")
    debts = client.get("/debts")
    assert teacher.status_code == 200
    assert "Teacher desk" in teacher.text
    assert debts.status_code == 200
    assert "Tuition" in debts.text


def test_teacher_can_record_test_and_rating_updates(client, db_session):
    student = db_session.scalar(select(Student).order_by(Student.id))
    subject_id = db_session.scalar(select(TestResult.subject_id).where(TestResult.student_id == student.id))
    before = client.get(f"/api/student/{student.id}/rating").json()["total_score"]

    response = client.post(
        "/teacher/test",
        data={
            "student_id": student.id,
            "subject_id": subject_id,
            "percentage": 99,
            "comment": "Dashboard flow",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == f"/students/{student.id}"

    after = client.get(f"/api/student/{student.id}/rating").json()["total_score"]
    assert after >= before


def test_teacher_attendance_and_homework_flow(client, db_session):
    student = db_session.scalar(select(Student).order_by(Student.id))
    subject_id = db_session.scalar(select(TestResult.subject_id).where(TestResult.student_id == student.id))

    attendance = client.post(
        "/teacher/attendance",
        data={"student_id": student.id, "status": "present", "comment": "On time"},
        follow_redirects=False,
    )
    homework = client.post(
        "/teacher/homework",
        data={
            "student_id": student.id,
            "subject_id": subject_id,
            "status": "done",
            "comment": "All complete",
        },
        follow_redirects=False,
    )
    assert attendance.status_code == 303
    assert homework.status_code == 303


def test_create_and_pay_debt(client, db_session):
    student = db_session.scalar(select(Student).order_by(Student.id))
    created = client.post(
        "/debts",
        data={
            "student_id": student.id,
            "amount": "180.00",
            "due_date": "2026-12-31",
            "comment": "Workshop fee",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303

    db_session.expire_all()
    debt = db_session.scalar(
        select(Debt).where(Debt.comment == "Workshop fee").order_by(Debt.id.desc())
    )
    assert debt is not None
    assert debt.status == "unpaid"

    paid = client.post(f"/debts/{debt.id}/pay", follow_redirects=False)
    assert paid.status_code == 303

    db_session.expire_all()
    refreshed = db_session.get(Debt, debt.id)
    assert refreshed.status == "paid"


def test_invalid_debt_date(client, db_session):
    student = db_session.scalar(select(Student).order_by(Student.id))
    response = client.post(
        "/debts",
        data={
            "student_id": student.id,
            "amount": "50",
            "due_date": "31-12-2026",
            "comment": "Bad date",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_recalculate_group(client):
    response = client.post("/groups/1/recalculate", follow_redirects=False)
    assert response.status_code == 303
    missing = client.post("/groups/999/recalculate", follow_redirects=False)
    assert missing.status_code == 404


def test_static_assets(client):
    css = client.get("/static/styles.css")
    icon = client.get("/static/favicon.svg")
    assert css.status_code == 200
    assert icon.status_code == 200
