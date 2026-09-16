import json
import os
import random
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
try:
    from google import genai
except ImportError:
    genai = None

import auth
from database import MongoSession as Session
from database import create_db_and_tables, get_session, select
from models import AnalyzerData, Feedback, PaymentSubmission, QuizAttempt, QuizQuestion, User

# Constants and configuration
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
if not ADMIN_EMAIL:
    raise RuntimeError("ADMIN_EMAIL must be set to the account allowed to use the admin panel")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "https://issb-fastapi-app.onrender.com").rstrip("/")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
client = genai.Client(api_key=GEMINI_API_KEY) if genai and GEMINI_API_KEY else None

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "Template"
STATIC_DIR = BASE_DIR / "Static"

jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

PREMIUM_PRICE_PKR = os.environ.get("PREMIUM_PRICE_PKR", "1500")
FREE_QUIZ_WEEKLY_LIMIT = 3
FREE_QUIZ_TOTAL_LIMIT = 10

PAYMENT_ACCOUNTS = [
    {
        "id": "jazzcash_hammad",
        "holder": "Syed Hammad Raza",
        "number": "03334726885",
        "method": "JazzCash",
        "icon": "wallet",
    },
    {
        "id": "easypaisa_huzaifa",
        "holder": "Muhammad Huzaifa Waqas",
        "number": "03344112202",
        "method": "Easypaisa",
        "icon": "mobile-screen",
    },
]

MODULE_NAMES = {
    "premium_course": "Premium Course Access",
    "psycho": "Psychologist Test Package",
    "gto": "GTO Preparation Package",
    "deputy": "Deputy President Interview Coaching",
}
JAZZCASH_MERCHANT_ID = os.environ.get("JAZZCASH_MERCHANT_ID", "")
JAZZCASH_PASSWORD = os.environ.get("JAZZCASH_PASSWORD", "")
JAZZCASH_INTEGRITY_SALT = os.environ.get("JAZZCASH_INTEGRITY_SALT", "")
JAZZCASH_PAYMENT_URL = "https://payments.jazzcash.com.pk/ApplicationAPI/API/2.0/Purchase/DoMWalletTransaction"
JAZZCASH_RETURN_URL = os.environ.get("JAZZCASH_RETURN_URL", "https://issb-fastapi-app.onrender.com/payment")
JAZZCASH_AMOUNT_PKR = "1200.00"
JAZZCASH_AMOUNT_PAISE = "120000"

# FastAPI app and template setup
@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    yield

app = FastAPI(lifespan=lifespan, title="ISSB FastAPI App")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
jinja_env.globals["url_for"] = app.url_path_for


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        allowed_origin = f"{request.url.scheme}://{request.url.netloc}"
        if (origin and origin.rstrip("/") != allowed_origin) or (not origin and referer and not referer.startswith(allowed_origin + "/")):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'none'")
    if request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response

# --- Utility helpers ---

def parse_cnic(cnic_raw: str | None) -> int | None:
    if not cnic_raw:
        return None
    try:
        return int(str(cnic_raw).replace("-", "").strip())
    except (ValueError, TypeError):
        return None


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def render_template(request: Request, template_name: str, **context) -> HTMLResponse:
    template = jinja_env.get_template(template_name)
    content = template.render({"request": request, **context})
    return HTMLResponse(content)


def redirect_to_login(next_url: str = "/") -> RedirectResponse:
    return RedirectResponse(url=f"/login?{urlencode({'next': next_url})}", status_code=303)


def get_current_user(request: Request, session: Session) -> User | None:
    username = auth.decode_username_from_access_cookie(request)
    if not username:
        return None
    return session.exec(select(User).where(User.username == username)).first()


def page_auth_context(request: Request, session: Session) -> dict:
    """Auth flags for pages that work for guests and logged-in users alike."""
    current_user = get_current_user(request, session)
    return {
        "is_authenticated": current_user is not None,
        "current_user": current_user,
    }


def require_user(request: Request, session: Session, next_page: str = "/") -> tuple[User | None, RedirectResponse | None]:
    user = get_current_user(request, session)
    if user:
        return user, None
    return None, RedirectResponse(url=f"/login?{urlencode({'next': next_page})}", status_code=303)


def _require_admin_user_email(request: Request, session: Session) -> bool:
    username = auth.decode_username_from_access_cookie(request)
    if not username:
        return False

    admin_user = session.exec(select(User).where(User.username == username)).first()
    return bool(admin_user and (admin_user.email or "").lower() == ADMIN_EMAIL.lower())


def _module_name(module_id: str) -> str:
    return MODULE_NAMES.get(module_id, "Premium Course Access")


def _payment_account(account_id: str) -> dict | None:
    return next((a for a in PAYMENT_ACCOUNTS if a["id"] == account_id), None)


def _user_pending_payment(session: Session, user_id: int) -> PaymentSubmission | None:
    return session.exec(
        select(PaymentSubmission)
        .where(PaymentSubmission.user_id == user_id, PaymentSubmission.status == "pending")
        .order_by(PaymentSubmission.submitted_at.desc())
    ).first()


def _grant_premium_access(session: Session, user: User) -> None:
    user.premium_access = True
    user.premium_activated_at = datetime.now(timezone.utc)
    session.add(user)
    session.commit()


def _render_premium_page(request: Request, current_user: User, premium_status: str | None = None, message: str | None = None) -> HTMLResponse:
    return render_template(
        request,
        "premiumcourse.html",
        is_authenticated=True,
        current_user=current_user,
        premium_status=premium_status,
        message=message,
    )


def safe_int(value: str | None) -> int | None:
    try:
        return int(str(value).strip()) if value and str(value).strip() else None
    except Exception:
        return None


def safe_float(value: str | None) -> float | None:
    try:
        return float(str(value).strip()) if value and str(value).strip() else None
    except Exception:
        return None


def _build_stats(session: Session, user: User) -> dict:
    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == user.id)).first()
    quiz_attempts = session.exec(select(QuizAttempt).where(QuizAttempt.cnic == user.cnic)).all()

    stats = {
        "has_analyzer_data": analyzer_data is not None,
        "completion_percentage": analyzer_data.completion_percentage if analyzer_data else 0,
        "has_quiz_data": len(quiz_attempts) > 0,
        "physical_score": 0,
        "physical_grade": "N/A",
        "running_time": 0.0,
        "pushups": 0,
        "situps": 0,
        "chinups": 0,
        "bmi": 0.0,
        "bmi_status": "N/A",
        "medical_status": "No Data",
        "academic_status": "No Data",
        "matric_percentage": 0.0,
        "fsc_percentage": 0.0,
        "quiz_attempts": len(quiz_attempts),
        "average_quiz_score": 0.0,
        "quiz_category_counts": {},
        "quiz_category_average_scores": {},
        "conditions": {
            "Color Blind": False,
            "Flat Feet": False,
            "Knee Knocking": False,
        },
        "targets": {
            "running_time": 8.0,
            "pushups": 20,
            "situps": 25,
            "chinups": 5,
            "matric_percentage": 80.0,
            "fsc_percentage": 80.0,
            "quiz_score": 80.0,
            "bmi_low": 18.5,
            "bmi_high": 25.0,
        },
        "weak_areas": [],
    }

    if analyzer_data:
        stats.update({
            "physical_score": analyzer_data.physical_score,
            "physical_grade": analyzer_data.physical_grade,
            "running_time": round(analyzer_data.running_time or 0.0, 1),
            "pushups": analyzer_data.pushups or 0,
            "situps": analyzer_data.situps or 0,
            "chinups": analyzer_data.chinups or 0,
            "bmi": round(analyzer_data.bmi, 1) if analyzer_data.bmi is not None else 0.0,
            "bmi_status": analyzer_data.bmi_status,
            "medical_status": analyzer_data.medical_status,
            "academic_status": analyzer_data.academic_status,
            "matric_percentage": round(analyzer_data.matric_percentage or 0.0, 1),
            "fsc_percentage": round(analyzer_data.fsc_percentage or 0.0, 1),
            "conditions": {
                "Color Blind": analyzer_data.is_color_blind,
                "Flat Feet": analyzer_data.has_flat_feet,
                "Knee Knocking": analyzer_data.has_knee_knocking,
            },
            "weak_areas": analyzer_data.weak_areas or [],
        })

    if quiz_attempts:
        score_total = 0
        category_totals: dict[str, int] = {}
        category_counts: dict[str, int] = {}

        for attempt in quiz_attempts:
            score_total += attempt.score
            category = attempt.quiz_category or f"Category {attempt.test_id}"
            category_totals[category] = category_totals.get(category, 0) + attempt.score
            category_counts[category] = category_counts.get(category, 0) + 1

        stats["average_quiz_score"] = round(score_total / len(quiz_attempts), 1)
        stats["quiz_category_counts"] = {
            category: category_counts[category] for category in category_totals
        }
        stats["quiz_category_average_scores"] = {
            category: round(category_totals[category] / category_counts[category], 1)
            for category in category_totals
        }

    return stats


def _user_has_analyzer_data(session: Session, user: User) -> bool:
    return session.exec(select(AnalyzerData).where(AnalyzerData.user_id == user.id)).first() is not None


def _compute_leaderboard(session: Session) -> list[dict]:
    users = session.exec(select(User)).all()
    entries: list[dict] = []

    def medical_score_from_status(status: str) -> int:
        mapping = {
            "Fit": 100,
            "Weight Review": 70,
            "Vision Review": 60,
            "Orthopedic Review": 50,
            "Color Vision Review": 40,
            "Incomplete": 0,
        }
        return mapping.get(status, 0)

    for u in users:
        analyzer = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == u.id)).first()
        attempts = session.exec(select(QuizAttempt).where(QuizAttempt.cnic == u.cnic)).all()

        quiz_score = round(sum(a.score for a in attempts) / len(attempts), 1) if attempts else 0.0
        academic_score = 0.0
        if analyzer and (analyzer.matric_percentage or analyzer.fsc_percentage):
            academic_score = round(((analyzer.matric_percentage or 0.0) + (analyzer.fsc_percentage or 0.0)) / 2.0, 1)

        physical_score = analyzer.physical_score if analyzer else 0
        medical_score = medical_score_from_status(analyzer.medical_status) if analyzer else 0
        overall = round((quiz_score + academic_score + physical_score + medical_score) / 4.0, 1)

        entries.append({
            "user_id": u.id,
            "username": u.username,
            "firstname": u.firstname,
            "lastname": u.lastname,
            "quiz_score": quiz_score,
            "academic_score": academic_score,
            "physical_score": physical_score,
            "medical_score": medical_score,
            "overall_score": overall,
        })

    entries.sort(key=lambda entry: entry["overall_score"], reverse=True)
    for rank, entry in enumerate(entries, start=1):
        entry["rank"] = rank

    return entries


def _generate_7_week_plan(stats: dict) -> list[dict]:
    weak_areas = [area.lower() for area in stats.get("weak_areas", [])]
    plan: list[dict] = []

    schedule = [
        {"title": "Orientation & Foundation", "desc": "Establish your baseline and build a consistent routine."},
        {"title": "Endurance & Focus", "desc": "Improve stamina and mental readiness for ISSB tasks."},
        {"title": "Academic Strength", "desc": "Strengthen core subjects and exam-style practice."},
        {"title": "Strength & Speed", "desc": "Increase physical power and test pace."},
        {"title": "Psychological Edge", "desc": "Sharpen reasoning, decision-making, and personality skills."},
        {"title": "Teamwork Simulation", "desc": "Practice group tasks, communication and command exercises."},
        {"title": "Final Combat Readiness", "desc": "Review weak areas and finalise preparation."},
    ]

    for week_index, week in enumerate(schedule, start=1):
        physical = [
            "Warm-up mobility and active stretching",
            "Bodyweight strength work for core stability",
        ]
        academic = [
            "Plan daily study blocks and quick review sessions",
            "Keep current affairs notes up to date",
        ]
        quiz = [
            "Attempt one focused practice set",
            "Review mistakes and write short learning notes",
        ]

        if stats.get("running_time", 0) and stats["running_time"] > 8.5 or "endurance" in weak_areas or "running speed" in weak_areas:
            physical.append("Add interval training and tempo running")
        else:
            physical.append("Maintain pace with steady-state cardio")

        if stats.get("pushups", 0) < 15 or "upper body strength" in weak_areas:
            physical.append("Push-up progression and shoulder stability drills")
        if stats.get("situps", 0) < 20 or "core endurance" in weak_areas:
            physical.append("Core circuit: situps, planks, and leg raises")
        if stats.get("chinups", 0) < 3 or "pull-up strength" in weak_areas:
            physical.append("Negative chin-ups and grip control practice")
        if stats.get("bmi_status") != "Normal":
            physical.append("Nutrition focus for healthy bodyweight and energy")

        if stats.get("average_quiz_score", 0) < 75:
            quiz.append("Target weak-topic quizzes and error correction")
        else:
            quiz.append("Mixed timed practice to sharpen accuracy")

        if stats.get("academic_status") in ("Incomplete", "Needs Improvement") or "academic performance" in weak_areas:
            academic.append("Core subject drills: maths, physics, and English reasoning")
        elif stats.get("academic_status") == "Strong":
            academic.append("Advanced test-style questions and review sessions")
        else:
            academic.append("Consistent note review and flashcard recall")

        if week_index == 1:
            physical.insert(0, "Baseline physical assessment: run, pushups, situps, chin-ups")
            quiz.insert(0, "Initial diagnostic quiz to map strengths and weaknesses")
        if week_index == 2:
            academic.append("Set a revision routine for two subjects every day")
            quiz.append("Practice verbal and non-verbal reasoning drills")
        if week_index == 3:
            physical.append("Increase strength work with circuits and active recovery")
            academic.append("Master core formulas and practical examples")
        if week_index == 4:
            physical.append("Mid-plan field test and assess progress")
            quiz.append("Focus on problem areas with timed mocks")
        if week_index == 5:
            academic.append("WAT/TAT writing practice and psychological reasoning")
        if week_index == 6:
            physical.append("Group task rehearsal and decision drills")
            quiz.append("Complete a full-length mixed topical mock test")
        if week_index == 7:
            physical.append("Final recovery and peak readiness routine")
            academic.append("Review board FAQs and confidence notes")
            quiz = ["Attempt two full-length mock tests", "Review mistakes and finalise strengths"]

        plan.append({
            "week": week_index,
            "title": week["title"],
            "description": week["desc"],
            "tasks": {
                "physical": list(dict.fromkeys(physical)),
                "academic": list(dict.fromkeys(academic)),
                "quiz": list(dict.fromkeys(quiz)),
            },
        })
    return plan


def _map_test_id_to_category(test_id: int) -> str:
    return {1: "verbal", 2: "nonverbal"}.get(test_id, "academic")


def _load_attempt_runtime(session: Session, attempt: QuizAttempt) -> dict:
    now = datetime.now(timezone.utc)
    started_at = attempt.started_at
    if started_at and started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    duration = attempt.duration_seconds or 0
    elapsed = int((now - started_at).total_seconds()) if started_at else 0
    remaining = max(0, duration - elapsed)

    current_index = 0
    answered_count = 0
    selected_option = None
    normalized_answers: dict[str, str] = {}

    if attempt.answers:
        try:
            parsed = json.loads(attempt.answers)
            if isinstance(parsed, dict):
                current_index = int(parsed.get("_current_index", 0) or 0)
                normalized_answers = {
                    str(k): str(v).upper()
                    for k, v in parsed.items()
                    if k not in {"_current_index", "_question_ids"}
                }
                answered_count = len(normalized_answers)
        except Exception:
            normalized_answers = {}
            answered_count = 0

    questions = _load_attempt_questions(session, attempt)
    if not questions:
        return {
            "quiz_category": attempt.quiz_category,
            "timer_mmss": "00:00",
            "current_index_plus_1": 1,
            "total_questions": attempt.total_questions or 0,
            "answered_count": 0,
            "question": None,
            "remaining_seconds": remaining,
        }

    if current_index < 0:
        current_index = 0
    if current_index > len(questions) - 1:
        current_index = len(questions) - 1

    question = questions[current_index]
    selected_option = normalized_answers.get(str(question.id)) if question else None

    mm = int(remaining // 60)
    ss = int(remaining % 60)
    timer_mmss = f"{mm:02d}:{ss:02d}"
    started_at_ms = int(started_at.timestamp() * 1000) if started_at else 0

    return {
        "quiz_category": attempt.quiz_category,
        "timer_mmss": timer_mmss,
        "started_at_epoch_ms": started_at_ms,
        "duration_seconds": duration,
        "current_index_plus_1": current_index + 1,
        "total_questions": attempt.total_questions or len(questions),
        "answered_count": answered_count,
        "question": {
            "id": question.id,
            "question": question.question,
            "image_path": question.image_path,
            "option_a": question.option_a,
            "option_b": question.option_b,
            "option_c": question.option_c,
            "option_d": question.option_d,
            "selected_option": selected_option,
        },
    }


def _render_quiz_page(request: Request, session: Session, **kwargs) -> HTMLResponse:
    auth_context = page_auth_context(request, session)
    current_user = auth_context.get("current_user")
    if current_user and "quiz_usage" not in kwargs:
        kwargs["quiz_usage"] = _quiz_usage(session, current_user)
    return render_template(request, "quiz.html", **auth_context, **kwargs)


def _quiz_usage(session: Session, user: User) -> dict:
    """Return quiz usage and access status for a candidate."""
    attempts = session.exec(select(QuizAttempt).where(QuizAttempt.cnic == user.cnic)).all()
    now = datetime.now(timezone.utc)
    weekly_cutoff = now.timestamp() - (7 * 24 * 60 * 60)
    weekly_attempts = 0
    for attempt in attempts:
        started_at = attempt.started_at
        if started_at:
            if started_at.tzinfo is None:
                started_at = started_at.replace(tzinfo=timezone.utc)
            if started_at.timestamp() >= weekly_cutoff:
                weekly_attempts += 1
    return {
        "is_premium": bool(user.premium_access),
        "weekly_attempts": weekly_attempts,
        "weekly_limit": FREE_QUIZ_WEEKLY_LIMIT,
        "total_attempts": len(attempts),
        "total_limit": FREE_QUIZ_TOTAL_LIMIT,
        "can_start": bool(user.premium_access)
        or (weekly_attempts < FREE_QUIZ_WEEKLY_LIMIT and len(attempts) < FREE_QUIZ_TOTAL_LIMIT),
    }


def _attempt_question_ids(attempt: QuizAttempt) -> list[int]:
    """Read the fixed randomized question order stored on an attempt."""
    if not attempt.answers:
        return []
    try:
        parsed = json.loads(attempt.answers)
        question_ids = parsed.get("_question_ids", []) if isinstance(parsed, dict) else []
        return [int(question_id) for question_id in question_ids]
    except (TypeError, ValueError, json.JSONDecodeError):
        return []


def _load_attempt_questions(session: Session, attempt: QuizAttempt) -> list[QuizQuestion]:
    question_ids = _attempt_question_ids(attempt)
    if question_ids:
        found = session.exec(select(QuizQuestion).where(QuizQuestion.id.in_(question_ids))).all()
        questions_by_id = {question.id: question for question in found}
        return [questions_by_id[question_id] for question_id in question_ids if question_id in questions_by_id]
    return session.exec(
        select(QuizQuestion)
        .where(QuizQuestion.category == attempt.quiz_category)
        .limit(max(50, attempt.total_questions or 0))
    ).all()[: (attempt.total_questions or 0)]

# --- Public pages ---

@app.get("/signup")
async def get_signup(request: Request):
    """Render signup page."""
    if auth.is_authenticated_user_request(request):
        return RedirectResponse(url="/", status_code=303)

    return render_template(
        request,
        "signup.html",
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.post("/signup")
async def create_user(request: Request, session: Session = Depends(get_session)):
    """Handle user signup submission."""
    form = await request.form()
    firstname = form.get("firstname")
    lastname = form.get("lastname")
    username = form.get("username")
    email = normalize_email(form.get("email"))
    cnic_raw = form.get("cnic")
    password = form.get("password")

    if not (firstname and lastname and username and email and cnic_raw and password):
        return RedirectResponse(url=f"/signup?{urlencode({'error': 'Missing required fields'})}", status_code=303)

    cnic = parse_cnic(cnic_raw)
    if cnic is None:
        return RedirectResponse(url=f"/signup?{urlencode({'error': 'Invalid CNIC'})}", status_code=303)

    if session.exec(select(User).where(User.username == username)).first():
        return RedirectResponse(url=f"/signup?{urlencode({'error': 'Username already registered'})}", status_code=303)
    if session.exec(select(User).where(User.email == email)).first():
        return RedirectResponse(url=f"/signup?{urlencode({'error': 'Email already registered'})}", status_code=303)
    if session.exec(select(User).where(User.cnic == cnic)).first():
        return RedirectResponse(url=f"/signup?{urlencode({'error': 'CNIC already registered'})}", status_code=303)

    db_user = User(
        firstname=firstname,
        lastname=lastname,
        username=username,
        email=email,
        cnic=cnic,
        hashed_password=auth.get_password_hash(password),
    )
    session.add(db_user)
    session.commit()
    session.refresh(db_user)

    return RedirectResponse(url=f"/login?{urlencode({'success': 'Account created successfully! You can now login.'})}", status_code=303)


@app.get("/login")
async def get_login(request: Request):
    """Render login page."""
    return render_template(
        request,
        "login.html",
        is_authenticated=auth.is_authenticated_user_request(request),
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
        next_page=request.query_params.get("next", "/"),
    )


@app.post("/login")
async def login_user(request: Request, response: Response, session: Session = Depends(get_session)):
    """Authenticate user and set access cookie."""
    if auth.is_authenticated_user_request(request):
        return RedirectResponse(url=f"/login?{urlencode({'error': 'You are already logged in'})}", status_code=303)

    form = await request.form()
    email = normalize_email(form.get("email"))
    cnic_raw = form.get("cnic")
    password = form.get("password") or ""
    next_page = form.get("next") or "/"
    if not next_page.startswith("/"):
        next_page = "/"

    if not (email and cnic_raw and password):
        return RedirectResponse(
            url=f"/login?{urlencode({'error': 'Please enter email, CNIC, and password.', 'next': next_page})}",
            status_code=303,
        )

    cnic = parse_cnic(cnic_raw)
    if cnic is None:
        return RedirectResponse(
            url=f"/login?{urlencode({'error': 'CNIC format is invalid. Use 12345-1234567-1 or digits only.', 'next': next_page})}",
            status_code=303,
        )

    user = session.exec(select(User).where(User.email == email)).first()
    if not user:
        return RedirectResponse(
            url=f"/login?{urlencode({'error': 'No account found with this email. Sign up first or check spelling.', 'next': next_page})}",
            status_code=303,
        )
    if user.cnic != cnic:
        return RedirectResponse(
            url=f"/login?{urlencode({'error': 'CNIC does not match this email. Use the CNIC from signup (dashes optional).', 'next': next_page})}",
            status_code=303,
        )
    if not auth.verify_password(password, user.hashed_password):
        return RedirectResponse(
            url=f"/login?{urlencode({'error': 'Password is incorrect.', 'next': next_page})}",
            status_code=303,
        )

    access_token = auth.create_access_token(data={"sub": user.username})

    redirect_resp = RedirectResponse(url=next_page, status_code=303)
    redirect_resp.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=True,
        max_age=7200,
        samesite="lax",
        path="/",
    )
    return redirect_resp


@app.post("/logout")
def logout(request: Request, response: Response):
    """Log out the current user by clearing access cookie."""
    accept_header = (request.headers.get("accept") or "").lower()
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest" or "application/json" in accept_header

    if is_ajax:
        resp = JSONResponse({"message": "Logged out successfully"})
        resp.delete_cookie(key="access_token", path="/")
        return resp

    redirect_resp = RedirectResponse(url="/", status_code=303)
    redirect_resp.delete_cookie(key="access_token", path="/")
    return redirect_resp

# --- Authenticated pages ---

@app.get("/")
async def get_home(request: Request, session: Session = Depends(get_session)):
    """Render the application home page."""
    current_user = get_current_user(request, session)
    return render_template(
        request,
        "main.html",
        is_authenticated=current_user is not None,
        current_user=current_user,
        has_analyzer_data=_user_has_analyzer_data(session, current_user) if current_user else False,
    )


@app.get("/premium")
async def get_premium(request: Request, session: Session = Depends(get_session)):
    """Render the premium landing page."""
    current_user = get_current_user(request, session)
    return render_template(
        request,
        "premium.html",
        is_authenticated=current_user is not None,
        current_user=current_user,
    )


@app.get("/analyzer")
async def get_analyzer(request: Request, session: Session = Depends(get_session)):
    """Render the analyzer overview page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/analyzer'})}", status_code=303)

    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    weak_areas = analyzer_data.weak_areas if analyzer_data else []
    suggested_course = None

    if analyzer_data:
        if analyzer_data.preferred_course:
            suggested_course = f"Selected: {analyzer_data.preferred_course}. Confirm final branch assignment after additional review."
        else:
            if analyzer_data.medical_status == "Fit" and analyzer_data.physical_grade in ("Excellent", "Strong") and analyzer_data.academic_status in ("Outstanding", "Strong"):
                suggested_course = "Recommended: Infantry / Armored Corps — strong physical readiness with solid academic performance."
            elif analyzer_data.medical_status == "Fit" and analyzer_data.academic_status == "Outstanding":
                suggested_course = "Recommended: Engineering / Signals — high academics and good medical fitness suit technical corps."
            elif analyzer_data.medical_status in ("Vision Review", "Orthopedic Review", "Weight Review", "Color Vision Review"):
                suggested_course = "Recommended: Logistics / Administration or follow-up medical training until fitness concerns are cleared."
            elif analyzer_data.academic_status == "Needs Improvement":
                suggested_course = "Academic performance needs improvement. Focus on study and re-evaluate for officer/technical roles."
            elif analyzer_data.physical_grade in ("Poor", "Fair"):
                suggested_course = "Physical fitness needs improvement. Prioritise endurance and strength before committing to any elite branch."
            else:
                suggested_course = "Review all sections closely and complete missing data before final branch recommendation."

    return render_template(
        request,
        "analyzer.html",
        is_authenticated=True,
        current_user=current_user,
        analyzer_data=analyzer_data,
        report={
            "completion_percentage": analyzer_data.completion_percentage if analyzer_data else 0,
            "bmi": analyzer_data.bmi if analyzer_data else None,
            "bmi_status": analyzer_data.bmi_status if analyzer_data else "N/A",
            "physical_score": analyzer_data.physical_score if analyzer_data else 0,
            "physical_grade": analyzer_data.physical_grade if analyzer_data else "Pending",
            "medical_status": analyzer_data.medical_status if analyzer_data else "Incomplete",
            "academic_status": analyzer_data.academic_status if analyzer_data else "N/A",
            "running_time": analyzer_data.running_time if analyzer_data else None,
            "pushups": analyzer_data.pushups if analyzer_data else None,
            "situps": analyzer_data.situps if analyzer_data else None,
            "chinups": analyzer_data.chinups if analyzer_data else None,
            "height": analyzer_data.height if analyzer_data else None,
            "weight": analyzer_data.weight if analyzer_data else None,
            "chest": analyzer_data.chest if analyzer_data else None,
            "eyesight_left": analyzer_data.eyesight_left if analyzer_data else None,
            "eyesight_right": analyzer_data.eyesight_right if analyzer_data else None,
            "medical_conditions": ", ".join(
                [
                    label for label in [
                        "Color Blind" if analyzer_data and analyzer_data.is_color_blind else None,
                        "Flat Feet" if analyzer_data and analyzer_data.has_flat_feet else None,
                        "Knee Knocking" if analyzer_data and analyzer_data.has_knee_knocking else None,
                    ]
                    if label
                ]
            ) or None,
            "physical_notes": analyzer_data.medical_notes if analyzer_data else None,
        },
        weak_areas=weak_areas,
        suggested_course=suggested_course,
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.get("/analyzer/prepare")
async def analyzer_prepare(request: Request, session: Session = Depends(get_session)):
    """Show a temporary preparation redirect page before sending users to the planner."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/analyzer/prepare'})}", status_code=303)

    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    return render_template(
        request,
        "analyzer_prepare.html",
        is_authenticated=True,
        current_user=current_user,
    )


@app.post("/analyze")
async def submit_analysis(request: Request, session: Session = Depends(get_session)):
    """Accept analyzer form submission and save core user data."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/'})}", status_code=303)

    form = await request.form()
    height = safe_float(form.get("height"))
    weight = safe_float(form.get("weight"))
    chest = safe_float(form.get("chest"))
    matric_percentage = safe_float(form.get("matric_percentage"))
    fsc_percentage = safe_float(form.get("fsc_percentage"))

    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    if not analyzer_data:
        analyzer_data = AnalyzerData(user_id=current_user.id)

    analyzer_data.height = height
    analyzer_data.weight = weight
    analyzer_data.chest = chest
    analyzer_data.matric_percentage = matric_percentage
    analyzer_data.fsc_percentage = fsc_percentage
    analyzer_data.updated_at = datetime.now(timezone.utc)

    session.add(analyzer_data)
    session.commit()
    session.refresh(analyzer_data)

    if analyzer_data.is_complete:
        return RedirectResponse(url="/analyzer/prepare", status_code=303)
    return RedirectResponse(url="/analyzer", status_code=303)


@app.get("/stats")
async def get_stats_overview(request: Request, session: Session = Depends(get_session)):
    """Render the general statistics overview page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/stats'})}", status_code=303)
    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    return render_template(
        request,
        "stats_overview.html",
        is_authenticated=True,
        current_user=current_user,
        stats=_build_stats(session, current_user),
    )


@app.get("/stats/physical")
async def get_stats_physical(request: Request, session: Session = Depends(get_session)):
    """Render physical stats page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/stats/physical'})}", status_code=303)
    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    return render_template(
        request,
        "stats_physical.html",
        is_authenticated=True,
        current_user=current_user,
        stats=_build_stats(session, current_user),
    )


@app.get("/stats/medical")
async def get_stats_medical(request: Request, session: Session = Depends(get_session)):
    """Render medical stats page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/stats/medical'})}", status_code=303)
    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    return render_template(
        request,
        "stats_medical.html",
        is_authenticated=True,
        current_user=current_user,
        stats=_build_stats(session, current_user),
    )


@app.get("/stats/educational")
async def get_stats_educational(request: Request, session: Session = Depends(get_session)):
    """Render educational stats page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/stats/educational'})}", status_code=303)
    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    return render_template(
        request,
        "stats_educational.html",
        is_authenticated=True,
        current_user=current_user,
        stats=_build_stats(session, current_user),
    )


@app.get("/analyzer/physical")
async def get_physical_test(request: Request, session: Session = Depends(get_session)):
    """Render the physical analyzer input page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    return render_template(
        request,
        "physical.html",
        is_authenticated=True,
        current_user=current_user,
        data=analyzer_data,
    )


@app.post("/analyzer/physical")
async def post_physical_test(request: Request, session: Session = Depends(get_session)):
    """Save physical analyzer form data."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    form = await request.form()
    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    if not analyzer_data:
        analyzer_data = AnalyzerData(user_id=current_user.id)

    analyzer_data.running_time = safe_float(form.get("running_time"))
    analyzer_data.pushups = safe_int(form.get("pushups"))
    analyzer_data.situps = safe_int(form.get("situps"))
    analyzer_data.chinups = safe_int(form.get("chinups"))
    analyzer_data.updated_at = datetime.now(timezone.utc)

    session.add(analyzer_data)
    session.commit()
    session.refresh(analyzer_data)

    if analyzer_data.is_complete:
        return RedirectResponse(url="/analyzer/prepare", status_code=303)
    return RedirectResponse(url="/analyzer", status_code=303)


@app.get("/analyzer/medical")
async def get_medical_test(request: Request, session: Session = Depends(get_session)):
    """Render the medical analyzer input page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    return render_template(
        request,
        "medical.html",
        is_authenticated=True,
        current_user=current_user,
        data=analyzer_data,
    )


@app.post("/analyzer/medical")
async def post_medical_test(request: Request, session: Session = Depends(get_session)):
    """Save medical analyzer form data."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    form = await request.form()
    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    if not analyzer_data:
        analyzer_data = AnalyzerData(user_id=current_user.id)

    analyzer_data.height = safe_float(form.get("height"))
    analyzer_data.weight = safe_float(form.get("weight"))
    analyzer_data.chest = safe_float(form.get("chest"))
    analyzer_data.eyesight_left = form.get("eyesight_left")
    analyzer_data.eyesight_right = form.get("eyesight_right")
    analyzer_data.is_color_blind = form.get("is_color_blind") == "on"
    analyzer_data.has_flat_feet = form.get("has_flat_feet") == "on"
    analyzer_data.has_knee_knocking = form.get("has_knee_knocking") == "on"
    analyzer_data.medical_notes = form.get("medical_notes")
    analyzer_data.updated_at = datetime.now(timezone.utc)

    session.add(analyzer_data)
    session.commit()
    session.refresh(analyzer_data)

    if analyzer_data.is_complete:
        return RedirectResponse(url="/analyzer/prepare", status_code=303)
    return RedirectResponse(url="/analyzer", status_code=303)


@app.get("/analyzer/academic")
async def get_academic_test(request: Request, session: Session = Depends(get_session)):
    """Render the academic analyzer input page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    return render_template(
        request,
        "academic.html",
        is_authenticated=True,
        current_user=current_user,
        data=analyzer_data,
    )


@app.post("/analyzer/academic")
async def post_academic_test(request: Request, session: Session = Depends(get_session)):
    """Save academic analyzer form data."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url="/login", status_code=303)

    form = await request.form()
    analyzer_data = session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first()
    if not analyzer_data:
        analyzer_data = AnalyzerData(user_id=current_user.id)

    analyzer_data.matric_percentage = safe_float(form.get("matric_percentage"))
    analyzer_data.fsc_percentage = safe_float(form.get("fsc_percentage"))
    analyzer_data.preferred_course = str(form.get("preferred_course") or "").strip() or None
    analyzer_data.updated_at = datetime.now(timezone.utc)

    session.add(analyzer_data)
    session.commit()
    session.refresh(analyzer_data)

    if analyzer_data.is_complete:
        return RedirectResponse(url="/analyzer/prepare", status_code=303)
    return RedirectResponse(url="/analyzer", status_code=303)


@app.get("/profile")
async def get_profile(request: Request, session: Session = Depends(get_session)):
    """Render user profile page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/profile'})}", status_code=303)

    return render_template(
        request,
        "profile.html",
        is_authenticated=True,
        current_user=current_user,
        analyzer_data=session.exec(select(AnalyzerData).where(AnalyzerData.user_id == current_user.id)).first(),
        stats=_build_stats(session, current_user),
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.post("/profile")
async def post_profile(request: Request, session: Session = Depends(get_session)):
    """Update user profile information."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/profile'})}", status_code=303)

    form = await request.form()
    firstname = form.get("firstname")
    lastname = form.get("lastname")
    email = form.get("email")
    password = form.get("password")
    confirm_password = form.get("confirm_password")

    if not firstname or not lastname or not email:
        return RedirectResponse(url=f"/profile?{urlencode({'error': 'Please provide first name, last name, and email.'})}", status_code=303)

    if password and password.strip() and password.strip() != (confirm_password or "").strip():
        return RedirectResponse(url=f"/profile?{urlencode({'error': 'Password and confirmation do not match.'})}", status_code=303)

    if email != current_user.email and session.exec(select(User).where(User.email == email)).first():
        return RedirectResponse(url=f"/profile?{urlencode({'error': 'This email is already registered to another account.'})}", status_code=303)

    current_user.firstname = firstname.strip()
    current_user.lastname = lastname.strip()
    current_user.email = email.strip()
    if password and password.strip():
        current_user.hashed_password = auth.get_password_hash(password.strip())

    session.add(current_user)
    session.commit()
    return RedirectResponse(url=f"/profile?{urlencode({'success': 'Profile updated successfully.'})}", status_code=303)


@app.get("/feedback")
async def feedback_page(request: Request, session: Session = Depends(get_session)):
    """Render the feedback page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/feedback'})}", status_code=303)

    return render_template(
        request,
        "feedback.html",
        is_authenticated=True,
        current_user=current_user,
        user_email=current_user.email,
        user_username=current_user.username,
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.post("/feedback")
async def submit_feedback(request: Request, session: Session = Depends(get_session)):
    """Handle feedback form submission."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/feedback'})}", status_code=303)

    form = await request.form()
    rating = safe_int(form.get("rating")) or 0
    comment = form.get("comment")

    if rating < 1 or rating > 5:
        return RedirectResponse(url=f"/feedback?{urlencode({'error': 'Rating must be between 1 and 5'})}", status_code=303)

    existing_feedback = session.exec(select(Feedback).where(Feedback.email == current_user.email)).first()
    if existing_feedback:
        existing_feedback.rating = rating
        existing_feedback.comment = comment
        existing_feedback.created_at = datetime.now(timezone.utc)
        session.add(existing_feedback)
    else:
        session.add(Feedback(email=current_user.email, rating=rating, comment=comment))

    session.commit()
    return RedirectResponse(url=f"/feedback?{urlencode({'success': 'Feedback submitted successfully!'})}", status_code=303)


@app.get("/preperation_plan")
async def preparation_plan(request: Request, session: Session = Depends(get_session)):
    """Render the personalized preparation plan page."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/preperation_plan'})}", status_code=303)
    if not _user_has_analyzer_data(session, current_user):
        return RedirectResponse(url=f"/analyzer?{urlencode({'error': 'Complete your analyzer data first to access stats and planner.'})}", status_code=303)

    stats = _build_stats(session, current_user)
    return render_template(
        request,
        "preperation_plan.html",
        is_authenticated=True,
        current_user=current_user,
        stats=stats,
        plan=_generate_7_week_plan(stats),
    )


@app.get("/history")
async def get_history(request: Request, session: Session = Depends(get_session)):
    """Render legacy history page (public — no account required)."""
    return render_template(request, "legacy.html", **page_auth_context(request, session))


@app.get("/update")
async def get_update(request: Request, session: Session = Depends(get_session)):
    """Render updates & opportunities page (public — no account required)."""
    return render_template(request, "update.html", **page_auth_context(request, session))


@app.get("/payment")
async def payment_page(request: Request, session: Session = Depends(get_session), module: str | None = None):
    """Render manual payment instructions and receipt submission form."""
    current_user, redirect_response = require_user(request, session, next_page="/payment")
    if redirect_response:
        return redirect_response

    module_id = module or "premium_course"
    pending = _user_pending_payment(session, current_user.id)

    return render_template(
        request,
        "payment.html",
        **page_auth_context(request, session),
        amount_display=PREMIUM_PRICE_PKR,
        module_id=module_id,
        module_name=_module_name(module_id),
        payment_accounts=PAYMENT_ACCOUNTS,
        pending_submission=pending,
        has_premium=current_user.premium_access,
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.post("/payment")
async def submit_payment(request: Request, session: Session = Depends(get_session)):
    """Save a manual payment receipt for admin approval."""
    current_user, redirect_response = require_user(request, session, next_page="/payment")
    if redirect_response:
        return redirect_response

    if current_user.premium_access:
        return RedirectResponse(url="/premiumcourse", status_code=303)

    if _user_pending_payment(session, current_user.id):
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'You already have a payment under review. Please wait for admin approval.'})}",
            status_code=303,
        )

    form = await request.form()
    module_id = str(form.get("module") or "premium_course")
    account_id = str(form.get("payment_account") or "").strip()
    transaction_id = str(form.get("transaction_id") or "").strip()
    sender_mobile = str(form.get("sender_mobile") or "").strip()
    sender_name = str(form.get("sender_name") or "").strip()

    account = _payment_account(account_id)
    if not account:
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'Please select which account you paid to.'})}",
            status_code=303,
        )
    if not transaction_id or len(transaction_id) < 4:
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'Please enter a valid transaction ID from your payment app.'})}",
            status_code=303,
        )

    existing_txn = session.exec(
        select(PaymentSubmission).where(PaymentSubmission.transaction_id == transaction_id)
    ).first()
    if existing_txn:
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'This transaction ID was already submitted. Contact support if this is a mistake.'})}",
            status_code=303,
        )

    receipt_path = None
    upload = form.get("receipt")
    if upload is not None and getattr(upload, "filename", None):
        filename = str(upload.filename)
        extension = Path(filename).suffix.lower()
        if extension not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"}:
            return RedirectResponse(url=f"/payment?{urlencode({'error': 'Only PNG, JPG, GIF, WEBP, or PDF receipts are accepted.'})}", status_code=303)
        content = await upload.read(5 * 1024 * 1024 + 1)
        if len(content) > 5 * 1024 * 1024:
            return RedirectResponse(url=f"/payment?{urlencode({'error': 'Receipt must be 5 MB or smaller.'})}", status_code=303)
        valid_signature = (
            (extension == ".pdf" and content.startswith(b"%PDF-"))
            or (extension in {".jpg", ".jpeg"} and content.startswith(b"\xff\xd8\xff"))
            or (extension == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
            or (extension == ".gif" and content.startswith((b"GIF87a", b"GIF89a")))
            or (extension == ".webp" and content.startswith(b"RIFF") and content[8:12] == b"WEBP")
        )
        if not valid_signature:
            return RedirectResponse(url=f"/payment?{urlencode({'error': 'The uploaded file does not match its extension.'})}", status_code=303)
        receipt_dir = STATIC_DIR / "payment_receipts"
        receipt_dir.mkdir(parents=True, exist_ok=True)
        saved_filename = f"{uuid4().hex}{extension}"
        absolute_path = receipt_dir / saved_filename
        absolute_path.write_bytes(content)
        receipt_path = f"/static/payment_receipts/{saved_filename}"
    else:
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'Please upload your payment screenshot or receipt.'})}",
            status_code=303,
        )

    submission = PaymentSubmission(
        user_id=current_user.id,
        module_id=module_id,
        module_name=_module_name(module_id),
        amount_pkr=str(PREMIUM_PRICE_PKR),
        payment_method=account["method"],
        account_holder=account["holder"],
        account_number=account["number"],
        sender_name=sender_name or f"{current_user.firstname} {current_user.lastname}",
        sender_mobile=sender_mobile or None,
        transaction_id=transaction_id,
        receipt_path=receipt_path,
        status="pending",
    )
    session.add(submission)
    session.commit()

    return RedirectResponse(
        url=f"/payment?{urlencode({'success': 'Receipt submitted! Our team will verify your payment and activate premium access within 24 hours.'})}",
        status_code=303,
    )


@app.get("/payment/callback")
async def payment_callback(request: Request, session: Session = Depends(get_session)):
    """Legacy JazzCash callback — redirect to manual payment page."""
    return RedirectResponse(url="/payment", status_code=303)


@app.get("/premiumcourse")
async def premium_course(request: Request, session: Session = Depends(get_session)):
    """Render premium course content for approved premium users."""
    current_user, redirect_response = require_user(request, session, next_page="/premiumcourse")
    if redirect_response:
        return redirect_response

    if not current_user.premium_access:
        pending = _user_pending_payment(session, current_user.id)
        if pending:
            return RedirectResponse(
                url=f"/payment?{urlencode({'success': 'Your payment is pending admin approval. You will get access once verified.'})}",
                status_code=303,
            )
        return RedirectResponse(
            url=f"/payment?{urlencode({'error': 'Submit your payment receipt to unlock the premium course.'})}",
            status_code=303,
        )

    return render_template(
        request,
        "premiumcourse.html",
        is_authenticated=True,
        current_user=current_user,
        success_message=request.query_params.get("success"),
    )

# --- Admin pages and API ---

@app.get("/admin")
async def admin_panel(request: Request, session: Session = Depends(get_session)):
    """Render the admin panel with user and quiz management."""
    current_user = get_current_user(request, session)
    if not current_user:
        return RedirectResponse(url=f"/login?{urlencode({'next': '/admin'})}", status_code=303)

    edit_question_id = request.query_params.get("edit_question_id")

    if not _require_admin_user_email(request, session):
        return RedirectResponse(url="/about-team", status_code=303)

    questions = session.exec(select(QuizQuestion)).all()
    users = session.exec(select(User)).all()
    feedbacks = session.exec(select(Feedback).order_by(Feedback.created_at.desc())).all()
    quiz_attempt_count = len(session.exec(select(QuizAttempt)).all())
    analyzer_count = len(session.exec(select(AnalyzerData)).all())
    category_counts = Counter((q.category or "verbal").lower() for q in questions)
    premium_count = sum(1 for u in users if u.premium_access)
    payment_submissions = session.exec(
        select(PaymentSubmission).order_by(PaymentSubmission.submitted_at.desc())
    ).all()
    user_by_id = {u.id: u for u in users}
    payment_rows = [
        {"payment": p, "user": user_by_id.get(p.user_id)}
        for p in payment_submissions
    ]
    pending_payment_count = sum(1 for p in payment_submissions if p.status == "pending")

    edit_question = None
    if edit_question_id:
        try:
            edit_question = session.get(QuizQuestion, int(edit_question_id))
        except Exception:
            edit_question = None

    section = request.query_params.get("section", "overview")
    if section not in {"overview", "users", "quiz", "feedback", "payments"}:
        section = "overview"
    if edit_question:
        section = "quiz"

    return render_template(
        request,
        "admin.html",
        is_authenticated=True,
        current_user=current_user,
        admin_user=current_user,
        users=users,
        questions=questions,
        feedbacks=feedbacks,
        edit_question=edit_question,
        payment_rows=payment_rows,
        active_section=section,
        stats={
            "users": len(users),
            "questions": len(questions),
            "verbal": category_counts.get("verbal", 0),
            "nonverbal": category_counts.get("nonverbal", 0),
            "academic": category_counts.get("academic", 0),
            "premium": premium_count,
            "feedbacks": len(feedbacks),
            "quiz_attempts": quiz_attempt_count or 0,
            "analyzer_profiles": analyzer_count or 0,
            "pending_payments": pending_payment_count,
        },
        error_message=request.query_params.get("error"),
        success_message=request.query_params.get("success"),
    )


@app.post("/admin/delete-user")
async def delete_user_form(request: Request, session: Session = Depends(get_session)):
    """Delete a user from admin panel."""
    form = await request.form()
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    username = form.get("username")
    if not username or auth.decode_username_from_access_cookie(request) == username:
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Invalid user selection'})}", status_code=303)

    user_to_delete = session.exec(select(User).where(User.username == username)).first()
    if not user_to_delete:
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'User not found'})}", status_code=303)

    session.delete(user_to_delete)
    session.commit()
    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'users', 'success': 'User deleted successfully'})}",
        status_code=303,
    )


@app.post("/admin/toggle-premium")
async def admin_toggle_premium(request: Request, session: Session = Depends(get_session)):
    """Grant or revoke premium course access for a user."""
    form = await request.form()
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    username = form.get("username")
    if not username:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'users', 'error': 'Invalid user selection'})}",
            status_code=303,
        )

    target = session.exec(select(User).where(User.username == username)).first()
    if not target:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'users', 'error': 'User not found'})}",
            status_code=303,
        )

    target.premium_access = not target.premium_access
    target.premium_activated_at = datetime.now(timezone.utc) if target.premium_access else None
    session.add(target)
    session.commit()

    status = "granted" if target.premium_access else "revoked"
    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'users', 'success': f'Premium access {status} for {target.username}'})}",
        status_code=303,
    )


@app.post("/admin/approve-payment")
async def admin_approve_payment(request: Request, session: Session = Depends(get_session)):
    """Approve a manual payment and grant premium access."""
    form = await request.form()
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    payment_id = safe_int(form.get("payment_id"))
    if not payment_id:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'payments', 'error': 'Invalid payment selection'})}",
            status_code=303,
        )

    submission = session.get(PaymentSubmission, payment_id)
    if not submission:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'payments', 'error': 'Payment submission not found'})}",
            status_code=303,
        )

    user = session.get(User, submission.user_id)
    if not user:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'payments', 'error': 'User not found for this payment'})}",
            status_code=303,
        )

    submission.status = "approved"
    submission.reviewed_at = datetime.now(timezone.utc)
    user.premium_access = True
    user.premium_activated_at = datetime.now(timezone.utc)
    session.add(submission)
    session.add(user)
    session.commit()

    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'payments', 'success': f'Payment approved — premium granted to {user.username}'})}",
        status_code=303,
    )


@app.post("/admin/reject-payment")
async def admin_reject_payment(request: Request, session: Session = Depends(get_session)):
    """Reject a manual payment submission."""
    form = await request.form()
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    payment_id = safe_int(form.get("payment_id"))
    if not payment_id:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'payments', 'error': 'Invalid payment selection'})}",
            status_code=303,
        )

    submission = session.get(PaymentSubmission, payment_id)
    if not submission:
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'payments', 'error': 'Payment submission not found'})}",
            status_code=303,
        )

    submission.status = "rejected"
    submission.reviewed_at = datetime.now(timezone.utc)
    note = str(form.get("admin_note") or "").strip()
    if note:
        submission.admin_note = note
    session.add(submission)
    session.commit()

    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'payments', 'success': 'Payment rejected. User can submit again with correct details.'})}",
        status_code=303,
    )


@app.post("/admin/delete-question")
async def delete_question_form(request: Request, session: Session = Depends(get_session)):
    """Delete a quiz question from admin panel."""
    form = await request.form()
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    question_id = safe_int(form.get("question_id"))
    if not question_id:
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Invalid question id'})}", status_code=303)

    question = session.get(QuizQuestion, question_id)
    if not question:
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Quiz question not found'})}", status_code=303)

    if question.image_path:
        rel = question.image_path
        if rel.startswith("/static/"):
            rel = rel[len("/static/") :]
        abs_path = STATIC_DIR / rel
        if abs_path.exists():
            abs_path.unlink()

    session.delete(question)
    session.commit()
    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'quiz', 'success': 'Quiz question deleted successfully'})}",
        status_code=303,
    )


@app.post("/admin/quiz")
async def create_quiz_question(request: Request, session: Session = Depends(get_session)):
    """Create or update a quiz question as admin."""
    if not _require_admin_user_email(request, session):
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Not authorized'})}", status_code=303)

    form = await request.form()
    question_id = safe_int(form.get("question_id"))
    question_text = str(form.get("question") or "").strip()
    category = str(form.get("category") or "").strip().lower() or "verbal"
    if category not in {"verbal", "nonverbal", "academic"}:
        category = "verbal"

    option_a = str(form.get("option_a") or "").strip()
    option_b = str(form.get("option_b") or "").strip()
    option_c = str(form.get("option_c") or "").strip()
    option_d = str(form.get("option_d") or "").strip()
    correct_option = str(form.get("correct_option") or "").strip().upper()
    if not question_text or not option_a or not option_b or not option_c or not option_d or correct_option not in {"A", "B", "C", "D"}:
        return RedirectResponse(url=f"/admin?{urlencode({'error': 'Please provide question text, all options, and correct answer'})}", status_code=303)

    correct_answer = {"A": option_a, "B": option_b, "C": option_c, "D": option_d}[correct_option]

    image_path = None
    upload = form.get("quiz_image")
    if upload is not None and getattr(upload, "filename", None):
        filename = str(upload.filename)
        extension = Path(filename).suffix.lower()
        if extension not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
            extension = ".jpg"
        quiz_dir = STATIC_DIR / "quiz_images"
        quiz_dir.mkdir(parents=True, exist_ok=True)
        saved_filename = f"{uuid4().hex}{extension}"
        absolute_path = quiz_dir / saved_filename
        absolute_path.write_bytes(await upload.read())
        image_path = f"/static/quiz_images/{saved_filename}"

    if question_id:
        existing = session.get(QuizQuestion, question_id)
        if not existing:
            return RedirectResponse(url=f"/admin?{urlencode({'error': 'Quiz question not found'})}", status_code=303)
        existing.category = category
        existing.question = question_text
        existing.option_a = option_a
        existing.option_b = option_b
        existing.option_c = option_c
        existing.option_d = option_d
        existing.correct_option = correct_option
        existing.correct_answer = correct_answer
        if image_path:
            existing.image_path = image_path
        session.add(existing)
        session.commit()
        return RedirectResponse(
            url=f"/admin?{urlencode({'section': 'quiz', 'success': 'Quiz question updated successfully.'})}",
            status_code=303,
        )

    quiz_question = QuizQuestion(
        category=category,
        image_path=image_path,
        question=question_text,
        option_a=option_a,
        option_b=option_b,
        option_c=option_c,
        option_d=option_d,
        correct_option=correct_option,
        correct_answer=correct_answer,
    )
    session.add(quiz_question)
    session.commit()
    return RedirectResponse(
        url=f"/admin?{urlencode({'section': 'quiz', 'success': 'Quiz question saved successfully.'})}",
        status_code=303,
    )


@app.get("/about-team")
async def about_team(request: Request):
    """Animated team/about page shown when admin email is not authorized."""
    return render_template(request, "about_team.html")

@app.get("/leaderboard")
async def get_leaderboard(request: Request, session: Session = Depends(get_session)):
    """Render the leaderboard page (public; personal rank shown only when logged in)."""
    auth_ctx = page_auth_context(request, session)
    current_user = auth_ctx["current_user"]
    entries = _compute_leaderboard(session)
    top3 = entries[:3]
    user_entry = (
        next((entry for entry in entries if entry["user_id"] == current_user.id), None)
        if current_user
        else None
    )

    return render_template(
        request,
        "leaderboard.html",
        entries=entries,
        top3=top3,
        user_entry=user_entry,
        labels=json.dumps([f"{entry['firstname']} {entry['lastname']}" for entry in top3]),
        overall_scores=json.dumps([entry['overall_score'] for entry in top3]),
        quiz_scores=json.dumps([entry['quiz_score'] for entry in top3]),
        academic_scores=json.dumps([entry['academic_score'] for entry in top3]),
        physical_scores=json.dumps([entry['physical_score'] for entry in top3]),
        medical_scores=json.dumps([entry['medical_score'] for entry in top3]),
        **auth_ctx,
    )


@app.get("/api/leaderboard")
async def api_leaderboard(request: Request, session: Session = Depends(get_session)):
    """Return leaderboard data as JSON (public; user_entry is null for guests)."""
    current_user = get_current_user(request, session)
    entries = _compute_leaderboard(session)
    top3 = entries[:3]
    user_entry = (
        next((entry for entry in entries if entry["user_id"] == current_user.id), None)
        if current_user
        else None
    )
    return JSONResponse({
        "entries": entries,
        "top3": top3,
        "user_entry": user_entry,
        "is_authenticated": current_user is not None,
    })


@app.get("/api/preperation_plan")
async def api_preparation_plan(request: Request, session: Session = Depends(get_session)):
    """Return preparation plan data as JSON."""
    current_user = get_current_user(request, session)
    if not current_user:
        return JSONResponse({"detail": "Authentication required"}, status_code=401)
    if not _user_has_analyzer_data(session, current_user):
        return JSONResponse({"detail": "Analyzer data required for preparation plan"}, status_code=403)

    stats = _build_stats(session, current_user)
    return JSONResponse({"stats": stats, "plan": _generate_7_week_plan(stats)})


@app.post("/api/admin/question/{question_id}")
async def delete_quiz_question(question_id: int, request: Request, session: Session = Depends(get_session)):
    """Delete a quiz question through admin API."""
    if not _require_admin_user_email(request, session):
        return JSONResponse({"error": "Admin authorization required"}, status_code=403)

    question = session.get(QuizQuestion, question_id)
    if not question:
        return JSONResponse({"error": "Quiz question not found"}, status_code=404)

    if question.image_path:
        rel_path = question.image_path
        if rel_path.startswith("/static/"):
            rel_path = rel_path[len("/static/"):]
        abs_path = STATIC_DIR / rel_path
        if abs_path.exists():
            abs_path.unlink()

    session.delete(question)
    session.commit()
    return JSONResponse({"success": True, "message": "Quiz question deleted successfully"})


@app.get("/api/admin/users")
async def get_all_users(request: Request, session: Session = Depends(get_session)):
    """Return all user records for admin API."""
    if not _require_admin_user_email(request, session):
        return JSONResponse({"error": "Admin authorization required"}, status_code=403)

    all_users = session.exec(select(User)).all()
    users_data = [
        {
            "id": user.id,
            "username": user.username,
            "firstname": user.firstname,
            "lastname": user.lastname,
            "email": user.email,
            "cnic": user.cnic,
        }
        for user in all_users
    ]
    return JSONResponse({"users": users_data, "total": len(users_data)})


@app.post("/api/chat")
async def chat_with_gemini(request: Request):
    """Handle chatbot messages by forwarding them to Gemini."""
    try:
        body = await request.json()
        user_message = body.get("message")
        if not user_message:
            return JSONResponse({"error": "No message provided"}, status_code=400)

        system_instruction = (
            "You are the Junoon E Sarhad Assistant, an expert in Pakistan Army induction and ISSB preparation. "
            "Answer professionally and concisely in max 3 sentences. "
            "Discuss only ISSB-related topics. If asked unrelated questions, redirect back to preparation guidance."
        )
        models_to_try = ["gemini-2.0-flash", "gemini-2.5-flash", "gemini-1.5-flash"]

        if not client:
            return JSONResponse({"error": "Google GenAI SDK is not installed. Chat capability is disabled."}, status_code=503)

        response = None
        last_error = ""
        for model_name in models_to_try:
            try:
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=(
                        f"Context: {system_instruction}\n\n"
                        f"User Question: {user_message}"
                    ),
                )
                if response:
                    break
            except Exception as exc:
                last_error = str(exc)

        if not response:
            raise Exception(f"All models failed. Last error: {last_error}")

        text = getattr(response, "text", None) or "I cannot answer that query due to safety guidelines."
        return {"response": text}
    except Exception as exc:
        error_msg = str(exc)
        if "404" in error_msg:
            return JSONResponse({"error": "Model not found or API key access issue."}, status_code=500)
        if "403" in error_msg:
            return JSONResponse({"error": "Permission denied. Check your API key."}, status_code=403)
        return JSONResponse({"error": "Gemini AI connection failed. Check your API key and internet."}, status_code=500)


@app.get("/quiz")
async def quiz_page(request: Request, session: Session = Depends(get_session)):
    """Render the quiz landing page."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response
    return _render_quiz_page(
        request,
        session,
        mode="start",
        flash_message=None,
        flash_type="success",
    )


@app.post("/quiz/start")
async def quiz_start(request: Request, session: Session = Depends(get_session)):
    """Start a new quiz attempt."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response

    usage = _quiz_usage(session, current_user)
    if not usage["can_start"]:
        if usage["weekly_attempts"] >= FREE_QUIZ_WEEKLY_LIMIT:
            message = "Free users can take up to 3 quizzes every 7 days. Premium access removes this limit."
        else:
            message = "You have reached the free limit of 10 total quizzes. Premium access gives unlimited quizzes."
        return _render_quiz_page(request, session, mode="start", flash_message=message, flash_type="error")

    form = await request.form()
    cnic = parse_cnic(str(current_user.cnic)) if current_user.cnic else parse_cnic(form.get("cnic"))
    test_id = safe_int(form.get("test_id")) or 1
    quiz_category = _map_test_id_to_category(test_id)

    questions = session.exec(select(QuizQuestion).where(QuizQuestion.category == quiz_category).limit(50)).all()
    if not questions:
        return _render_quiz_page(
            request,
            session,
            mode="start",
            flash_message=f"No questions found for {quiz_category}",
            flash_type="error",
        )

    questions = random.sample(questions, k=min(5, len(questions)))
    question_ids = [question.id for question in questions if question.id is not None]
    attempt = QuizAttempt(
        cnic=cnic or 0,
        test_id=test_id,
        quiz_category=quiz_category,
        duration_seconds=300,
        total_questions=len(questions),
        score=0,
        status="in_progress",
        answers=json.dumps({"_question_ids": question_ids, "_current_index": 0}),
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)

    runtime = _load_attempt_runtime(session, attempt)
    return _render_quiz_page(request, session, mode="run", attempt_id=attempt.id, **runtime)


@app.post("/quiz/answer")
async def quiz_answer(request: Request, session: Session = Depends(get_session)):
    """Record the selected answer during a quiz attempt."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response

    form = await request.form()
    attempt_id = safe_int(form.get("attempt_id"))
    if not attempt_id:
        return _render_quiz_page(request, session, mode="start", flash_message="Invalid quiz attempt", flash_type="error")

    attempt = session.get(QuizAttempt, attempt_id)
    if not attempt or attempt.cnic != current_user.cnic:
        return _render_quiz_page(request, session, mode="start", flash_message="Attempt not found", flash_type="error")

    option_key = form.get("option_key")
    question_id = form.get("question_id")
    if option_key and question_id:
        answers = {}
        if attempt.answers:
            try:
                parsed = json.loads(attempt.answers)
                if isinstance(parsed, dict):
                    answers = parsed
            except Exception:
                answers = {}
        answers[str(question_id)] = str(option_key).upper()
        attempt.answers = json.dumps(answers)
        session.add(attempt)
        session.commit()

    runtime = _load_attempt_runtime(session, attempt)
    return _render_quiz_page(request, session, mode="run", attempt_id=attempt.id, **runtime)


@app.post("/quiz/navigate")
async def quiz_navigate(request: Request, session: Session = Depends(get_session)):
    """Navigate quiz questions and persist current index."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response

    form = await request.form()
    attempt_id = safe_int(form.get("attempt_id"))
    if not attempt_id:
        return _render_quiz_page(request, session, mode="start", flash_message="Invalid quiz attempt", flash_type="error")

    attempt = session.get(QuizAttempt, attempt_id)
    if not attempt or attempt.cnic != current_user.cnic:
        return _render_quiz_page(request, session, mode="start", flash_message="Attempt not found", flash_type="error")

    option_key = form.get("option_key")
    question_id = form.get("question_id")
    direction = str(form.get("direction") or "next").strip().lower()
    if direction not in {"prev", "next"}:
        direction = "next"

    answers = {}
    if attempt.answers:
        try:
            parsed = json.loads(attempt.answers)
            if isinstance(parsed, dict):
                answers = parsed
        except Exception:
            answers = {}

    if option_key and question_id:
        answers[str(question_id)] = str(option_key).upper()

    current_index = safe_int(str(answers.get("_current_index")) or "0") or 0
    questions = _load_attempt_questions(session, attempt)
    if direction == "next":
        current_index = min(current_index + 1, len(questions) - 1)
    else:
        current_index = max(current_index - 1, 0)

    answers["_current_index"] = current_index
    attempt.answers = json.dumps(answers)
    session.add(attempt)
    session.commit()

    runtime = _load_attempt_runtime(session, attempt)
    return _render_quiz_page(request, session, mode="run", attempt_id=attempt.id, **runtime)


@app.post("/quiz/submit")
async def quiz_submit(request: Request, session: Session = Depends(get_session)):
    """Submit quiz attempt and calculate score."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response

    form = await request.form()
    attempt_id = safe_int(form.get("attempt_id"))
    if not attempt_id:
        return _render_quiz_page(request, session, mode="start", flash_message="Invalid quiz attempt", flash_type="error")
        
    attempt = session.get(QuizAttempt, attempt_id)
    if not attempt or attempt.cnic != current_user.cnic:
        return _render_quiz_page(request, session, mode="start", flash_message="Attempt not found", flash_type="error")

    # Capture the last question answer if provided in submit form
    option_key = form.get("option_key")
    question_id = form.get("question_id")
    is_timeout = str(form.get("is_timeout") or "").strip().lower() in {"1", "true", "yes", "on"}
    
    answers = {}
    if attempt.answers:
        try:
            parsed = json.loads(attempt.answers)
            if isinstance(parsed, dict):
                answers = parsed
        except Exception:
            answers = {}

    # Save the last question answer if it was selected
    if option_key and question_id:
        answers[str(question_id)] = str(option_key).upper()
        
    question_ids = [int(k) for k in answers if k.isdigit()]
    questions = _load_attempt_questions(session, attempt) if question_ids else []
    questions = [question for question in questions if str(question.id) in answers]
    
    score = sum(1 for q in questions if answers.get(str(q.id)) == q.correct_option)
    
    # Finalize attempt status
    attempt.score = score
    attempt.status = "completed"
    attempt.answers = json.dumps(answers)
    session.add(attempt)
    session.commit()
    
    ratio = score / (attempt.total_questions or 1)
    total_qs = attempt.total_questions or 0
    score_percent = round(ratio * 100, 1)
    is_passed = ratio >= 0.5
    
   # Compute elapsed time (seconds)
    now = datetime.now(timezone.utc)
    started_at = attempt.started_at
    if started_at and started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    elapsed_seconds = int((now - started_at).total_seconds()) if started_at else None

    return _render_quiz_page(
        request,
        session,
        mode="result",
        attempt_id=attempt.id,
        score=score,
        total=total_qs,
        score_percent=score_percent,
        is_passed=is_passed,
        elapsed_seconds=elapsed_seconds,
        quiz_category=attempt.quiz_category,
        message="Great work — you passed this practice test!" if is_passed else "Keep practicing — review your weak areas and try again.",
    )


@app.get("/robots.txt", response_class=Response)
def get_robots():
    return Response(content=f"User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\nDisallow: /profile\nDisallow: /payment\nSitemap: {PUBLIC_BASE_URL}/sitemap.xml\n", media_type="text/plain")


@app.get("/sitemap.xml", response_class=Response)
def get_sitemap():
    public_paths = ["/", "/about-team", "/leaderboard", "/update", "/history"]
    urls = "\n".join(f"        <url><loc>{PUBLIC_BASE_URL}{path}</loc></url>" for path in public_paths)
    return Response(content=f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}\n</urlset>', media_type="application/xml")

if __name__ == "__main__":
    import sys
    import uvicorn

    port = 8000
    if len(sys.argv) > 2 and sys.argv[1] == "--port":
        try:
            port = int(sys.argv[2])
        except ValueError:
            pass

    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=port,
        reload=True,
        reload_excludes=["**/.venv/**", "**/__pycache__/**", "*.db", "*.db-journal", "*.db-wal"],
    )
