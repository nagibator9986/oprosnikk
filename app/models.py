"""Модели базы данных."""
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120))
    email = db.Column(db.String(120))
    role = db.Column(db.String(20), default="user", nullable=False)  # user | admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    submissions = db.relationship(
        "Submission",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="Submission.created_at.desc()",
    )

    # --- Пароли ---
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


class Submission(db.Model):
    """Заполненная анкета пользователя."""

    __tablename__ = "submissions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    answers = db.Column(db.JSON, nullable=False)  # {question_id: value|[values]}
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    analysis = db.relationship(
        "Analysis",
        backref="submission",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Submission #{self.id} user={self.user_id}>"


class Analysis(db.Model):
    """Результат анализа анкеты через Gemini."""

    __tablename__ = "analyses"

    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(
        db.Integer, db.ForeignKey("submissions.id"), nullable=False, index=True
    )
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    status = db.Column(db.String(20), default="success", nullable=False)  # success | error
    result = db.Column(db.JSON)  # структурированный JSON-ответ Gemini
    error_message = db.Column(db.Text)
    model = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def top_direction(self) -> str:
        """Название наиболее подходящего направления (для таблиц/списков)."""
        if self.status == "success" and isinstance(self.result, dict):
            dirs = self.result.get("recommended_directions") or []
            if dirs:
                first = dirs[0]
                if isinstance(first, dict):
                    return first.get("name", "—")
                return str(first)
        return "—"

    def __repr__(self) -> str:
        return f"<Analysis #{self.id} status={self.status}>"
