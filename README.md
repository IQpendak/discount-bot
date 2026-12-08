# 💸 Discount Deals Bot

Асинхронний Telegram-бот, який моніторить партнерські XML/YML-фіди інтернет-магазинів,
знаходить **аномальні знижки** (падіння ціни ≥ 30% від медіани за 30 днів),
миттєво надсилає їх VIP-підписникам і публікує у відкритий канал із затримкою 30 хвилин.
Монетизація — підписка через **Telegram Stars** (XTR).

> ℹ️ **Статус проєкту:** MVP (готовий до розгортання). Вихідний код відкритий під ліцензією **GNU AGPLv3**.

---

## ✨ Можливості

| Модуль | Опис |
| --- | --- |
| **Парсер фідів** | Асинхронне завантаження YML/XML (`httpx` + `lxml`), зберігання історії цін |
| **Пошук аномалій** | Медіана ціни за 30 днів (мін. 3 записи), спрацювання при `price <= median * 0.70`, антиспам — не частіше 1 разу на 7 днів |
| **VIP-розсилка** | Миттєва доставка алокацій активним VIP з урахуванням rate-limit Telegram (~25 msg/s); нагадування за 24 години до завершення підписки |
| **Відкладений постинг** | Публікація тих самих знижок у канал через 30 хвилин (`delayed_posts`) |
| **Оплата Stars** | `send_invoice` у валюті `XTR`, підтвердження `pre_checkout_query`, видача/продовження VIP на 30 днів |
| **Адмін-панель** | Кнопки статистики та списку активних VIP; `/vip_status <user_id>`, `/test_parse`, `/give_vip <user_id> <days>` — лише для `ADMIN_ID` |

## 🧱 Стек

- **Python 3.11+**
- **aiogram 3.x** — асинхронний Telegram-фреймворк
- **SQLAlchemy 2.0 (async) + aiosqlite** — SQLite для MVP, легко мігрувати на PostgreSQL
- **httpx + lxml** — завантаження та парсинг фідей
- **APScheduler** — задачі за розкладом (парсинг — 30 хв, публікація — 1 хв, перевірка завершення VIP — 15 хв)
- **pydantic-settings** — конфігурація через `.env`
- **loguru** — логування

## 📂 Структура

```
discount_bot/
├── main.py                  # запуск: бот + scheduler (parse_feeds, publish_delayed_posts)
├── config.py                # налаштування з .env (pydantic-settings)
├── requirements.txt
├── .env.example             # шаблон змінних середовища
├── bot/                     # допоміжний код бота
├── database/
│   ├── models.py            # User, Product, PriceHistory, DelayedPost, Payment
│   ├── crud.py              # операції з БД
│   └── database.py          # async engine / session / init
├── handlers/
│   ├── user.py              # /start, статус VIP, меню
│   ├── payment.py           # Stars: invoice, pre_checkout, successful_payment
│   └── admin.py             # /admin, /stats, /vip_status, /test_parse, /give_vip
├── parser/
│   ├── parser.py            # завантаження фіду, медіана, пошук аномалій, пост
│   └── models.py            # FeedOffer
└── scripts/
    └── generate_test_feed.py # генерація локального test_feed.xml
```

## 🚀 Локальний запуск

```bash
# 1. Віртуальне середовище
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Linux/macOS

# 2. Залежності
pip install -r requirements.txt

# 3. Конфігурація
copy .env.example .env        # Linux/macOS: cp .env.example .env
# заповни BOT_TOKEN, CHANNEL_ID, ADMIN_ID, CHANNEL_LINK, FEED_URLS

# 4. Запуск
python main.py
```

## 🧪 Тестування парсера без реальних магазинів

```bash
python scripts/generate_test_feed.py   # створить test_feed.xml у корені
python -m http.server 8080             # в іншому вікні
```

У `.env` постав:

```
FEED_URLS=http://127.0.0.1:8080/test_feed.xml
```

Потім у боті — `/test_parse` (для `ADMIN_ID`), щоб запустити парсинг поза розкладом.

## ⚙️ Змінні середовища

| Змінна | Опис |
| --- | --- |
| `BOT_TOKEN` | токен бота від [@BotFather](https://t.me/BotFather) |
| `CHANNEL_ID` | ID каналу (напр. `-1001234567890`), бот має бути адміном каналу |
| `ADMIN_ID` | Telegram ID адміністратора |
| `CHANNEL_LINK` | публічне посилання на канал для кнопок меню |
| `DATABASE_URL` | `sqlite+aiosqlite:///./discount_bot.db` (або PostgreSQL DSN) |
| `FEED_URLS` | перелік YML/XML-фідей через кому |

## 🗄️ Схема БД

- `users` — `user_id`, `username`, `vip_until`, `vip_expiry_notified_for`, `created_at`
- `products` — `external_id` (унікальний), `shop_name`, `title`, `category`, `url`, `image_url`, `current_price`, `in_stock`, `last_notified_at`
- `price_history` — `product_id`, `price`, `recorded_at`
- `delayed_posts` — `product_id`, `message_text`, `image_url`, `affiliate_url`, `publish_at`, `is_published`
- `payments` — `user_id`, `amount_stars`, `telegram_payment_charge_id`, `created_at`

## 🚢 Деплой

План: VPS (Ubuntu/Debian) + systemd або Docker. Репозиторій підготовлений під обидва варіанти —
`.env` на сервері створюється вручну з `.env.example` і **ніколи** не потрапляє в git.

## 📝 Примітки

- У `parser` та `handlers` передбачено обробку `TelegramForbiddenError` (користувач заблокував бота)
  і `TelegramRetryAfter` (флуд-контроль), таймаути при завантаженні фідей.
- Уся часова логіка — у **UTC**.

## 📄 Ліцензія

Проєкт поширюється під ліцензією **GNU Affero General Public License v3.0 (GNU AGPLv3)**. Повний текст умов доступний у файлі [LICENSE](LICENSE).

Використання, модифікація та запуск бота в мережі (включно з публічними Telegram-ботами на базі цього коду) вимагають збереження цієї ліцензії та відкриття вихідного коду всіх похідних робіт.

