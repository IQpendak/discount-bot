# 🚀 Деплой бота

Робочий варіант: код архівується локально (`git archive`) і копіюється на сервер по SSH.
Сервер не потребує доступу до GitHub (репо приватне) і не містить ніяких секретів у git.

## 0. Поточний сервер

| Параметр | Значення |
| --- | --- |
| IP | `192.168.0.103` (порт `22`) |
| SSH-користувач | `green128` (має sudo) |
| Ключ з Windows | `~\.ssh\discount_bot_deploy` (ed25519, доданий в `authorized_keys`) |
| Каталог бота | `/opt/discount-bot` |
| Сервісний користувач | `discountbot` (без пароля, без shell-входу) |
| Сервіс systemd | `discount-bot.service` (увімкнено, `Restart=always`) |
| Логи | `journalctl -u discount-bot`, stderr: `/var/log/discount-bot/err.log` |
| Оновлювач | `/usr/local/bin/discount-bot-update` (root) + sudoers NOPASSWD для `green128` |

## 1. Ключ і права (зроблено один раз)

```bash
# ключ бота-деплою
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo '<pubkey discount_bot_deploy>' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys

# дозвіл оновлювати бота без пароля
sudo install -o root -g root -m 755 update.sh /usr/local/bin/discount-bot-update
echo 'green128 ALL=(ALL) NOPASSWD: /usr/local/bin/discount-bot-update' | sudo tee /etc/sudoers.d/discount-bot-deploy
sudo chmod 440 /etc/sudoers.d/discount-bot-deploy && sudo visudo -c -f /etc/sudoers.d/discount-bot-deploy
```

## 2. Перше встановлення (зроблено)

```powershell
scp -i "$env:USERPROFILE\.ssh\discount_bot_deploy" deploy\setup_server.sh green128@192.168.0.103:
ssh -i "$env:USERPROFILE\.ssh\discount_bot_deploy" green128@192.168.0.103 'sudo -S bash /home/green128/setup_server.sh'
```

Скрипт ставить `python3-venv`, створює користувача `discountbot`, каталог `/opt/discount-bot`,
віртуальне середовище, залежності, `.env` (права `600`), сервіс systemd з автозапуском.

## 3. ⚠️ Заповнити `.env` — обов'язково

Зараз там **плейсхолдер** (`123456789:AAAA...`), тому сервіс падає з
`TelegramUnauthorizedError` і systemd його перезапускає. Код і все інше працюють.

```bash
ssh -i "$env:USERPROFILE\.ssh\discount_bot_deploy" green128@192.168.0.103
sudo nano /opt/discount-bot/.env      # BOT_TOKEN, CHANNEL_ID, ADMIN_ID, CHANNEL_LINK, FEED_URLS
sudo systemctl restart discount-bot
systemctl status discount-bot
```

## 4. Щоразове оновлення з Windows

```powershell
.\deploy\deploy.ps1                                   # за замовчуванням на 192.168.0.103/green128
.\deploy\deploy.ps1 -ServerIp 1.2.3.4 -User user -Port 22   # інший сервер
```

Скрипт: `git archive HEAD` → `scp` → `sudo discount-bot-update` → залежності →
`.env` (якщо немає) → systemd → рестарт → статус. Пароль не вводиться (ключ + NOPASSWD).

## 5. Корисні команди

```bash
systemctl status discount-bot          # стан
sudo systemctl restart discount-bot    # рестарт
journalctl -u discount-bot -f          # логи в реальному часі
tail -f /var/log/discount-bot/err.log  # stderr
sudo -u discountbot /opt/discount-bot/.venv/bin/python -c "from config import settings; print(settings.bot_token[:12])"  # перевірка .env
```

## 6. Налаштування бота у Telegram

- Бот має бути **адміністром каналу** з правом `post` (публікація `delayed_posts`).
- `CHANNEL_ID` — від'ємний ID каналу, напр. `-1001234567890`.
- `ADMIN_ID` — твій числовий Telegram ID (для `/stats`, `/test_parse`, `/give_vip`).
- `FEED_URLS` — перелік YML/XML-фідей через кому.

## 7. Застереження MVP

- `deploy/deploy.ps1` має зберігатися з **UTF-8 BOM**: PowerShell 5.1 інакше читає кирилицю як ANSI і ламає парсинг скрипту.
- SQLite: `/opt/discount-bot/discount_bot.db`. Бекап:
  `sudo tar -czf /root/discount_bot-$(date +%F).tgz -C /opt/discount-bot discount_bot.db`
- Для продакшену краще PostgreSQL: змінити `DATABASE_URL` і поставити `asyncpg` (моделі не змінюються).
- `.env` у git не потрапляє (`​.gitignore`), `.env.example` — лише шаблон із плейсхолдерами.
