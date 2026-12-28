# EduFlow

EduFlow is a learning center management platform for training schools, tutoring studios, and course providers. Staff can track attendance, assessments, homework, conduct, and tuition from a FastAPI dashboard, while parents and teachers can review the same progress through an aiogram Telegram bot.

The repository ships with fictional demo data so you can run the full product locally without connecting to a real school, campus, or student directory.

## Features

- Admin dashboard for center-wide ratings, group performance, and open tuition
- Student directory with search, profile pages, and a parent-facing progress summary
- Teacher desk for recording tests, attendance, and homework
- Automatic rating engine that scores attendance, tests, activity, conduct, homework, and progress
- Tuition tracking with unpaid, overdue, and paid states
- Telegram bot flows for parents, teachers, and administrators
- SQLite demo database with realistic fictional seed data
- Pytest coverage for dashboard routes, CRUD flows, rating logic, and bot handlers

## Architecture

```txt
Browser ──► FastAPI dashboard (Jinja templates)
                 │
                 ├── SQLAlchemy models / rating services
                 │         │
                 │         └── SQLite demo database
                 │
Telegram ──► aiogram bot handlers ─┘
```

The web app and bot share the same database, services, and student summary formatter. Recording a test in either interface recalculates the student's rating and group rank.

### Rating model

| Area | Weight |
| --- | --- |
| Attendance | 30 |
| Tests | 25 |
| Activity | 15 |
| Conduct | 10 |
| Homework | 10 |
| Progress | 10 |
| **Total** | **100** |

## Tech stack

- Python 3.11+
- FastAPI, Jinja2, and static CSS for the dashboard
- SQLAlchemy 2.0 and SQLite for persistence
- aiogram 3 for the Telegram bot
- Pytest for automated tests

## Project structure

```txt
learning-center/
├── app/
│   ├── bot.py              # Telegram bot handlers
│   ├── config.py           # Environment-backed settings
│   ├── database.py         # Engine and session factory
│   ├── main.py             # FastAPI dashboard
│   ├── models.py           # SQLAlchemy models
│   ├── presenters.py       # UI labels and bot summaries
│   ├── seed.py             # Fictional demo data
│   ├── services.py         # Ratings, CRUD, and dashboard stats
│   ├── static/
│   └── templates/
├── tests/
├── .env.example
├── requirements.txt
└── README.md
```

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

`.env.example` contains placeholders only:

```env
APP_NAME=EduFlow
DATABASE_URL=sqlite:///./eduflow.db
BOT_TOKEN=your_telegram_bot_token_here
ENV=local
CURRENCY_SYMBOL=$
CAMPUS_NAME=Main Campus
LOG_LEVEL=INFO
```

Create a bot with [BotFather](https://t.me/BotFather) and put the token in `.env` if you want to run the Telegram demo. Never commit a real token.

## Demo data

Load or reset the fictional dataset:

```bash
python -m app.seed
```

This creates `eduflow.db` with sample campuses, groups, teachers, parents, students, attendance, tests, homework, and tuition records. The dashboard also seeds an empty database automatically on startup.

## Run the dashboard

```bash
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

Useful routes:

- `/dashboard` — center overview and top ratings
- `/students` — searchable student directory
- `/teacher` — record tests, attendance, and homework
- `/debts` — tuition balances
- `/health` — service health check
- `/api/student/{id}/rating` — JSON rating payload

## Run the Telegram bot

In a second terminal:

```bash
python -m app.bot
```

Then send `/start` to the bot. Demo commands:

- `/parent` — open a student progress summary
- `/teacher` — record a sample test or absence
- `/top` — show center rankings
- `/help` — list commands

## Run tests

```bash
pytest -q
```

The suite covers rating calculations, service-layer CRUD, FastAPI pages and form flows, bot handlers with mocked Telegram objects, seed data, and a repository scan for leftover client branding or live tokens.

## Demo walkthrough

1. Open the dashboard and review average rating, top students, and open tuition.
2. Search for a student and open the profile page.
3. Record a new test from the teacher desk and confirm the rating updates.
4. Mark a tuition balance as paid.
5. Start the Telegram bot and open the same student from the parent view.

## Notes for production use

This repository is a portfolio-ready local demo. A production rollout would typically add authentication, role-based access, PostgreSQL, migrations, background notifications, and hosted deployment.

## License

MIT © 2026 Azizbek Fayzullayev
