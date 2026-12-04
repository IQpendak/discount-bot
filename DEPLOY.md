# 🚀 Деплой на VPS (Ubuntu 22.04/24.04, Debian 12)

## 0. Реквізити

```
SERVER_IP=xxx.xxx.xxx.xxx
SSH_USER=root            # або інший користувач із sudo
SSH_PORT=22
```

## 1. Додати ключ на сервер (один раз)

Відкрий веб-термінал у панелі провайдера (або зайди по паролю) і виконай:

```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDvv4hFGpexn9XbO5AbJXQoqanFZgNK4Rxlvj9lPkMJ9 discount-bot-deploy' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

Перевірка з Windows (PowerShell):

```powershell
ssh -i "$env:USERPROFILE\.ssh\discount_bot_deploy" -o StrictHostKeyChecking=accept-new root@SERVER_IP "echo ok"
```

## 2. Перше встановлення

```powershell
scp -i "$env:USERPROFILE\.ssh\discount_bot_deploy" deploy\setup_server.sh root@SERVER_IP:/root/
ssh -i "$env:USERPROFILE\.ssh\discount_bot_deploy" root@SERVER_IP "bash /root/setup_server.sh"
```

Скрист поставиться: `python3-venv`, `git`, клон репо в `/opt/discount-bot`,
віртуальне середовище, `requirements.txt`, копія `.env` (права `600`),
сервіс `discount-bot` у systemd з автозапуском.

> Репозиторій **приватний**. Якщо клон на сервері не виходить — зроби публікацію
> з локальної машини (крок 3), він не потребує доступу до GitHub з сервера.

## 3. Заповнити .env і перезапустити

```bash
nano /opt/discount-bot/.env     # BOT_TOKEN, CHANNEL_ID, ADMIN_ID, CHANNEL_LINK, FEED_URLS
systemctl restart discount-bot
journalctl -u discount-bot -n 50
```

## 4. Щоразові оновлення з Windows

```powershell
.\deploy\deploy.ps1 -ServerIp SERVER_IP -User root
```

Архівує поточний `HEAD`, копіює на сервер, встановлює залежності,
перезапускає сервіс і показує статус.

## 5. Корисні команди на сервері

```bash
systemctl status discount-bot          # стан
systemctl restart discount-bot         # рестарт
journalctl -u discount-bot -f          # логи в реальному часі
tail -f /var/log/discount-bot/err.log  # stderr
ps aux | grep [m]ain.py                # процес
```

## 6. Налаштування бота в Telegram

- Бот має бути **адміністром каналу** з правом post (щоб публікувати `delayed_posts`).
- `CHANNEL_ID` — від'ємний ID каналу, напр. `-1001234567890`
  (для приватного каналу видно в URL-запиті `https://api.telegram.org/bot<TOKEN>/getUpdates`
  або через пересилання повідомлення боту @userinfobot із каналу).
- `ADMIN_ID` — твій числовий Telegram ID.

## 7. Позиційні застереження MVP

- SQLite лежить у `/opt/discount-bot/discount_bot.db` — роби бекап:
  `cp discount_bot.db /root/backup/discount_bot-$(date +%F).db`
- Для продакшену краще перейти на PostgreSQL: змінити `DATABASE_URL` і
  встановити `asyncpg` (моделі та запити змінення не потребують).
