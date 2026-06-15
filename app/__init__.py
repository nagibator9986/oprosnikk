"""
Фабрика приложения IT Career Navigator.

Использует паттерн application factory + blueprints:
- db          — SQLAlchemy
- login_manager — Flask-Login
- csrf        — защита форм от CSRF
"""
import os
import sqlite3
from datetime import datetime

from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """WAL + busy_timeout для каждого SQLite-соединения (для прочих СУБД — пропуск)."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=30000")
        cursor.close()


def create_app(config_class=None):
    app = Flask(__name__)

    if config_class is None:
        from config import Config

        config_class = Config
    app.config.from_object(config_class)

    # Каталог instance/ для файла БД
    from config import INSTANCE_DIR

    os.makedirs(INSTANCE_DIR, exist_ok=True)

    # Инициализация расширений
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Пожалуйста, войдите, чтобы продолжить."
    login_manager.login_message_category = "warning"

    from app.models import User  # noqa: WPS433 (импорт внутри функции — избегаем циклов)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # Регистрация blueprints
    from app.auth import auth_bp
    from app.main import main_bp
    from app.admin import admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)

    # Общие переменные для шаблонов
    @app.context_processor
    def inject_globals():
        return {
            "current_year": datetime.utcnow().year,
            "app_name": "IT Career Navigator",
        }

    # Создание таблиц и сидирование администратора
    with app.app_context():
        db.create_all()
        _seed_admin(app)

    return app


def _seed_admin(app):
    """Создаёт администратора по умолчанию, если его ещё нет."""
    from sqlalchemy.exc import IntegrityError

    from app.models import User

    username = app.config["ADMIN_USERNAME"]
    password = app.config["ADMIN_PASSWORD"]

    if User.query.filter_by(username=username).first() is not None:
        return

    admin = User(
        username=username,
        full_name=app.config["ADMIN_FULL_NAME"],
        role="admin",
    )
    admin.set_password(password)
    db.session.add(admin)
    try:
        db.session.commit()
    except IntegrityError:
        # Другой воркер gunicorn уже создал админа на первом старте — это нормально.
        db.session.rollback()
        return

    app.logger.info("Создан администратор: %s", username)

    # Предупреждение: дефолтный пароль на публичном (не-debug) деплое — риск.
    if password == "admin123" and os.environ.get("FLASK_DEBUG") != "1":
        app.logger.warning(
            "ВНИМАНИЕ: администратор использует пароль по умолчанию 'admin123'. "
            "Для публичного развёртывания задайте переменную ADMIN_PASSWORD."
        )
