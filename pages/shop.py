from playwright.async_api import Page, expect


class ShopPage:
    """Магазин https://www.saucedemo.com — все шаги покупки.

    Асинхронный Page Object: так в одном процессе Python одновременно
    работают несколько браузерных пользователей.
    Каждый шаг ждёт, пока результат появится на экране, поэтому время шага —
    это то, сколько ждал бы живой пользователь.
    """

    def __init__(self, page: Page):
        self.page = page
        # вход
        self.username_input = page.locator("#user-name")
        self.password_input = page.locator("#password")
        self.login_button = page.locator("#login-button")
        # каталог
        self.inventory_items = page.locator(".inventory_item")
        self.cart_badge = page.locator(".shopping_cart_badge")
        self.cart_link = page.locator(".shopping_cart_link")
        # корзина и оформление заказа
        self.cart_items = page.locator(".cart_item")
        self.checkout_button = page.locator("#checkout")
        self.first_name_input = page.locator("#first-name")
        self.last_name_input = page.locator("#last-name")
        self.postal_code_input = page.locator("#postal-code")
        self.continue_button = page.locator("#continue")
        self.finish_button = page.locator("#finish")
        self.complete_header = page.locator(".complete-header")

    async def open(self):
        await self.page.goto("/")
        await expect(self.login_button).to_be_visible()

    async def login(self, username: str, password: str):
        await self.username_input.fill(username)
        await self.password_input.fill(password)
        await self.login_button.click()
        await expect(self.inventory_items).to_have_count(6)

    async def add_to_cart(self, product_id: str):
        # product_id, например: "sauce-labs-backpack"
        await self.page.locator(f"#add-to-cart-{product_id}").click()
        await expect(self.cart_badge).to_have_text("1")

    async def open_cart(self):
        await self.cart_link.click()
        await expect(self.cart_items).to_have_count(1)

    async def fill_checkout_info(self, first_name: str, last_name: str, postal_code: str):
        await self.checkout_button.click()
        await self.first_name_input.fill(first_name)
        await self.last_name_input.fill(last_name)
        await self.postal_code_input.fill(postal_code)
        await self.continue_button.click()
        await expect(self.finish_button).to_be_visible()

    async def finish_order(self):
        await self.finish_button.click()
        await expect(self.complete_header).to_have_text("Thank you for your order!")
