from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import case, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import get_db
from app.logging_config import configure_logging
from app.models import Attendance, Debt, Group, Student, Subject, TestResult
from app.presenters import attendance_label, format_student_dashboard, homework_label, money, status_tone
from app.seed import ensure_demo_data
from app.services import (
    add_attendance,
    add_homework,
    add_test_result,
    create_debt,
    get_dashboard_stats,
    get_group_top,
    get_latest_rating,
    mark_debt_paid,
    recalculate_group_ratings,
    search_students,
)

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    ensure_demo_data()
    logger.info("EduFlow dashboard is ready")
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Learning center management platform with ratings, attendance, tuition, and a Telegram bot.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.filters["money"] = money
templates.env.filters["status_tone"] = status_tone
templates.env.filters["attendance_label"] = attendance_label
templates.env.filters["homework_label"] = homework_label


def render_template(request: Request, name: str, context: dict, status_code: int = 200):
    payload = {
        "app_name": get_settings().app_name,
        "campus_name": get_settings().campus_name,
        **context,
    }
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=payload,
        status_code=status_code,
    )


def _wants_json(request: Request) -> bool:
    return request.url.path.startswith("/api") or "application/json" in request.headers.get(
        "accept", ""
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if _wants_json(request):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return render_template(
        request,
        "error.html",
        {
            "active_page": "",
            "status_code": exc.status_code,
            "detail": exc.detail,
        },
        status_code=exc.status_code,
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    logger.warning("Request validation failed: %s", exc)
    if _wants_json(request):
        return JSONResponse(status_code=400, content={"detail": str(exc)})
    return render_template(
        request,
        "error.html",
        {"active_page": "", "status_code": 400, "detail": str(exc)},
        status_code=400,
    )


@app.get("/health")
def health():
    return {"status": "ok", "app": get_settings().app_name}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/dashboard")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    stats = get_dashboard_stats(db)
    top = get_group_top(db, limit=10)
    groups = db.scalars(select(Group).order_by(Group.name)).all()

    return render_template(
        request=request,
        name="dashboard.html",
        context={
            "stats": stats,
            "top": top,
            "groups": groups,
            "active_page": "dashboard",
        },
    )


@app.get("/students", response_class=HTMLResponse)
def students(
    request: Request,
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    rows = search_students(db, q)
    return render_template(
        request=request,
        name="students.html",
        context={
            "students": rows,
            "query": q or "",
            "active_page": "students",
        },
    )


@app.get("/students/{student_id}", response_class=HTMLResponse)
def student_detail(student_id: int, request: Request, db: Session = Depends(get_db)):
    student = db.scalar(
        select(Student)
        .options(selectinload(Student.group), selectinload(Student.debts))
        .where(Student.id == student_id)
    )
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    rating = get_latest_rating(db, student.id)
    tests = db.scalars(
        select(TestResult)
        .options(selectinload(TestResult.subject))
        .where(TestResult.student_id == student.id)
        .order_by(TestResult.test_date.desc())
    ).all()
    attendance = db.scalars(
        select(Attendance)
        .where(Attendance.student_id == student.id)
        .order_by(Attendance.lesson_date.desc())
        .limit(10)
    ).all()
    debts = db.scalars(select(Debt).where(Debt.student_id == student.id)).all()
    homework = student.homework
    bot_message = format_student_dashboard(db, student)

    return render_template(
        request=request,
        name="student_detail.html",
        context={
            "student": student,
            "rating": rating,
            "tests": tests,
            "attendance": attendance,
            "debts": debts,
            "homework": homework,
            "bot_message": bot_message,
            "active_page": "students",
        },
    )


@app.get("/teacher", response_class=HTMLResponse)
def teacher_panel(request: Request, db: Session = Depends(get_db)):
    students = db.scalars(
        select(Student).options(selectinload(Student.group)).order_by(Student.full_name)
    ).all()
    subjects = db.scalars(select(Subject).order_by(Subject.name)).all()
    groups = db.scalars(select(Group).order_by(Group.name)).all()

    return render_template(
        request=request,
        name="teacher.html",
        context={
            "students": students,
            "subjects": subjects,
            "groups": groups,
            "active_page": "teacher",
        },
    )


def _redirect_student_or_error(student_id: int, db: Session) -> RedirectResponse:
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return RedirectResponse(url=f"/students/{student_id}", status_code=303)


@app.post("/teacher/test")
def teacher_add_test(
    student_id: int = Form(...),
    subject_id: int = Form(...),
    percentage: int = Form(...),
    comment: str = Form(""),
    db: Session = Depends(get_db),
):
    try:
        add_test_result(
            db,
            student_id=student_id,
            subject_id=subject_id,
            percentage=percentage,
            comment=comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _redirect_student_or_error(student_id, db)


@app.post("/teacher/attendance")
def teacher_add_attendance(
    student_id: int = Form(...),
    status: str = Form(...),
    comment: str = Form(""),
    db: Session = Depends(get_db),
):
    try:
        add_attendance(db, student_id=student_id, status=status, comment=comment)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _redirect_student_or_error(student_id, db)


@app.post("/teacher/homework")
def teacher_add_homework(
    student_id: int = Form(...),
    subject_id: int = Form(...),
    status: str = Form(...),
    comment: str = Form(""),
    db: Session = Depends(get_db),
):
    try:
        add_homework(
            db,
            student_id=student_id,
            subject_id=subject_id,
            status=status,
            comment=comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _redirect_student_or_error(student_id, db)


@app.get("/debts", response_class=HTMLResponse)
def debts(request: Request, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Debt)
        .options(selectinload(Debt.student))
        .order_by(
            case(
                (Debt.status == "overdue", 0),
                (Debt.status == "unpaid", 1),
                else_=2,
            ),
            Debt.due_date.asc(),
        )
    ).all()
    students = db.scalars(select(Student).order_by(Student.full_name)).all()

    return render_template(
        request=request,
        name="debts.html",
        context={
            "debts": rows,
            "students": students,
            "today": date.today().isoformat(),
            "active_page": "debts",
        },
    )


@app.post("/debts")
def create_debt_route(
    student_id: int = Form(...),
    amount: str = Form(...),
    due_date: str = Form(...),
    comment: str = Form(""),
    db: Session = Depends(get_db),
):
    try:
        parsed_amount = Decimal(amount)
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid amount.") from exc

    try:
        parsed_due_date = date.fromisoformat(due_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Invalid due date format. Use YYYY-MM-DD."
        ) from exc

    try:
        create_debt(
            db,
            student_id=student_id,
            amount=parsed_amount,
            due_date=parsed_due_date,
            comment=comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return RedirectResponse(url="/debts", status_code=303)


@app.post("/debts/{debt_id}/pay")
def pay_debt(debt_id: int, db: Session = Depends(get_db)):
    try:
        mark_debt_paid(db, debt_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return RedirectResponse(url="/debts", status_code=303)


@app.post("/groups/{group_id}/recalculate")
def recalc_group(group_id: int, db: Session = Depends(get_db)):
    group = db.get(Group, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    recalculate_group_ratings(db, group_id)
    db.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/api/dashboard")
def dashboard_api(db: Session = Depends(get_db)):
    stats = get_dashboard_stats(db)
    return {
        "students_count": stats["students_count"],
        "groups_count": stats["groups_count"],
        "unpaid_debt": str(stats["unpaid_debt"]),
        "avg_rating": stats["avg_rating"],
        "overdue_count": stats["overdue_count"],
    }


@app.get("/api/student/{student_id}/rating")
def student_rating_api(student_id: int, db: Session = Depends(get_db)):
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    rating = get_latest_rating(db, student.id)
    return {
        "student": student.full_name,
        "group": student.group.name if student.group else None,
        "attendance_score": rating.attendance_score,
        "test_score": rating.test_score,
        "activity_score": rating.activity_score,
        "discipline_score": rating.discipline_score,
        "homework_score": rating.homework_score,
        "development_score": rating.development_score,
        "total_score": rating.total_score,
        "status_label": rating.status_label,
        "rank": rating.rank,
    }
