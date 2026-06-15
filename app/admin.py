# -*- coding: utf-8 -*-
"""Админ-панель: просмотр всех пользователей, анкет и анализов."""
from functools import wraps

from flask import Blueprint, abort, render_template
from flask_login import current_user, login_required

from app import db
from app.models import Analysis, Submission, User
from app.questions import humanize_answers

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


@admin_bp.route("/")
@admin_required
def index():
    users = User.query.order_by(User.created_at.desc()).all()
    submissions = (
        Submission.query.order_by(Submission.created_at.desc()).all()
    )
    stats = {
        "users": User.query.count(),
        "submissions": Submission.query.count(),
        "analyses_ok": Analysis.query.filter_by(status="success").count(),
        "analyses_err": Analysis.query.filter_by(status="error").count(),
    }
    return render_template(
        "admin/index.html",
        users=users,
        submissions=submissions,
        stats=stats,
    )


@admin_bp.route("/submission/<int:submission_id>")
@admin_required
def submission_detail(submission_id):
    submission = db.session.get(Submission, submission_id)
    if submission is None:
        abort(404)
    return render_template(
        "admin/submission.html",
        submission=submission,
        analysis=submission.analysis,
        answers_grouped=humanize_answers(submission.answers),
    )


@admin_bp.route("/user/<int:user_id>")
@admin_required
def user_detail(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return render_template("admin/user.html", profile=user)
