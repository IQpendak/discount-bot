#!/usr/bin/env bash
# Оновлення бота на сервері. Запускати через sudo від непривілейованого користувача:
#   sudo /usr/local/bin/discount-bot-update /home/<user>/discount-bot.tar
# Архів створює локальний скрипт deploy/deploy.ps1 (git archive HEAD).
set -euo pipefail

TAR="${1:?Вкажи шлях до tar-архіву, напр. /home/green128/discount-bot.tar}"
APP=/opt/discount-bot
U=discountbot
SELF=/usr/local/bin/discount-bot-update

echo "[1/6] зупиняю сервіс"
systemctl stop discount-bot || true

echo "[2/6] розпаковую код"
mkdir -p "$APP"
tar -xf "$TAR" -C "$APP"
rm -f "$TAR"

echo "[3/6] залежності"
test -d "$APP/.venv" || python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"

echo "[4/6] .env + права"
test -f "$APP/.env" || cp "$APP/.env.example" "$APP/.env"
mkdir -p /var/log/discount-bot
chown -R "$U:$U" "$APP" /var/log/discount-bot
chmod 600 "$APP/.env"

echo "[5/6] systemd + синхронізація самого оновлювача"
cp "$APP/deploy/discount-bot.service" /etc/systemd/system/discount-bot.service
if [ -f "$APP/deploy/update.sh" ] && [ "$SELF" != "$APP/deploy/update.sh" ]; then
  install -o root -g root -m 755 "$APP/deploy/update.sh" "$SELF"
fi
systemctl daemon-reload
systemctl enable discount-bot >/dev/null 2>&1 || true

echo "[6/6] запуск"
systemctl restart discount-bot
sleep 4
systemctl --no-pager --lines=12 status discount-bot || true
echo "UPDATE_DONE"
