# Перше розгортання на сервері (робиться один раз)

Сервер: Ubuntu 24.04, користувач `ubuntu`, nginx і certbot уже встановлені.
Усі команди виконуються по SSH від `ubuntu`. `<URL-репозиторію>` — адреса git-репозиторію курсової.

## 1. Системні пакети

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip git
```

## 2. Окремий системний користувач для сервісу

Сервіс працює не від root і не від ubuntu — так безпечніше.

```bash
sudo useradd --system --home /opt/weather-api --shell /usr/sbin/nologin weatherapi
```

## 3. Каталоги: код і база даних

```bash
sudo mkdir -p /opt/weather-api /var/lib/weather-api
sudo chown weatherapi:weatherapi /opt/weather-api /var/lib/weather-api
```

## 4. Клонування репозиторію

```bash
sudo -u weatherapi git clone <URL-репозиторію> /opt/weather-api
```

## 5. Віртуальне середовище Python і залежності

```bash
cd /opt/weather-api
sudo -u weatherapi python3 -m venv .venv
sudo -u weatherapi .venv/bin/pip install -r requirements.txt
```

## 6. Файл налаштувань (env)

```bash
sudo cp /opt/weather-api/deploy/weather-api.env.example /etc/weather-api.env
sudo chown root:weatherapi /etc/weather-api.env
sudo chmod 640 /etc/weather-api.env
sudo nano /etc/weather-api.env
```

`GIT_COMMIT` залишаємо порожнім — його заповнить `deploy.sh`.

## 7. Сервіс systemd

```bash
sudo cp /opt/weather-api/deploy/weather-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now weather-api
sudo systemctl status weather-api
curl http://127.0.0.1:8000/health
```

## 8. Nginx для піддомену api.

```bash
sudo cp /opt/weather-api/deploy/nginx-api.conf /etc/nginx/sites-available/weather-api
```

Сертифіката ще немає, тому nginx не запуститься з блоком 443.
Спочатку тимчасово закоментуйте весь другий `server { ... }` (той, що на 443):

```bash
sudo nano /etc/nginx/sites-available/weather-api
sudo ln -s /etc/nginx/sites-available/weather-api /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

## 9. Сертифікат Let's Encrypt: розширюємо наявний (webroot)

DNS-запис `api.ostap-hnativ.politechlinux.webuniverseua.com` має вказувати на IP сервера.
Окремий сертифікат не робимо — додаємо ім'я `api.` до вже наявного сертифіката основного домену
(certbot спитає, чи розширити сертифікат, відповідаємо `E` — Expand):

```bash
sudo certbot certonly --webroot -w /var/www/html -d ostap-hnativ.politechlinux.webuniverseua.com -d api.ostap-hnativ.politechlinux.webuniverseua.com
sudo certbot certificates
```

У виводі `certbot certificates` у рядку `Domains:` мають бути обидва імена.
Сертифікат лежить у тій самій теці `/etc/letsencrypt/live/ostap-hnativ.politechlinux.webuniverseua.com/`,
на неї й посилається `nginx-api.conf`.

Після успіху розкоментуйте блок 443 і перезавантажте nginx:

```bash
sudo nano /etc/nginx/sites-available/weather-api
sudo nginx -t
sudo systemctl reload nginx
curl -i https://api.ostap-hnativ.politechlinux.webuniverseua.com/version
```

Якщо `nginx -t` скаржиться на `server_names_hash_bucket_size`, у `/etc/nginx/nginx.conf`
в блоці `http` треба встановити `server_names_hash_bucket_size 128;`.

## 10. Створення API-ключа

```bash
cd /opt/weather-api
sudo -u weatherapi DB_PATH=/var/lib/weather-api/app.db .venv/bin/python -m scripts.create_key "Ostap"
```

`DB_PATH` вказуємо явно, щоб ключ потрапив у ту саму базу, з якою працює сервіс.

Ключ друкується лише один раз — його треба одразу скопіювати. У базі зберігається тільки SHA-256 хеш.

Перевірка:

```bash
curl -H "X-API-Key: <ключ>" https://api.ostap-hnativ.politechlinux.webuniverseua.com/api/v1/locations
```

## 11. Фронтенд на основному домені (/app/)

```bash
sudo cp /opt/weather-api/deploy/nginx-app-location.conf /etc/nginx/snippets/weather-app.conf
```

Відкрити конфіг основного сайту і всередину блоку `server`, що слухає `443` для
`ostap-hnativ.politechlinux.webuniverseua.com`, додати рядок:

```nginx
include snippets/weather-app.conf;
```

```bash
sudo nano /etc/nginx/sites-available/ostap-hnativ.politechlinux.webuniverseua.com.conf
sudo nginx -t
sudo systemctl reload nginx
```

Сайт: https://ostap-hnativ.politechlinux.webuniverseua.com/app/

## 12. Перше оновлення через deploy.sh

```bash
bash /opt/weather-api/deploy/deploy.sh
curl https://api.ostap-hnativ.politechlinux.webuniverseua.com/version
```

Надалі після кожного `git push` достатньо запускати лише `deploy.sh`.
