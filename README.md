# 👑 Princess Quest v3

Приложение для геймификации задач (подходит детям и взрослым).
За выполнение заданий пользователь получает кристаллы, а затем может обменивать их на призы.

![Скриншот приложения](./screen.png)


**FastAPI · SQLite · WebSocket · Docker · Ansible**

## Быстрый старт

```bash
# 1. Настрой .env (минимум — поменяй пароль)
nano .env

# 2. Собери и запусти (--build ОБЯЗАТЕЛЕН при первом запуске и после изменений)
docker compose up -d --build

# Интерфейс Алисы:   http://localhost:5500
# Панель родителя:   http://localhost:5500/parent
# Swagger API docs:  http://localhost:5500/api/docs
```

## ⚠️ После любых изменений кода/зависимостей

```bash
docker compose up -d --build
```

Без `--build` Docker использует старый образ → `ModuleNotFoundError`.

## Hot-reload (dev-режим)

Раскомментируй в `docker-compose.yml`:
```yaml
environment:
  RELOAD: "true"
volumes:
  - ./app:/app/app
  - ./frontend:/app/frontend
```
Тогда изменения в `.py` и `.html` применяются **без пересборки**.

## Telegram-бот

1. Создай бота через [@BotFather](https://t.me/BotFather) → получи `TG_BOT_TOKEN`
2. Узнай свой Telegram ID через [@userinfobot](https://t.me/userinfobot) → `TG_CHAT_ID`
3. Заполни в `.env`, перезапусти: `docker compose up -d --build`
4. Зарегистрируй webhook (один раз):
   ```
   GET http://ВАШ_ДОМЕН:5500/api/tg/set-webhook
   ```

## Ansible (деплой на сервер)

```bash
# Установи зависимости
pip install ansible
ansible-galaxy collection install community.docker

# Укажи свой сервер в inventory
nano ansible/inventory.ini

# Задеплой
ansible-playbook -i ansible/inventory.ini ansible/deploy.yml \
  -e "parent_password=МойПароль tg_bot_token=TOKEN tg_chat_id=123456"
```

## Структура

```
princess-quest/
├── app/
│   ├── main.py           # FastAPI app + WebSocket endpoint
│   ├── ws.py             # WebSocket менеджер (broadcast)
│   ├── database.py       # SQLite + миграции
│   ├── schemas.py        # Pydantic модели
│   ├── auth.py           # Токен-авторизация родителя
│   ├── telegram.py       # Отправка уведомлений в Telegram
│   └── routers/
│       ├── child.py      # /api/* (ребёнок)
│       ├── parent.py     # /api/parent/* (родитель)
│       └── tg_webhook.py # /api/tg/* (Telegram callback)
├── frontend/
│   ├── child.html        # UI ребёнка (WebSocket + AJAX fallback)
│   └── parent.html       # Мобильная админка
├── ansible/
│   ├── deploy.yml        # Playbook
│   ├── inventory.ini     # Хосты
│   └── group_vars/all.yml
├── .env
├── Dockerfile
└── docker-compose.yml
```

## WebSocket

Клиенты подключаются к `ws://HOST:5500/ws`. События:
| event | когда |
|---|---|
| `balance` | баланс изменился (одобрение/трата) |
| `task_status` | задание одобрено или отклонено |
| `pending_count` | изменилось число заданий на проверке |

Если WebSocket недоступен — клиент автоматически переключается на AJAX-поллинг каждые 30 секунд.
