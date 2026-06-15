# -*- coding: utf-8 -*-
"""Аутентификация: регистрация, вход, выход."""
from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app import db
from app.models import User

auth_bp = Blueprint("auth", __name__)


def _is_safe_next(target: str) -> bool:
    """Разрешаем только внутренний относительный путь (защита от open redirect)."""
    if not target:
        return False
    parts = urlsplit(target)
    # Без схемы и хоста, начинается с одиночного '/' (не '//' и не '/\').
    return (
        not parts.scheme
        and not parts.netloc
        and target.startswith("/")
        and not target.startswith("//")
        and not target.startswith("/\\")
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip()
        password = request.form.get("password") or ""
        password2 = request.form.get("password2") or ""

        errors = []
        if len(username) < 3:
            errors.append("Логин должен быть не короче 3 символов.")
        if not full_name:
            errors.append("Укажите ваше имя.")
        if len(password) < 6:
            errors.append("Пароль должен быть не короче 6 символов.")
        if password != password2:
            errors.append("Пароли не совпадают.")
        if User.query.filter_by(username=username).first():
            errors.append("Пользователь с таким логином уже существует.")

        if errors:
            for message in errors:
                flash(message, "error")
            return render_template(
                "auth/register.html",
                username=username,
                full_name=full_name,
                email=email,
            )

        user = User(username=username, full_name=full_name, email=email, role="user")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash("Добро пожаловать! Аккаунт создан.", "success")
        return redirect(url_for("main.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        user = User.query.filter_by(username=username).first()
        if user is None or not user.check_password(password):
            flash("Неверный логин или пароль.", "error")
            return render_template("auth/login.html", username=username)

        login_user(user, remember=bool(request.form.get("remember")))
        flash(f"С возвращением, {user.full_name or user.username}!", "success")

        next_url = request.args.get("next")
        if _is_safe_next(next_url):
            return redirect(next_url)
        if user.is_admin:
            return redirect(url_for("admin.index"))
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html")


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Вы вышли из аккаунта.", "info")
    return redirect(url_for("main.index"))
