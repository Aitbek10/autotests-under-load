# Автотесты под нагрузкой: Locust + Playwright

[![Load tests](https://github.com/Aitbek10/autotests-under-load/actions/workflows/load-tests.yml/badge.svg)](https://github.com/Aitbek10/autotests-under-load/actions/workflows/load-tests.yml)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Locust](https://img.shields.io/badge/Locust-2.48-2E7D32)
![Playwright](https://img.shields.io/badge/Playwright-1.66-2EAD33?logo=playwright&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-9.2-0A9EDC?logo=pytest&logoColor=white)

Учебный проект нагрузочного тестирования на Python: автотесты, которые проверяют сайт под нагрузкой.

*Training load-testing project for the Sauce Demo shop: HTTP load with Locust and concurrent real-browser checkouts with Playwright, checked against SLA thresholds by pytest.*

## Что тестируется

Сайт — демо-магазин [saucedemo.com](https://www.saucedemo.com).

Важная особенность: saucedemo — одностраничное приложение (SPA). Вход, корзина и
оформление заказа работают в браузере на JavaScript, отдельного API у сайта нет.
Поэтому нагрузка проверяется на двух уровнях:

**1. HTTP-нагрузка (Locust)** — много виртуальных пользователей одновременно
загружают сайт так, как это делает браузер:
- главная страница, JS-бандл, CSS, картинки товаров, `manifest.json`, `favicon.ico`;
- новый посетитель с пустым кэшем (скачивает всё заново);
- сохранённая ссылка `/inventory.html`: на GitHub Pages она отдаёт **404** и скрипт,
  который перенаправляет на `/?/inventory.html` — проверяются оба шага;
- каждый ответ проверяется: код, `Content-Type`, текст на странице и время
  (ответ дольше `SLOW_RESPONSE_MS` считается ошибкой).

**2. Нагрузка в настоящих браузерах (Playwright)** — несколько пользователей
одновременно проходят всю покупку: открыть сайт → вход → товар в корзину →
корзина → данные покупателя → заказ. Замеряется время каждого шага.

**Требования (SLA), по которым тест проходит или падает:**

| Проверка | Порог по умолчанию |
|---|---|
| Доля ошибочных HTTP-запросов | не больше 1% |
| 95-й перцентиль (p95) времени HTTP-запроса | не больше 1000 мс |
| Каждый тип запроса действительно выполнялся | 8 проверок |
| Успешных покупок в браузерах | 100% |
| p95 времени всей покупки | не больше 10 с |

Всего 12 тестов.

## Стек

- Python 3.12+
- Locust — HTTP-нагрузка, HTML-отчёт с графиками
- Playwright (async API) — одновременные пользователи в браузере, паттерн Page Object
- pytest — запуск и проверка требований (SLA), маркеры, параметризация
- pytest-html — HTML-отчёт
- GitHub Actions — запуск вручную с выбором числа пользователей

## Структура

```
autotests-under-load/
├── locustfile.py              # сценарий HTTP-нагрузки (Locust)
├── pages/
│   └── shop.py                # Page Object магазина (async) для браузерной нагрузки
├── tests/
│   ├── test_http_load.py      # запускает Locust и проверяет SLA
│   └── test_browser_load.py   # N браузеров одновременно оформляют заказ
├── config.py                  # число пользователей, длительность, пороги SLA
├── conftest.py                # вывод итогов нагрузки в конце запуска
├── pytest.ini                 # настройки pytest и маркеры http / browser
├── requirements.txt
└── .github/workflows/load-tests.yml   # запуск в GitHub Actions (вручную)
```

## Как запустить

```bash
git clone https://github.com/Aitbek10/autotests-under-load.git
cd autotests-under-load

python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

pytest                   # все нагрузочные тесты (~1,5 минуты)
pytest -m http           # только HTTP-нагрузка (Locust)
pytest -m browser        # только браузеры (Playwright)
pytest --html=report/report.html --self-contained-html   # + HTML-отчёт pytest
```

Locust с веб-интерфейсом и графиками в реальном времени:

```bash
locust                   # открыть http://localhost:8089, задать пользователей и нажать Start
locust --headless -u 10 -r 2 -t 1m   # то же без интерфейса
```

### Настройки

Всё меняется через переменные окружения, код трогать не нужно (полный список — в `config.py`):

| Переменная | По умолчанию | Что значит |
|---|---|---|
| `HTTP_USERS` | 10 | виртуальных пользователей Locust (до 50) |
| `HTTP_SPAWN_RATE` | 2 | сколько пользователей добавляется в секунду |
| `HTTP_DURATION_SEC` | 60 | длительность HTTP-нагрузки, сек |
| `HTTP_MAX_FAILURE_PERCENT` | 1 | допустимая доля ошибок, % |
| `HTTP_MAX_P95_MS` | 1000 | порог p95 для HTTP-запросов, мс |
| `SLOW_RESPONSE_MS` | 3000 | ответ дольше — считается ошибкой, мс |
| `BROWSER_USERS` | 5 | пользователей в браузерах одновременно (до 20) |
| `BROWSER_ITERATIONS` | 3 | покупок у каждого пользователя |
| `BROWSER_RAMP_UP_SEC` | 5 | за сколько секунд стартуют все пользователи |
| `BROWSER_MAX_P95_SEC` | 10 | порог p95 для всей покупки, сек |
| `BROWSER_HEADLESS` | 1 | `0` — показать окна браузеров |

Пример (PowerShell):

```powershell
$env:HTTP_USERS = "20"; $env:HTTP_DURATION_SEC = "120"; pytest -m http
```

Пример (bash):

```bash
HTTP_USERS=20 HTTP_DURATION_SEC=120 pytest -m http
```

> saucedemo.com — чужой публичный сайт. Нагрузка ограничена (до 50 HTTP- и до 20
> браузерных пользователей), чтобы тест проверял сайт, а не мешал другим им пользоваться.

## Отчёты

После запуска в папке `report/`:

- `http_report.html` — отчёт Locust: графики RPS, времени ответа и числа пользователей;
- `http_stats.csv`, `http_failures.csv` — статистика и ошибки по каждому запросу;
- `browser_load.csv` — время каждого шага каждой покупки (открывается в Excel);
- `screenshots/` — скриншоты, если покупка в браузере упала;
- `*_summary.txt` — итоговые таблицы (они же печатаются в конце `pytest`).

В GitHub Actions нагрузка запускается вручную: **Actions → Load tests → Run workflow**,
там же можно выбрать число пользователей. Отчёт сохраняется как артефакт `load-test-report`.

## Пример результата

Запуск с настройками по умолчанию (13.12.2026, Windows, домашний интернет):

```
Нагрузка в браузерах: 5 пользователей × 3 покупки — успешно 15 из 15 (100%)
Шаг                      сред.     p50     p95    макс   (секунды)
Открыть сайт              0.78    0.75    0.91    0.91
Вход                      0.14    0.14    0.23    0.23
Добавить в корзину        0.06    0.04    0.29    0.29
Открыть корзину           0.07    0.07    0.08    0.08
Данные покупателя         0.17    0.17    0.19    0.19
Завершить заказ           0.06    0.07    0.09    0.09
Вся покупка               1.29    1.23    1.75    1.75

HTTP-нагрузка: 10 пользователей, 60 с — 572 запроса, ~9.7 запроса/с
Запрос                                      всего  ошибок   сред.     p95    макс  (мс)
JS-бандл                                       27       1     446     730    6049
Главная страница                              143       0     103     270     624
Картинка товара                               223       0      97     130     222
...
ИТОГО                                         572       1     112     190    6049
```

**Что видно по результатам:**
- самый тяжёлый ресурс — JS-бандл (~550 КБ): в среднем 0,45 с, но иногда ответ
  растягивается до 6–7 с; такие ответы тест считает ошибкой (порог 3 с);
- дольше всего пользователь ждёт первую загрузку сайта, а сами действия
  в магазине (вход, корзина, заказ) занимают десятые доли секунды — они
  выполняются в браузере без запросов к серверу;
- прямые ссылки на страницы (`/inventory.html`) отдают код 404 — это особенность
  хостинга на GitHub Pages, сайт сам перенаправляет на нужную страницу.

## Автор

Эгембердиев Айтибек, Junior QA Automation
