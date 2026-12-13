"""
HTTP-нагрузка на https://www.saucedemo.com (Locust).

saucedemo — одностраничное приложение (SPA): вход, корзина и оформление заказа
работают прямо в браузере на JavaScript, отдельного API у сайта нет.
Поэтому виртуальный пользователь здесь делает то, что браузер делает по сети:
загружает страницу, JS и CSS, картинки товаров, служебные файлы — и проверяет
каждый ответ. Сам сценарий покупки под нагрузкой проверяет
tests/test_browser_load.py.

С веб-интерфейсом (графики на http://localhost:8089):  locust
Без интерфейса:  locust --headless -u 10 -r 2 -t 1m
"""
import random
import re

from locust import HttpUser, between, task

import config

# В именах JS, CSS и картинок есть хэш, и он меняется после каждого обновления сайта.
# Поэтому имена не прописаны вручную: находим их в index.html и в JS-бандле.
SCRIPT_RE = re.compile(r'<script[^>]+src="(/assets/[^"]+\.js)"')
STYLE_RE = re.compile(r'<link[^>]+href="(/assets/[^"]+\.css)"')
PRODUCT_IMAGE_RE = re.compile(r"/assets/[a-z-]+-1200x1500-[\w-]+\.jpg")


class ShopVisitor(HttpUser):
    """Посетитель магазина Swag Labs."""

    host = config.BASE_URL
    wait_time = between(1, 3)  # пауза между действиями, как у живого человека

    def on_start(self):
        """Первый визит: находим файлы сайта и скачиваем их, как браузер с пустым кэшем."""
        home = self.get("/", "Главная страница", "text/html", must_contain="<title>Swag Labs</title>")
        html = home.text if home else ""
        self.scripts = SCRIPT_RE.findall(html)
        self.styles = STYLE_RE.findall(html)
        self.product_images = []
        self.load_resources()

    # ---------------- действия пользователя ----------------

    @task(5)
    def open_home(self):
        """Открывает главную страницу (форма входа)."""
        self.get("/", "Главная страница", "text/html", must_contain="<title>Swag Labs</title>")

    @task(3)
    def view_product(self):
        """Смотрит товар — загружается его картинка."""
        if self.product_images:
            self.get(random.choice(self.product_images), "Картинка товара", "image/jpeg")

    @task(2)
    def open_saved_link(self):
        """Открывает сохранённую ссылку на каталог /inventory.html.

        Сайт размещён на GitHub Pages: прямая ссылка отдаёт код 404 и маленькую
        страницу со скриптом, который перенаправляет на /?/inventory.html.
        Это нормальное поведение сайта, поэтому здесь 404 — ожидаемый ответ.
        """
        self.get(
            "/inventory.html",
            "Ссылка /inventory.html (404 + редирект)",
            "text/html",
            must_contain="Single Page Apps for GitHub Pages",
            status=404,
        )
        self.get("/?/inventory.html", "Каталог после редиректа", "text/html", must_contain="<title>Swag Labs</title>")

    @task(1)
    def new_visitor(self):
        """Новый посетитель без кэша: страница и все файлы к ней."""
        self.get("/", "Главная страница", "text/html", must_contain="<title>Swag Labs</title>")
        self.load_resources()

    # ---------------- вспомогательное ----------------

    def load_resources(self):
        """Скачивает JS, CSS, картинки товаров и служебные файлы страницы."""
        for path in self.scripts:
            bundle = self.get(path, "JS-бандл", "javascript")
            if bundle and not self.product_images:
                self.product_images = sorted(set(PRODUCT_IMAGE_RE.findall(bundle.text)))
        for path in self.styles:
            self.get(path, "CSS", "text/css")
        for path in self.product_images:
            self.get(path, "Картинка товара", "image/jpeg")
        self.get("/manifest.json", "manifest.json", "application/json", must_contain="Swag Labs")
        self.get("/favicon.ico", "favicon.ico", "image/")

    def get(self, path, name, content_type, must_contain=None, status=200):
        """GET-запрос с проверкой ответа. Возвращает ответ, если проверка прошла, иначе None."""
        with self.client.get(path, name=name, catch_response=True) as response:
            problem = self.find_problem(response, content_type, must_contain, status)
            if problem:
                response.failure(problem)
                return None
            response.success()
            return response

    @staticmethod
    def find_problem(response, content_type, must_contain, status):
        """Описание ошибки в ответе или None, если всё в порядке."""
        if response.status_code == 0:
            return f"нет ответа от сервера: {type(response.error).__name__}"
        if response.status_code != status:
            return f"код ответа {response.status_code}, ожидали {status}"
        if content_type not in response.headers.get("Content-Type", ""):
            return f"Content-Type не {content_type}"
        if must_contain and must_contain not in response.text:
            return f"в ответе нет текста {must_contain!r}"
        if response.request_meta["response_time"] > config.SLOW_RESPONSE_MS:
            return f"ответ дольше {config.SLOW_RESPONSE_MS:.0f} мс"
        return None
