@app.post("/quiz/submit")
async def quiz_submit(request: Request, session: Session = Depends(get_session)):
    """Submit quiz attempt and calculate score."""
    current_user, redirect_response = require_user(request, session, next_page="/quiz")
    if redirect_response:
        return redirect_response

    form = await request.form()
    attempt_id = safe_int(form.get("attempt_id"))
    if not attempt_id:
        return _render_quiz_page(request, session, mode="start", flash_message="Invalid attempt id", flash_type="error")

    attempt = session.get(QuizAttempt, attempt_id)
    if not attempt:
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
                answers = {k: str(v).upper() for k, v in parsed.items() if k != "_current_index"}
        except Exception:
            answers = {}

    # Save the last question answer if it was selected
    if option_key and question_id:
        answers[str(question_id)] = str(option_key).upper()

    question_ids = [int(k) for k in answers if k.isdigit()]
    questions = session.exec(select(QuizQuestion).where(QuizQuestion.id.in_(question_ids))).all() if question_ids else []
    score = sum(1 for q in questions if answers.get(str(q.id)) == q.correct_option)

    elapsed_seconds = None
    if attempt.started_at:
        started_at = attempt.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        elapsed_seconds = int((datetime.now(timezone.utc) - started_at).total_seconds())

    attempt.score = score
    attempt.elapsed_seconds = elapsed_seconds
    attempt.submitted_at = datetime.now(timezone.utc)
    attempt.status = "completed_timeout" if is_timeout else "completed"
    session.add(attempt)
    session.commit()

    total = attempt.total_questions or 0
    ratio = score / total if total else 0
    return _render_quiz_page(
        request,
        session,
        mode="result",
        attempt_id=attempt.id,
        score=score,
        total=total,
        score_percent=round(ratio * 100) if total else 0,
        is_passed=ratio >= 0.5,
        elapsed_seconds=elapsed_seconds,
        quiz_category=attempt.quiz_category,
        message="Great work — you passed this practice test!" if ratio >= 0.5 else "Keep practicing — review your weak areas and try again.",
    )
