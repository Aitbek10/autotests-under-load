"""
HTTP-нагрузка: pytest запускает Locust (locustfile.py) без интерфейса,
читает его статистику и проверяет требования (SLA):
  - доля ошибок не больше HTTP_MAX_FAILURE_PERCENT;
  - 95% запросов быстрее HTTP_MAX_P95_MS;
  - каждый шаг сценария действительно выполнялся.

Locust запускается отдельным процессом: он подменяет сетевые функции Python
(gevent), и в одном процессе с Playwright это ломает браузерные тесты.
"""
import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

import config

pytestmark = pytest.mark.http

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "report"
STATS_CSV = REPORT_DIR / "http_stats.csv"
FAILURES_CSV = REPORT_DIR / "http_failures.csv"

# что обязательно должно было выполниться: имя запроса из locustfile.py и короткий id для pytest
EXPECTED_REQUESTS = [
    pytest.param("Главная страница", id="home_page"),
    pytest.param("JS-бандл", id="js_bundle"),
    pytest.param("CSS", id="css"),
    pytest.param("Картинка товара", id="product_image"),
    pytest.param("manifest.json", id="manifest"),
    pytest.param("favicon.ico", id="favicon"),
    pytest.param("Ссылка /inventory.html (404 + редирект)", id="deep_link_404"),
    pytest.param("Каталог после редиректа", id="catalog_after_redirect"),
]


def run_locust():
    REPORT_DIR.mkdir(exist_ok=True)
    STATS_CSV.unlink(missing_ok=True)
    command = [
        sys.executable, "-m", "locust",
        "-f", str(ROOT / "locustfile.py"),
        "--headless",
        "--host", config.BASE_URL,
        "--users", str(config.HTTP_USERS),
        "--spawn-rate", str(config.HTTP_SPAWN_RATE),
        "--run-time", f"{config.HTTP_DURATION_SEC}s",
        "--stop-timeout", "10",
        "--csv", str(REPORT_DIR / "http"),
        "--html", str(REPORT_DIR / "http_report.html"),
        "--only-summary",
    ]
    # PYTHONUTF8: чтобы русские названия запросов в CSV читались на любой ОС
    env = {**os.environ, "PYTHONUTF8": "1"}
    result = subprocess.run(
        command, cwd=ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=config.HTTP_DURATION_SEC + 120,
    )
    # код 1 — Locust так сообщает, что были ошибочные запросы; их проверяем ниже
    if result.returncode not in (0, 1) or not STATS_CSV.exists():
        pytest.fail(f"Locust не отработал (код {result.returncode}):\n{result.stderr[-3000:]}")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def make_summary(rows: list[dict]) -> str:
    lines = [
        f"Пользователей: {config.HTTP_USERS}, длительность: {config.HTTP_DURATION_SEC} с, "
        f"адрес: {config.BASE_URL}",
        "",
        f"{'Запрос':<42}{'всего':>7}{'ошибок':>8}{'сред.':>8}{'p95':>8}{'макс':>8}{'RPS':>7}",
    ]
    for row in rows:
        name = row["Name"] if row["Name"] != "Aggregated" else "ИТОГО"
        lines.append(
            f"{name:<42}{row['Request Count']:>7}{row['Failure Count']:>8}"
            f"{float(row['Average Response Time']):>8.0f}{row['95%']:>8}"
            f"{float(row['Max Response Time']):>8.0f}{float(row['Requests/s']):>7.1f}"
        )
    lines += ["", "Время в миллисекундах. Графики: report/http_report.html"]
    return "\n".join(lines)


@pytest.fixture(scope="module")
def stats(load_summary) -> dict[str, dict]:
    """Запускает нагрузку один раз на все тесты модуля и возвращает статистику по запросам."""
    run_locust()
    rows = read_csv(STATS_CSV)
    summary = make_summary(rows)
    (REPORT_DIR / "http_summary.txt").write_text(summary, encoding="utf-8")
    load_summary("HTTP-нагрузка (Locust)", summary)
    return {row["Name"]: row for row in rows}


def test_failure_rate_within_limit(stats):
    total = stats["Aggregated"]
    requests_count = int(total["Request Count"])
    failures = int(total["Failure Count"])
    assert requests_count > 0, "Locust не сделал ни одного запроса"

    failure_percent = 100 * failures / requests_count
    details = "\n".join(
        f"  {row['Name']}: {row['Error']} — {row['Occurrences']} раз" for row in read_csv(FAILURES_CSV)
    )
    assert failure_percent <= config.HTTP_MAX_FAILURE_PERCENT, (
        f"Ошибок {failure_percent:.2f}% ({failures} из {requests_count}), "
        f"допустимо {config.HTTP_MAX_FAILURE_PERCENT}%:\n{details}"
    )


def test_p95_response_time_within_limit(stats):
    p95 = float(stats["Aggregated"]["95%"])
    slow = [
        f"  {name}: p95 = {row['95%']} мс"
        for name, row in stats.items()
        if name != "Aggregated" and float(row["95%"]) > config.HTTP_MAX_P95_MS
    ]
    assert p95 <= config.HTTP_MAX_P95_MS, (
        f"95% запросов уложились в {p95:.0f} мс, а должны в {config.HTTP_MAX_P95_MS:g} мс. "
        f"Медленные запросы:\n" + "\n".join(slow)
    )


@pytest.mark.parametrize("request_name", EXPECTED_REQUESTS)
def test_request_was_executed(stats, request_name):
    assert request_name in stats, f"Запрос «{request_name}» ни разу не выполнялся"
    assert int(stats[request_name]["Request Count"]) > 0
