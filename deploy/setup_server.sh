#!/usr/bin/env bash
# Перше встановлення бота на VPS (Ubuntu 22.04/24.04, Debian 12).
# Запускати від root:  sudo bash setup_server.sh
set -euo pipefail

REPO="https://github.com/IQpendak/discount-bot.git"
APP_USER="discountbot"
APP_DIR="/opt/discount-bot"

echo "==> Пакети"
apt-get update
apt-get install -y python3 python3-venv python3-pip git rsync

echo "==> Користувач $APP_USER"
id -u "$APP_USER" >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin "$APP_USER"

echo "==> Код"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR"
fi

echo "==> Віртуальне середовище"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

echo "==> .env"
if [ ! -f "$APP_DIR/.env" ]; then
  cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"
  echo "!!! Створено $APP_DIR/.env — заповни BOT_TOKEN, CHANNEL_ID, ADMIN_ID, CHANNEL_LINK, FEED_URLS"
  echo "!!! Потім: nano $APP_DIR/.env"
fi

echo "==> Права"
mkdir -p /var/log/discount-bot
chown -R "$APP_USER:$APP_USER" "$APP_DIR" /var/log/discount-bot
chmod 600 "$APP_DIR/.env"

echo "==> systemd"
cp "$APP_DIR/deploy/discount-bot.service" /etc/systemd/system/discount-bot.service
systemctl daemon-reload
systemctl enable --now discount-bot

echo "==> Готово. Статус:"
systemctl --no-pager status discount-bot || true
echo "Логи: journalctl -u discount-bot -f   або   tail -f /var/log/discount-bot/out.log"
