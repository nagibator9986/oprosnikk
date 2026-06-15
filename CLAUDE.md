# IT Career Navigator — ИИ-навигатор по IT-профессиям

## Описание проекта
Веб-платформа, которая помогает людям, желающим сменить сферу деятельности и перейти
в IT, определить подходящие направления. Пользователь проходит подробный
профессиональный опросник (навыки, опыт, интересы, личность, страхи, условия для
обучения), после чего искусственный интеллект (Google Gemini) анализирует ответы и
выдаёт персональные рекомендации: подходящие IT-профессии с обоснованием, дорожную
карту обучения, проработку страхов и напутствие.

Целевой сценарий: женщина без IT-бэкграунда хочет уйти в IT, но не знает, в какую
сторону. Платформа даёт ей структурированный, обоснованный и поддерживающий ответ.

## Технологический стек
- **Python 3.11+**
- **Flask 3** — веб-фреймворк (паттерн application factory + blueprints)
- **Flask-SQLAlchemy** — ORM
- **SQLite** — база данных (файл `instance/app.db`)
- **Flask-Login** — сессии и аутентификация
- **Flask-WTF (CSRFProtect)** — защита форм от CSRF
- **Werkzeug** — хеширование паролей (PBKDF2)
- **Google Gemini API** — анализ анкеты (через REST, вызовы на `requests`)
- **Tailwind CSS (CDN)** + **Alpine.js (CDN)** — фронтенд без сборки

## Структура проекта
```
ai oprosnik/
├── CLAUDE.md            # Этот файл — документация проекта
├── README.md           # Инструкция по запуску
├── requirements.txt    # Зависимости Python (вкл. gunicorn для прода)
├── Procfile            # Команда запуска (gunicorn) для Railway/Heroku
├── railway.toml        # Конфигурация деплоя Railway (Nixpacks + start command)
├── .python-version     # Версия Python для Nixpacks (3.11)
├── .env.example        # Пример переменных окружения
├── .gitignore
├── config.py           # Конфигурация (env, БД, ключи, engine options)
├── run.py              # Точка входа (python run.py — локально)
├── instance/           # Создаётся автоматически: app.db, secret_key (в .gitignore)
└── app/
    ├── __init__.py     # Фабрика приложения, инициализация расширений, сидирование admin
    ├── models.py       # Модели: User, Submission, Analysis
    ├── questions.py    # Определение анкеты (секции/вопросы) + хелперы
    ├── gemini.py       # Интеграция с Gemini API (промпт, схема ответа, вызов)
    ├── auth.py         # Blueprint: регистрация / вход / выход
    ├── main.py         # Blueprint: лендинг, кабинет, анкета, результаты
    ├── admin.py        # Blueprint: админ-панель
    ├── templates/
    │   ├── base.html
    │   ├── landing.html
    │   ├── dashboard.html
    │   ├── questionnaire.html      # Многошаговый мастер-опросник (Alpine)
    │   ├── result.html
    │   ├── auth/{login,register}.html
    │   ├── admin/{index,submission,user}.html
    │   └── partials/{_analysis,_answers}.html
    └── static/
        └── js/alpine.min.js   # Локальная копия Alpine.js (без зависимости от CDN)
```

## Архитектура БД
- **users** — пользователи: `id, username (unique), password_hash, full_name, email,
  role (user|admin), created_at`
- **submissions** — заполненные анкеты: `id, user_id (FK), answers (JSON), created_at`
  - `answers` хранит словарь `{question_id: значение | [значения]}`
- **analyses** — результаты анализа: `id, submission_id (FK), user_id, status
  (success|error), result (JSON), error_message, model, created_at`
  - `result` — структурированный JSON-ответ Gemini (см. ниже)

Связи: `User 1—N Submission`, `Submission 1—1 Analysis` (каскадное удаление).

## Роли пользователей
- **admin** — видит всех пользователей, все анкеты и все результаты анализа.
- **user** — видит только свои анкеты и результаты, может проходить новые опросники.

Администратор создаётся автоматически при первом запуске
(`ADMIN_USERNAME` / `ADMIN_PASSWORD`, по умолчанию `admin` / `admin123`).

## Поток работы пользователя
1. Регистрация по логину/паролю (или вход).
2. В кабинете — кнопка «Новый опросник».
3. Многошаговый опросник (10 разделов): мастер с прогресс-баром, валидация
   обязательных полей на каждом шаге (клиентская, через `validateStep` + Alpine).
4. По отправке: ответы сохраняются в `submissions`, затем синхронно вызывается
   Gemini; результат сохраняется в `analyses`.
5. Страница результата: портрет, сильные стороны, ранжированные IT-направления
   с процентом соответствия, проработка страхов, дорожная карта, чего избегать,
   напутствие. Ниже — сворачиваемые ответы анкеты.
6. Если ключ API не задан/ошибка — анкета сохранена, доступна кнопка «Повторить анализ».

## Анкета (`app/questions.py`)
Анкета описана декларативно как список секций `SECTIONS`. 10 разделов:
`background, motivation, tech_experience, skills, interests, work_style, cognitive,
fears, practical, open`.

Типы вопросов: `text, textarea, select, radio, checkbox, scale (1–5)`.
Каждый вопрос: `id, label, type, [options], [required], [help], [placeholder],
[min_label], [max_label]`.

Хелперы:
- `iter_questions()` — обход всех вопросов;
- `all_question_ids()` — список id (используется при сборе формы);
- `question_index()` — карта id → вопрос;
- `humanize_answers(answers)` — группировка ответов по секциям для отображения
  и для построения промпта.

**Чтобы изменить анкету** — редактируйте только `SECTIONS`. Сбор ответов, отображение
и промпт автоматически подхватят изменения (ключевое — уникальные `id`).

## Интеграция с Gemini (`app/gemini.py`)
- Прямой вызов REST `v1beta/models/{model}:generateContent` через `requests`
  (устойчивее к смене версий SDK).
- `SYSTEM_INSTRUCTION` задаёт роль карьерного консультанта и принципы анализа.
- `build_prompt(answers)` собирает читабельный текст анкеты по секциям.
- Запрашивается строгий JSON: `responseMimeType=application/json` +
  `responseSchema` (`RESPONSE_SCHEMA`). При ошибке схемы — повтор без неё.
- `analyze(answers)` возвращает `{status, result, error, model}`.

### Структура `result` (JSON от Gemini)
```
overall_summary, personality_profile,
strengths[], growth_areas[],
addressed_fears[{fear, reassurance}],
recommended_directions[{name, match_score(0-100), why_fits, matching_traits[],
    typical_roles[], key_skills_to_learn[], first_steps[], time_to_job_ready,
    salary_outlook, difficulty}],
directions_to_avoid[{name, reason}],
learning_roadmap[{phase, duration, focus, resources[]}],
final_encouragement
```
Шаблоны (`partials/_analysis.html`) используют `r.get(...)`, поэтому отсутствие
любого поля не ломает рендер.

## Маршруты
| Метод | URL | Доступ | Назначение |
|------|-----|--------|------------|
| GET  | `/` | все | Лендинг |
| GET/POST | `/register` | гость | Регистрация |
| GET/POST | `/login` | гость | Вход |
| GET | `/logout` | вход | Выход |
| GET | `/dashboard` | вход | Кабинет, история анализов |
| GET/POST | `/questionnaire` | вход | Опросник и его отправка |
| GET | `/result/<submission_id>` | владелец/admin | Результат анализа |
| POST | `/result/<submission_id>/retry` | владелец/admin | Повторный анализ |
| GET | `/admin/` | admin | Сводка, все анкеты и пользователи |
| GET | `/admin/submission/<id>` | admin | Детали анкеты + анализ |
| GET | `/admin/user/<id>` | admin | Профиль пользователя |

## Конфигурация (`.env`)
```
GEMINI_API_KEY=...          # ключ Google AI Studio (обязателен для анализа)
GEMINI_MODEL=gemini-2.5-flash
SECRET_KEY=...              # сменить в продакшене
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
```
Получить ключ: https://aistudio.google.com/apikey

## Команды
```bash
# Установка зависимостей
python -m pip install -r requirements.txt

# Запуск (http://127.0.0.1:5000)
python run.py

# Учётные данные администратора по умолчанию
# Логин: admin | Пароль: admin123
```

## Развёртывание (Railway)
- Прод-сервер — **gunicorn** (см. `Procfile` и `railway.toml`), запуск:
  `gunicorn run:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --worker-class gthread --timeout 180`.
- Воркеры `gthread` + `--timeout 180`: запрос анализа синхронно ждёт ответа Gemini.
  `GEMINI_TIMEOUT`=120 c — это ОБЩИЙ бюджет на обе попытки (в `analyze()` отслеживается
  через `time.monotonic()`), поэтому суммарное ожидание < 180 c и воркер не убивается.
- Дефолтный админ `admin/admin123`: при не-debug запуске с дефолтным паролем в логах
  выводится предупреждение — для публичного деплоя задайте `ADMIN_PASSWORD`.
- SQLite: на каждом соединении включается WAL + `busy_timeout=30000` (см. `_set_sqlite_pragma`
  в `app/__init__.py`); `_seed_admin` устойчив к гонке первого старта (try/except IntegrityError).
- Сборка через Nixpacks; версия Python зафиксирована в `.python-version` (3.11).
- Обязательные переменные окружения в проде: `GEMINI_API_KEY`, `SECRET_KEY`,
  `COOKIE_SECURE=1`. Порт берётся из `$PORT` (Railway задаёт сам).
- ФС эфемерна: для сохранности БД/ключа смонтировать Volume и задать `DATA_DIR`
  (или Railway сам выставит `RAILWAY_VOLUME_MOUNT_PATH`). `config.py` кладёт
  `app.db` и `secret_key` в `DATA_DIR` (по умолчанию `instance/`).
- `DATABASE_URL` переопределяет строку подключения (можно перейти на Postgres).
- Файлы `.env` и `instance/` — в `.gitignore`, секреты в репозиторий не попадают.

## Правила разработки
- UI и пользовательские тексты — на русском языке.
- Паттерн: application factory (`create_app`) + blueprints; расширения
  инициализируются один раз в `app/__init__.py`.
- Все формы — с CSRF-токеном (`{{ csrf_token() }}`); POST защищён CSRFProtect.
- Пароли — только в виде хешей (Werkzeug PBKDF2); никогда не хранить в открытом виде.
- Доступ к чужим анкетам запрещён (проверка `user_id` / `is_admin`, иначе 403/404).
- SQL — только через ORM SQLAlchemy (параметризовано, защита от инъекций).
- Анкета расширяется через `SECTIONS`, без правок в нескольких местах.
- Вызовы Gemini обёрнуты в обработку ошибок; провал анализа не теряет анкету.
- Фронтенд — без шага сборки: Tailwind и Alpine подключаются по CDN.
