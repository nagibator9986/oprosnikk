# -*- coding: utf-8 -*-
"""
Интеграция с Google Gemini API.

Используется прямой вызов REST API через requests — это устойчивее к смене
версий SDK. Запрашивается строго структурированный JSON-ответ (responseSchema +
responseMimeType=application/json) с откатом без схемы при ошибке валидации.
"""
import json
import time

import requests
from flask import current_app

from app.questions import humanize_answers

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Схема ответа (подмножество OpenAPI, как требует Gemini). Типы — в верхнем регистре.
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "overall_summary": {"type": "STRING"},
        "personality_profile": {"type": "STRING"},
        "strengths": {"type": "ARRAY", "items": {"type": "STRING"}},
        "growth_areas": {"type": "ARRAY", "items": {"type": "STRING"}},
        "addressed_fears": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "fear": {"type": "STRING"},
                    "reassurance": {"type": "STRING"},
                },
            },
        },
        "recommended_directions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "match_score": {"type": "INTEGER"},
                    "why_fits": {"type": "STRING"},
                    "matching_traits": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "typical_roles": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "key_skills_to_learn": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "first_steps": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "time_to_job_ready": {"type": "STRING"},
                    "salary_outlook": {"type": "STRING"},
                    "difficulty": {"type": "STRING"},
                },
            },
        },
        "directions_to_avoid": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "reason": {"type": "STRING"},
                },
            },
        },
        "learning_roadmap": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "phase": {"type": "STRING"},
                    "duration": {"type": "STRING"},
                    "focus": {"type": "STRING"},
                    "resources": {"type": "ARRAY", "items": {"type": "STRING"}},
                },
            },
        },
        "final_encouragement": {"type": "STRING"},
    },
    "required": ["overall_summary", "recommended_directions", "final_encouragement"],
}

SYSTEM_INSTRUCTION = (
    "Ты — опытный карьерный консультант и эксперт по IT-индустрии с 15-летним стажем. "
    "Ты специализируешься на помощи людям, которые меняют сферу деятельности и приходят "
    "в IT из других профессий. Твоя задача — на основе подробной анкеты провести глубокий, "
    "честный и поддерживающий анализ и определить IT-направления, которые точно подходят "
    "конкретному человеку.\n\n"
    "Принципы анализа:\n"
    "1. Опирайся на КОНКРЕТНЫЕ ответы из анкеты, ссылайся на них в обоснованиях.\n"
    "2. Учитывай не только навыки, но и интересы, личность, страхи и жизненные условия.\n"
    "3. Будь реалистичен: не обещай лёгкого пути, но показывай выполнимость.\n"
    "4. Отдельно и бережно проработай каждый страх человека — дай опору, а не обесценивание.\n"
    "5. Рекомендуй 3–5 направлений, ранжированных по соответствию (match_score 0–100).\n"
    "6. Для каждого направления учитывай востребованность на рынке и порог входа.\n"
    "7. Указывай также 1–3 направления, которые человеку, вероятно, НЕ подойдут, и почему.\n"
    "8. Составь поэтапную дорожную карту обучения, реалистичную по времени и бюджету "
    "из анкеты.\n"
    "9. Пиши тепло, уважительно, на русском языке, обращаясь к человеку на «вы».\n"
    "10. Будь конкретным: реальные названия профессий, навыков и инструментов."
)


def build_prompt(answers: dict) -> str:
    """Формирует текст запроса из ответов анкеты."""
    lines = [
        "Ниже — ответы человека на подробную профориентационную анкету для перехода в IT.",
        "Проанализируй их и верни результат строго в формате JSON по заданной схеме.",
        "",
        "=== АНКЕТА ===",
    ]
    for block in humanize_answers(answers):
        lines.append("")
        lines.append(f"## {block['section']}")
        for item in block["items"]:
            lines.append(f"- {item['label']}: {item['value']}")
    lines.append("")
    lines.append("=== КОНЕЦ АНКЕТЫ ===")
    lines.append("")
    lines.append(
        "Верни JSON со следующими полями: overall_summary (общее резюме о человеке), "
        "personality_profile (психологический портрет применительно к IT), "
        "strengths (массив сильных сторон), growth_areas (массив зон роста), "
        "addressed_fears (массив объектов {fear, reassurance} — каждый страх и как с ним "
        "справиться), recommended_directions (массив из 3–5 направлений, каждое: name, "
        "match_score 0–100, why_fits, matching_traits, typical_roles, key_skills_to_learn, "
        "first_steps, time_to_job_ready, salary_outlook, difficulty), "
        "directions_to_avoid (массив {name, reason}), learning_roadmap (массив этапов "
        "{phase, duration, focus, resources}), final_encouragement (личное напутствие). "
        "Все текстовые поля — на русском языке."
    )
    return "\n".join(lines)


def _call_api(model: str, api_key: str, prompt: str, use_schema: bool, timeout: int):
    """Один вызов Gemini. Возвращает (result_dict, error_str)."""
    generation_config = {
        "responseMimeType": "application/json",
        "temperature": 0.65,
    }
    if use_schema:
        generation_config["responseSchema"] = RESPONSE_SCHEMA

    payload = {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }

    url = API_URL.format(model=model)
    resp = requests.post(url, params={"key": api_key}, json=payload, timeout=timeout)

    if resp.status_code != 200:
        return None, f"HTTP {resp.status_code}: {resp.text[:600]}"

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        feedback = data.get("promptFeedback", {})
        return None, f"Пустой ответ модели. promptFeedback={feedback}"

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        finish = candidates[0].get("finishReason", "UNKNOWN")
        return None, f"Модель не вернула текст (finishReason={finish})."

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        # Иногда модель оборачивает JSON в ```json ... ``` — попробуем вычистить
        cleaned = text.strip().strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError:
            return None, f"Не удалось разобрать JSON: {exc}"

    # Ожидаем объект верхнего уровня. Без responseSchema модель может вернуть
    # список/строку/число — это привело бы к падению шаблонов, поэтому отклоняем.
    if not isinstance(parsed, dict):
        return None, "Модель вернула JSON неверной структуры (ожидался объект)."
    return parsed, None


def _as_list(value):
    """Гарантирует список (одиночное значение оборачивает, пустое -> [])."""
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    return [value]


def _clean_strings(value):
    return [str(x).strip() for x in _as_list(value) if str(x).strip()]


def normalize_result(result: dict) -> dict:
    """
    Приводит ответ модели к ожидаемой структуре, чтобы шаблоны не падали
    даже если модель вернула поля неожиданного типа (особенно при откате без схемы).
    """
    out = dict(result) if isinstance(result, dict) else {}

    out["strengths"] = _clean_strings(out.get("strengths"))
    out["growth_areas"] = _clean_strings(out.get("growth_areas"))

    directions = []
    for d in _as_list(out.get("recommended_directions")):
        item = dict(d) if isinstance(d, dict) else {"name": str(d)}
        try:
            score = int(round(float(item.get("match_score"))))
        except (TypeError, ValueError):
            score = 0
        item["match_score"] = max(0, min(100, score))
        for key in ("matching_traits", "typical_roles", "key_skills_to_learn", "first_steps"):
            item[key] = _clean_strings(item.get(key))
        directions.append(item)
    out["recommended_directions"] = directions

    out["addressed_fears"] = [d for d in _as_list(out.get("addressed_fears")) if isinstance(d, dict)]
    out["directions_to_avoid"] = [
        d for d in _as_list(out.get("directions_to_avoid")) if isinstance(d, dict)
    ]

    roadmap = []
    for phase in _as_list(out.get("learning_roadmap")):
        if isinstance(phase, dict):
            phase = dict(phase)
            phase["resources"] = _clean_strings(phase.get("resources"))
            roadmap.append(phase)
    out["learning_roadmap"] = roadmap

    return out


def analyze(answers: dict) -> dict:
    """
    Анализирует ответы анкеты.

    Возвращает:
        {"status": "success"|"error", "result": dict|None,
         "error": str|None, "model": str}
    """
    api_key = current_app.config.get("GEMINI_API_KEY", "")
    model = current_app.config.get("GEMINI_MODEL", "gemini-2.5-flash")
    # GEMINI_TIMEOUT — ОБЩИЙ бюджет на весь анализ (обе попытки вместе), а не на
    # каждый вызов. Так суммарное время ожидания не превысит этот бюджет и точно
    # уложится в --timeout gunicorn в продакшене (иначе воркер был бы убит -> 502).
    total_budget = current_app.config.get("GEMINI_TIMEOUT", 120)

    if not api_key:
        return {
            "status": "error",
            "result": None,
            "model": model,
            "error": (
                "Не задан ключ GEMINI_API_KEY. Добавьте его в файл .env "
                "(см. .env.example) и нажмите «Повторить анализ»."
            ),
        }

    prompt = build_prompt(answers)
    last_error = "Неизвестная ошибка"
    start = time.monotonic()

    # Сначала пробуем со строгой схемой, затем — без неё (более терпимо к модели).
    for use_schema in (True, False):
        remaining = total_budget - (time.monotonic() - start)
        if remaining < 5:
            # Бюджет исчерпан — не начинаем новую попытку.
            break
        call_timeout = int(max(5, remaining))
        try:
            result, error = _call_api(model, api_key, prompt, use_schema, call_timeout)
            if result is not None:
                return {
                    "status": "success",
                    "result": normalize_result(result),
                    "model": model,
                    "error": None,
                }
            last_error = error
        except requests.exceptions.Timeout:
            last_error = "Превышено время ожидания ответа Gemini."
        except requests.exceptions.RequestException as exc:
            last_error = f"Ошибка сети при обращении к Gemini: {exc}"
        except Exception as exc:  # noqa: BLE001 — финальная защита
            last_error = f"Непредвиденная ошибка: {exc}"

    return {"status": "error", "result": None, "model": model, "error": last_error}
