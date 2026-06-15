"""
Точка входа приложения.

Запуск:
    python run.py

По умолчанию сервер доступен на http://127.0.0.1:5000
"""
import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    # Отладчик Werkzeug выключен по умолчанию (включает выполнение кода в браузере).
    # Для разработки явно задайте FLASK_DEBUG=1.
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug)
