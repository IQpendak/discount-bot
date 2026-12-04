# Технічне завдання: Telegram-бот для моніторингу аномальних знижок з VIP-підпискою (Telegram Stars)

## 1. Мета проєкту
Створити асинхронного Telegram-бота на Python, який регулярно парсить партнерські XML/YML-фіди інтернет-магазинів, веде базу історії цін, виявляє аномальні знижки (реальне падіння ціни відносно медіани за 30 днів), миттєво надсилає їх VIP-підписникам та публікує у відкритий Telegram-канал із затримкою 30 хвилин. Монетизація через підписку в Telegram Stars (XTR).

## 2. Технологічний стек
- **Мова:** Python 3.11+
- **Telegram Framework:** `aiogram 3.x` (асинхронний)
- **База даних:** `SQLite` (через `aiosqlite` або `SQLAlchemy 2.0` async) для швидкого запуску MVP з можливістю легкої міграції на PostgreSQL.
- **Парсинг XML-фідів:** `httpx` (асинхронні HTTP-запити) + `lxml` (потоковий або швидкий парсинг YML/XML).
- **Планувальник завдань:** `APScheduler` (`AsyncIOScheduler`).
- **Конфігурація:** `pydantic-settings` + `.env` файл.

## 3. Архітектура бази даних (Таблиці)
1. `users`:
   - `user_id` (BIGINT, Primary Key)
   - `username` (TEXT, nullable)
   - `vip_until` (DATETIME, nullable) — дата і час закінчення VIP-підписки
   - `created_at` (DATETIME)
2. `products`:
   - `id` (INTEGER, Primary Key, autoincrement)
   - `external_id` (TEXT, Unique) — ID товару з фіду (наприклад, `shop_name_offer_id`)
   - `shop_name` (TEXT)
   - `title` (TEXT)
   - `category` (TEXT)
   - `url` (TEXT) — партнерське посилання
   - `image_url` (TEXT, nullable)
   - `current_price` (FLOAT)
   - `in_stock` (BOOLEAN)
   - `last_notified_at` (DATETIME, nullable) — антиспам (не публікувати частіше ніж раз на 7 днів)
3. `price_history`:
   - `id` (INTEGER, Primary Key, autoincrement)
   - `product_id` (INTEGER, Foreign Key -> products.id)
   - `price` (FLOAT)
   - `recorded_at` (DATETIME)
4. `delayed_posts`:
   - `id` (INTEGER, Primary Key, autoincrement)
   - `product_id` (INTEGER, Foreign Key -> products.id)
   - `message_text` (TEXT)
   - `image_url` (TEXT, nullable)
   - `affiliate_url` (TEXT)
   - `publish_at` (DATETIME) — час публікації у відкритий канал (`created_at + 30 хв`)
   - `is_published` (BOOLEAN, default=False)
5. `payments`:
   - `id` (INTEGER, Primary Key, autoincrement)
   - `user_id` (BIGINT)
   - `amount_stars` (INTEGER)
   - `telegram_payment_charge_id` (TEXT, Unique)
   - `created_at` (DATETIME)

## 4. Бізнес-логіка та функціонал

### А. Модуль парсингу та виявлення аномалій (APScheduler: запуск кожні 30 хвилин)
1. Завантажувати список URL-адрес YML/XML-фідів із конфігу.
2. Для кожного товару (`<offer available="true">`) витягувати: `id`, `name`, `price`, `url`, `picture`, `categoryId`.
3. Якщо товар новий — додати в `products` та записати ціну в `price_history`.
4. Якщо товар існує — додати новий запис у `price_history` (якщо ціна змінилася або минуло > 24 год з останнього запису) та оновити `current_price`.
5. **Алгоритм пошуку аномальної знижки:**
   - Розрахувати медіанну ціну товару за останні 30 днів із `price_history` (мінімум 3 записи історії).
   - Умова спрацювання: `current_price > 0`, `in_stock == True`, `current_price <= median_price * 0.70` (знижка 30% і більше від реальної медіанної ціни) ТА `last_notified_at` is NULL або старше 7 днів.
6. При знаходженні аномальної знижки:
   - Сформувати красивий пост (HTML-розмітка): назва товару, стара медіанна ціна (перекреслена `<s>`), нова ціна (жирним `<b>`), відсоток та сума економії в грн, інлайн-кнопка «🛒 Купити зі знижкою» з посиланням.
   - **Миттєво розіслати** всім користувачам з активним VIP (`vip_until > now()`) з урахуванням лімітів Telegram API (не більше 25 повідомлень/сек).
   - Додати завдання в таблицю `delayed_posts` з `publish_at = now() + 30 хвилин`.
   - Оновити `last_notified_at = now()`.

### Б. Модуль відкладеного постингу в канал (APScheduler: запуск кожну 1 хвилину)
- Перевіряти `delayed_posts`, де `is_published == False` та `publish_at <= now()`.
- Опублікувати пост із фото та інлайн-кнопкою у відкритий Telegram-канал (`CHANNEL_ID` з `.env`).
- Позначити `is_published = True`.

### В. Користувацький інтерфейс бота
1. Команда `/start`:
   - Привітання, пояснення переваг VIP-підписки (отримання аномальних знижок та помилок цін на 30 хвилин раніше за відкритий канал).
   - Кнопки меню: «💎 Купити VIP (150 ⭐ / 30 днів)», «👤 Мій статус», «📢 Наш канал зі знижками».
2. Кнопка «👤 Мій статус»:
   - Показує, чи активна підписка та до якої дати/часу вона діє.

### Г. Монетизація через Telegram Stars (XTR)
1. При натисканні «💎 Купити VIP»:
   - Викликати `send_invoice` з параметрами: `currency="XTR"`, `provider_token=""`, `prices=[LabeledPrice(label="VIP-доступ на 30 днів", amount=150)]`, `payload="vip_30_days"`.
2. Обробник `pre_checkout_query`: підтверджувати платіж (`ok=True`).
3. Обробник `successful_payment`:
   - Зберегти транзакцію в таблицю `payments` (`telegram_payment_charge_id`).
   - Продовжити `vip_until` користувача на 30 днів (якщо VIP вже активний — додати 30 днів до поточної дати закінчення, якщо ні — до поточного часу).
   - Надіслати користувачеві підтвердження активації VIP.

### Д. Адмін-панель (тільки для `ADMIN_ID` з `.env`)
- Команда `/stats`: кількість користувачів, кількість активних VIP, кількість товарів у базі, кількість знайдених знижок за сьогодні.
- Команда `/test_parse`: примусовий запуск парсера поза розкладом.
- Команда `/give_vip <user_id> <days>`: ручна видача VIP-доступу.

## 5. Вимоги до результату генерації
1. Надай повну структуру папок проєкту (`bot/`, `database/`, `parser/`, `handlers/`, `config.py`, `main.py`, `requirements.txt`, `.env.example`).
2. Напиши чистий, повний робочий код без заглушок (`# TODO`), з обробкою винятків (таймаути при завантаженні фідів, заблокований бот користувачем `TelegramForbiddenError`) та логуванням через `loguru` або стандартний `logging`.
3. Додай коротку інструкцію із запуску та тестування (зокрема, як згенерувати тестовий локальний XML-фід для перевірки роботи парсера).
