"""
Нагрузка в настоящих браузерах (Playwright).

Несколько пользователей одновременно проходят всю покупку:
открыть сайт → вход → товар в корзину → корзина → данные покупателя → заказ.
Время каждого шага замеряется, затем проверяются требования (SLA):
  - успешных покупок не меньше BROWSER_MIN_SUCCESS_PERCENT;
  - 95% покупок уложились в BROWSER_MAX_P95_SEC секунд.
"""
import asyncio
import contextlib
import csv
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from playwright.async_api import Browser, async_playwright, expect

import config
from pages.shop import ShopPage

pytestmark = pytest.mark.browser

REPORT_DIR = Path(__file__).resolve().parent.parent / "report"
SCREENSHOTS_DIR = REPORT_DIR / "screenshots"

STEPS = [
    "Открыть сайт",
    "Вход",
    "Добавить в корзину",
    "Открыть корзину",
    "Данные покупателя",
    "Завершить заказ",
]

# под нагрузкой страница может отвечать дольше обычного — ждём до 15 секунд на проверку
expect.set_options(timeout=15_000)


@dataclass
class Run:
    """Одна покупка одного пользователя."""

    user: int
    iteration: int
    steps: dict[str, float] = field(default_factory=dict)  # шаг -> время в секундах
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error

    @property
    def total(self) -> float:
        return sum(self.steps.values())


async def buy_backpack(browser: Browser, user: int, iteration: int) -> Run:
    """Один пользователь покупает рюкзак. Новый контекст = новый посетитель с пустым кэшем."""
    run = Run(user, iteration)
    context = await browser.new_context(base_url=config.BASE_URL)
    page = await context.new_page()
    page.set_default_timeout(30_000)
    shop = ShopPage(page)

    actions = [
        ("Открыть сайт", shop.open),
        ("Вход", lambda: shop.login(config.USERNAME, config.PASSWORD)),
        ("Добавить в корзину", lambda: shop.add_to_cart("sauce-labs-backpack")),
        ("Открыть корзину", shop.open_cart),
        ("Данные покупателя", lambda: shop.fill_checkout_info("Load", "Test", "720000")),
        ("Завершить заказ", shop.finish_order),
    ]
    try:
        for step, action in actions:
            start = time.perf_counter()
            try:
                await action()
            except Exception as error:
                first_line = (str(error).strip().splitlines() or [""])[0]
                run.error = f"шаг «{step}»: {type(error).__name__}: {first_line}"
                SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(Exception):  # скриншот не должен ронять весь тест
                    await page.screenshot(path=SCREENSHOTS_DIR / f"user{user}_run{iteration}.png")
                break
            run.steps[step] = time.perf_counter() - start
    finally:
        await context.close()
    return run


async def user_session(browser: Browser, user: int, start_delay: float) -> list[Run]:
    """Пользователь заходит с задержкой (плавный рост нагрузки) и делает несколько покупок подряд."""
    await asyncio.sleep(start_delay)
    return [await buy_backpack(browser, user, i) for i in range(1, config.BROWSER_ITERATIONS + 1)]


async def run_load() -> list[Run]:
    delay = config.BROWSER_RAMP_UP_SEC / config.BROWSER_USERS
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=config.BROWSER_HEADLESS)
        try:
            sessions = [
                user_session(browser, user, (user - 1) * delay)
                for user in range(1, config.BROWSER_USERS + 1)
            ]
            results = await asyncio.gather(*sessions)  # все пользователи работают одновременно
        finally:
            await browser.close()
    return [run for user_runs in results for run in user_runs]


def percentile(values: list[float], percent: float) -> float:
    """Перцентиль (метод ближайшего ранга): p95 — время, в которое уложились 95% замеров."""
    ordered = sorted(values)
    rank = math.ceil(percent / 100 * len(ordered))
    return ordered[max(rank, 1) - 1]


def success_percent(runs: list[Run]) -> float:
    return 100 * sum(run.ok for run in runs) / len(runs)


def make_summary(runs: list[Run], duration: float) -> str:
    ok_runs = [run for run in runs if run.ok]
    lines = [
        f"Пользователей одновременно: {config.BROWSER_USERS}, покупок у каждого: "
        f"{config.BROWSER_ITERATIONS}, всего покупок: {len(runs)}",
        f"Успешно: {len(ok_runs)} из {len(runs)} ({success_percent(runs):.0f}%), "
        f"тест шёл {duration:.0f} с, пропускная способность: {len(ok_runs) / duration * 60:.1f} покупок/мин",
        "",
        f"{'Шаг':<22}{'сред.':>8}{'p50':>8}{'p95':>8}{'макс':>8}",
    ]
    rows = [(step, [run.steps[step] for run in runs if step in run.steps]) for step in STEPS]
    rows.append(("Вся покупка", [run.total for run in ok_runs]))
    for name, values in rows:
        if values:
            lines.append(
                f"{name:<22}{statistics.mean(values):>8.2f}{percentile(values, 50):>8.2f}"
                f"{percentile(values, 95):>8.2f}{max(values):>8.2f}"
            )
    lines.append("\nВремя в секундах. Подробно по каждой покупке: report/browser_load.csv")
    errors = [f"  пользователь {run.user}, покупка {run.iteration}: {run.error}" for run in runs if not run.ok]
    if errors:
        lines += ["", "Ошибки (скриншоты в report/screenshots):", *errors]
    return "\n".join(lines)


def save_csv(runs: list[Run]):
    with (REPORT_DIR / "browser_load.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")  # ";" — чтобы Excel сразу разбил по колонкам
        writer.writerow(["Пользователь", "Покупка", "Результат", *STEPS, "Всего, с", "Ошибка"])
        for run in runs:
            step_times = [f"{run.steps[step]:.2f}" if step in run.steps else "" for step in STEPS]
            result = "OK" if run.ok else "ОШИБКА"
            writer.writerow([run.user, run.iteration, result, *step_times, f"{run.total:.2f}", run.error])


@pytest.fixture(scope="module")
def runs(load_summary) -> list[Run]:
    """Запускает нагрузку один раз на все тесты модуля."""
    REPORT_DIR.mkdir(exist_ok=True)
    start = time.perf_counter()
    all_runs = asyncio.run(run_load())
    summary = make_summary(all_runs, time.perf_counter() - start)
    save_csv(all_runs)
    (REPORT_DIR / "browser_summary.txt").write_text(summary, encoding="utf-8")
    load_summary("Нагрузка в браузерах (Playwright)", summary)
    return all_runs


def test_all_users_completed_checkout(runs):
    failed = [f"  пользователь {run.user}, покупка {run.iteration}: {run.error}" for run in runs if not run.ok]
    assert success_percent(runs) >= config.BROWSER_MIN_SUCCESS_PERCENT, (
        f"Успешных покупок {success_percent(runs):.0f}%, нужно не меньше "
        f"{config.BROWSER_MIN_SUCCESS_PERCENT:g}%:\n" + "\n".join(failed)
    )


def test_checkout_p95_time_within_limit(runs):
    totals = [run.total for run in runs if run.ok]
    assert totals, "Ни одна покупка не прошла — время не с чем сравнивать"
    p95 = percentile(totals, 95)
    assert p95 <= config.BROWSER_MAX_P95_SEC, (
        f"95% покупок уложились в {p95:.1f} с, а должны в {config.BROWSER_MAX_P95_SEC:g} с"
    )
