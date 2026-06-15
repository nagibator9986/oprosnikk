# -*- coding: utf-8 -*-
"""Основные маршруты: лендинг, кабинет, анкета, результаты."""
from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app import db
from app.gemini import analyze
from app.models import Analysis, Submission
from app.questions import SECTIONS, all_question_ids, humanize_answers

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    return render_template("landing.html")


@main_bp.route("/dashboard")
@login_required
def dashboard():
    submissions = current_user.submissions  # уже отсортированы по дате (desc)
    return render_template("dashboard.html", submissions=submissions)


@main_bp.route("/questionnaire", methods=["GET", "POST"])
@login_required
def questionnaire():
    if request.method == "POST":
        answers = {}
        for question_id in all_question_ids():
            # checkbox -> список значений, остальное -> строка
            values = request.form.getlist(question_id)
            if not values:
                continue
            if len(values) == 1:
                value = values[0].strip()
                if value:
                    answers[question_id] = value
            else:
                answers[question_id] = [v.strip() for v in values if v.strip()]

        if not answers:
            flash("Пожалуйста, заполните хотя бы часть анкеты.", "error")
            return render_template("questionnaire.html", sections=SECTIONS)

        # Сохраняем анкету
        submission = Submission(user_id=current_user.id, answers=answers)
        db.session.add(submission)
        db.session.commit()

        # Запускаем анализ Gemini
        outcome = analyze(answers)
        analysis = Analysis(
            submission_id=submission.id,
            user_id=current_user.id,
            status=outcome["status"],
            result=outcome.get("result"),
            error_message=outcome.get("error"),
            model=outcome.get("model"),
        )
        db.session.add(analysis)
        db.session.commit()

        return redirect(url_for("main.result", submission_id=submission.id))

    return render_template("questionnaire.html", sections=SECTIONS)


@main_bp.route("/result/<int:submission_id>")
@login_required
def result(submission_id):
    submission = db.session.get(Submission, submission_id)
    if submission is None:
        abort(404)
    # Доступ: владелец или администратор
    if submission.user_id != current_user.id and not current_user.is_admin:
        abort(403)

    return render_template(
        "result.html",
        submission=submission,
        analysis=submission.analysis,
        answers_grouped=humanize_answers(submission.answers),
    )


@main_bp.route("/result/<int:submission_id>/retry", methods=["POST"])
@login_required
def retry_analysis(submission_id):
    submission = db.session.get(Submission, submission_id)
    if submission is None:
        abort(404)
    if submission.user_id != current_user.id and not current_user.is_admin:
        abort(403)

    outcome = analyze(submission.answers)
    if submission.analysis is None:
        analysis = Analysis(submission_id=submission.id, user_id=submission.user_id)
        db.session.add(analysis)
    else:
        analysis = submission.analysis

    analysis.status = outcome["status"]
    analysis.result = outcome.get("result")
    analysis.error_message = outcome.get("error")
    analysis.model = outcome.get("model")
    db.session.commit()

    if outcome["status"] == "success":
        flash("Анализ успешно обновлён.", "success")
    else:
        flash("Анализ снова не удался. Проверьте ключ API.", "error")
    return redirect(url_for("main.result", submission_id=submission.id))
