"""
Настройки нагрузочных тестов.

Любое значение можно поменять через переменную окружения, не трогая код.
PowerShell:  $env:HTTP_USERS = "20"; pytest -m http
bash:        HTTP_USERS=20 pytest -m http
"""
import os


def _number(name: str, default: float) -> float:
    return float(os.getenv(name, default))


BASE_URL = os.getenv("BASE_URL", "https://www.saucedemo.com")

USERNAME = "standard_user"
PASSWORD = "secret_sauce"  # публичный пароль демо-сайта saucedemo.com

# saucedemo.com — чужой публичный сайт. Нагрузку держим умеренной,
# чтобы тест проверял сайт, а не мешал другим людям им пользоваться.
SAFE_MAX_HTTP_USERS = 50
SAFE_MAX_BROWSER_USERS = 20

# ---------- HTTP-нагрузка (Locust) ----------
HTTP_USERS = int(_number("HTTP_USERS", 10))  # сколько виртуальных пользователей
HTTP_SPAWN_RATE = _number("HTTP_SPAWN_RATE", 2)  # сколько пользователей добавляется в секунду
HTTP_DURATION_SEC = int(_number("HTTP_DURATION_SEC", 60))  # длительность теста

# требования (SLA): если не выполнены — тест падает
HTTP_MAX_FAILURE_PERCENT = _number("HTTP_MAX_FAILURE_PERCENT", 1)  # допустимая доля ошибок, %
HTTP_MAX_P95_MS = _number("HTTP_MAX_P95_MS", 1000)  # 95% запросов должны быть быстрее, мс
SLOW_RESPONSE_MS = _number("SLOW_RESPONSE_MS", 3000)  # ответ дольше этого считается ошибкой, мс

# ---------- Нагрузка в браузерах (Playwright) ----------
BROWSER_USERS = int(_number("BROWSER_USERS", 5))  # сколько пользователей одновременно
BROWSER_ITERATIONS = int(_number("BROWSER_ITERATIONS", 3))  # сколько раз каждый проходит покупку
BROWSER_RAMP_UP_SEC = _number("BROWSER_RAMP_UP_SEC", 5)  # за сколько секунд стартуют все пользователи
BROWSER_HEADLESS = os.getenv("BROWSER_HEADLESS", "1") != "0"  # "0" — показать окна браузера

# требования (SLA)
BROWSER_MIN_SUCCESS_PERCENT = _number("BROWSER_MIN_SUCCESS_PERCENT", 100)  # доля успешных покупок, %
BROWSER_MAX_P95_SEC = _number("BROWSER_MAX_P95_SEC", 10)  # 95% покупок должны уложиться, сек

if HTTP_USERS > SAFE_MAX_HTTP_USERS or BROWSER_USERS > SAFE_MAX_BROWSER_USERS:
    raise ValueError(
        f"Слишком большая нагрузка на чужой сайт: HTTP_USERS={HTTP_USERS} "
        f"(можно до {SAFE_MAX_HTTP_USERS}), BROWSER_USERS={BROWSER_USERS} "
        f"(можно до {SAFE_MAX_BROWSER_USERS})."
    )
