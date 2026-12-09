#!/usr/bin/env bash
# Оновлення Weather Places API на сервері.
# Запускати від користувача ubuntu:  bash /opt/weather-api/deploy/deploy.sh
# Скрипт можна запускати скільки завгодно разів (ідемпотентний).

set -euo pipefail   # зупинитися при першій помилці

APP_DIR=/opt/weather-api
ENV_FILE=/etc/weather-api.env

cd "$APP_DIR"

# 1. Забрати свіжий код з репозиторію (від імені власника каталогу)
sudo -u weatherapi git pull --ff-only

# 2. Оновити залежності у віртуальному середовищі
sudo -u weatherapi .venv/bin/pip install -q -r requirements.txt

# 3. Записати хеш поточного коміту в env-файл (для GET /version)
COMMIT=$(sudo -u weatherapi git rev-parse --short HEAD)
if sudo grep -q '^GIT_COMMIT=' "$ENV_FILE"; then
    # рядок уже є — замінюємо його
    sudo sed -i "s/^GIT_COMMIT=.*/GIT_COMMIT=$COMMIT/" "$ENV_FILE"
else
    # рядка ще нема — дописуємо в кінець
    echo "GIT_COMMIT=$COMMIT" | sudo tee -a "$ENV_FILE" > /dev/null
fi
echo "Коміт: $COMMIT"

# 4. Оновити сторінку на основному домені (/app/)
sudo cp frontend/* /var/www/html/app/

# 5. Перезапустити сервіс, щоб він підхопив новий код і змінні
sudo systemctl restart weather-api

# 6. Дати uvicorn секунду на старт і перевірити, що сервіс живий
sleep 2
curl -s http://127.0.0.1:8000/health
echo
