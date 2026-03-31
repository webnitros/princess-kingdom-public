import sqlite3
import os
from pathlib import Path

DB_PATH = os.getenv("DB_PATH", "/data/princess.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            category         TEXT    NOT NULL DEFAULT 'house',
            emoji            TEXT    NOT NULL DEFAULT '⭐',
            name             TEXT    NOT NULL,
            description      TEXT    NOT NULL DEFAULT '',
            crystals         INTEGER NOT NULL DEFAULT 3,
            active           INTEGER NOT NULL DEFAULT 1,
            requires_confirm INTEGER NOT NULL DEFAULT 1,
            created_at       TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS rewards (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            category    TEXT    NOT NULL DEFAULT 'screen',
            emoji       TEXT    NOT NULL DEFAULT '🎁',
            name        TEXT    NOT NULL,
            description TEXT    NOT NULL DEFAULT '',
            cost        INTEGER NOT NULL DEFAULT 10,
            active      INTEGER NOT NULL DEFAULT 1,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS completions (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id          INTEGER NOT NULL REFERENCES tasks(id),
            status           TEXT    NOT NULL DEFAULT 'pending',
            crystals_awarded INTEGER NOT NULL DEFAULT 0,
            note             TEXT    NOT NULL DEFAULT '',
            completed_at     TEXT    NOT NULL DEFAULT (datetime('now')),
            approved_at      TEXT,
            tg_message_id    INTEGER
        );

        CREATE TABLE IF NOT EXISTS redemptions (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            reward_id    INTEGER NOT NULL REFERENCES rewards(id),
            cost_at_time INTEGER NOT NULL,
            redeemed_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS balance (
            id           INTEGER PRIMARY KEY CHECK (id = 1),
            crystals     INTEGER NOT NULL DEFAULT 0,
            total_earned INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token      TEXT PRIMARY KEY,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        INSERT OR IGNORE INTO balance (id, crystals, total_earned) VALUES (1, 0, 0);
    """)

    # Migrations for existing databases
    cols = [r[1] for r in c.execute("PRAGMA table_info(tasks)").fetchall()]
    if "requires_confirm" not in cols:
        c.execute("ALTER TABLE tasks ADD COLUMN requires_confirm INTEGER NOT NULL DEFAULT 1")

    comp_cols = [r[1] for r in c.execute("PRAGMA table_info(completions)").fetchall()]
    if "tg_message_id" not in comp_cols:
        c.execute("ALTER TABLE completions ADD COLUMN tg_message_id INTEGER")

    # Seed tasks
    c.execute("SELECT COUNT(*) FROM tasks")
    if c.fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO tasks (category,emoji,name,description,crystals,requires_confirm) VALUES (?,?,?,?,?,?)",
            [
                ("house", "🍽️", "Помыть посуду",        "Помыть свою тарелку и кружку",         3, 1),
                ("house", "🧹", "Подмести пол",         "Подмести в своей комнате",              4, 1),
                ("house", "🛏️", "Застелить кровать",    "Аккуратно застелить по утрам",          2, 0),
                ("house", "🧺", "Убраться в комнате",   "Разложить все вещи по местам",          5, 1),
                ("house", "🌱", "Полить цветы",          "Полить все домашние растения",          2, 0),
                ("move",  "💃", "Потанцевать 10 минут", "Танцуй под любимую музыку!",            3, 0),
                ("move",  "🚶", "Прогулка на улице",    "Погулять не менее 20 минут",            4, 1),
                ("move",  "🤸", "Зарядка",              "10 прыжков, 10 приседаний, потянуться", 3, 0),
                ("read",  "📖", "Прочитать 15 минут",   "Любую книгу или сказку",                5, 1),
                ("read",  "✏️", "Написать строчку",     "5 строк прописей или любое слово",      3, 1),
                ("read",  "📝", "Придумать рассказ",    "3–5 предложений о чём угодно",          6, 1),
                ("create","🎨", "Нарисовать картину",   "Любой рисунок карандашами или красками",4, 1),
                ("create","✂️", "Поделка из бумаги",    "Аппликация, оригами или своё",          5, 1),
                ("create","🧩", "Собрать паззл",        "Любой паззл не менее 30 деталей",       3, 0),
            ],
        )

    c.execute("SELECT COUNT(*) FROM rewards")
    if c.fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO rewards (category,emoji,name,description,cost) VALUES (?,?,?,?,?)",
            [
                ("screen",  "📱", "30 минут планшета",     "Мультики или игры — 30 мин", 10),
                ("screen",  "🖥️", "1 час планшета",        "Большая порция экрана!",     18),
                ("screen",  "▶️", "YouTube 20 минут",      "Любимые видео!",              7),
                ("screen",  "🎬", "Посмотреть мультфильм", "Один полный мультфильм",      15),
                ("special", "🍦", "Мороженое",             "Выбрать любое мороженое",     12),
                ("special", "🎡", "Поход в парк",          "Прогулка в парк или игровую", 20),
                ("special", "📚", "Новая книга",           "Выбрать книгу в магазине",    25),
                ("special", "🧁", "Кафе с мамой",          "Пирожное в кафе вместе!",     30),
            ],
        )

    conn.commit()
    conn.close()
