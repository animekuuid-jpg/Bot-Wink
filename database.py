"""
Database Manager for Wink Auto Create & Checker Telegram Bot.
Uses SQLite with Write-Ahead Logging (WAL) mode for maximum data integrity,
persistence across updates/restarts, and concurrent read/write support.
"""
import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "bot.db")

def get_owner_id() -> int:
    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("OWNER_ID="):
                    try:
                        return int(line.split("=", 1)[1].strip())
                    except ValueError:
                        pass
    return 0


def get_connection():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    # Table: users
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        role TEXT DEFAULT 'user',
        total_created INTEGER DEFAULT 0,
        total_checked INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Table: created_accounts
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS created_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        email TEXT NOT NULL,
        password TEXT NOT NULL,
        uid TEXT,
        status TEXT DEFAULT 'SUCCESS',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    """)

    # Table: check_history
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS check_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        email TEXT NOT NULL,
        password TEXT NOT NULL,
        status TEXT NOT NULL,
        vip_status TEXT NOT NULL,
        tier TEXT,
        details TEXT,
        checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    """)

    # Table: settings
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)

    # Table: user_configs (BYOC)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS user_configs (
        user_id INTEGER PRIMARY KEY,
        captcha_provider TEXT DEFAULT 'capsolver',
        captcha_key TEXT DEFAULT '',
        proxy TEXT DEFAULT '',
        emailqu_key TEXT DEFAULT '',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    ''')


    conn.commit()
    conn.close()


def get_setting(key: str, default: str = None) -> str:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    if row and row["value"] is not None:
        return row["value"]
    return default


def set_setting(key: str, value: str):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    cursor.execute("""
        INSERT INTO settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (key, value))
    conn.commit()
    conn.close()



def get_default_password() -> str:
    pwd = get_setting("default_password")
    if pwd:
        return pwd
    env_pwd = os.getenv("DEFAULT_PASSWORD")
    if env_pwd:
        return env_pwd
    return "Akunlama@123"



def register_or_update_user(user_id: int, username: str = "", first_name: str = "") -> dict:
    conn = get_connection()
    cursor = conn.cursor()

    owner_id = get_owner_id()
    default_role = "admin" if user_id == owner_id else "user"

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    if row is None:
        cursor.execute("""
            INSERT INTO users (user_id, username, first_name, role, total_created, total_checked, created_at, last_active)
            VALUES (?, ?, ?, ?, 0, 0, ?, ?)
        """, (user_id, username or "", first_name or "", default_role, now_str, now_str))
        role = default_role
        created_count = 0
        checked_count = 0
    else:
        role = "admin" if user_id == owner_id else row["role"]
        cursor.execute("""
            UPDATE users SET username = ?, first_name = ?, role = ?, last_active = ?
            WHERE user_id = ?
        """, (username or row["username"], first_name or row["first_name"], role, now_str, user_id))
        created_count = row["total_created"]
        checked_count = row["total_checked"]

    conn.commit()
    conn.close()

    return {
        "user_id": user_id,
        "username": username,
        "first_name": first_name,
        "role": role,
        "total_created": created_count,
        "total_checked": checked_count
    }


def is_admin(user_id: int) -> bool:
    if user_id == get_owner_id():
        return True
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT role FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return row is not None and row["role"] == "admin"


def add_created_account(user_id: int, email: str, password: str, uid: str = "", status: str = "SUCCESS"):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO created_accounts (user_id, email, password, uid, status)
        VALUES (?, ?, ?, ?, ?)
    """, (user_id, email, password, uid or "N/A", status))

    cursor.execute("""
        UPDATE users SET total_created = total_created + 1, last_active = CURRENT_TIMESTAMP
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


def add_check_result(user_id: int, email: str, password: str, status: str, vip_status: str, tier: str, details: str):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO check_history (user_id, email, password, status, vip_status, tier, details)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user_id, email, password, status, vip_status, tier, details))

    cursor.execute("""
        UPDATE users SET total_checked = total_checked + 1, last_active = CURRENT_TIMESTAMP
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


def get_user_stats(user_id: int) -> dict:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    cursor.execute("SELECT COUNT(*) as cnt FROM created_accounts WHERE user_id = ?", (user_id,))
    created_cnt = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history WHERE user_id = ?", (user_id,))
    checked_cnt = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history WHERE user_id = ? AND vip_status = 'VIP'", (user_id,))
    vip_cnt = cursor.fetchone()["cnt"]

    conn.close()

    return {
        "user_id": user_id,
        "username": user["username"] if user else "",
        "first_name": user["first_name"] if user else "",
        "role": user["role"] if user else "user",
        "total_created": created_cnt,
        "total_checked": checked_cnt,
        "total_vip_found": vip_cnt,
        "joined_at": user["created_at"] if user else "N/A"
    }


def get_global_stats() -> dict:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as cnt FROM users")
    total_users = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM created_accounts")
    total_accounts = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history")
    total_checked = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history WHERE vip_status = 'VIP'")
    total_vip = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history WHERE status = 'LIVE' AND vip_status = 'FREE'")
    total_free = cursor.fetchone()["cnt"]

    cursor.execute("SELECT COUNT(*) as cnt FROM check_history WHERE status = 'DIE'")
    total_die = cursor.fetchone()["cnt"]

    conn.close()

    return {
        "total_users": total_users,
        "total_created_accounts": total_accounts,
        "total_checked": total_checked,
        "total_vip": total_vip,
        "total_free": total_free,
        "total_die": total_die
    }


def get_user_created_accounts(user_id: int, limit: int = 50) -> list:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT email, password, uid, created_at FROM created_accounts
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT ?
    """, (user_id, limit))

    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_created_accounts() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, user_id, email, password, uid, created_at FROM created_accounts
        ORDER BY id ASC
    """)

    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_users() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT user_id, username, first_name, role, total_created, total_checked, created_at, last_active
        FROM users ORDER BY user_id ASC
    """)

    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


# -----------------------------------------------------------------
# BYOC (Bring Your Own Config) USER CONFIG FUNCTIONS
# -----------------------------------------------------------------
def get_user_config(user_id: int) -> dict:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_configs (
            user_id INTEGER PRIMARY KEY,
            captcha_provider TEXT DEFAULT 'capsolver',
            captcha_key TEXT DEFAULT '',
            proxy TEXT DEFAULT '',
            emailqu_key TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    ''')
    cursor.execute("SELECT user_id, captcha_provider, captcha_key, proxy, emailqu_key, updated_at FROM user_configs WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "user_id": row[0],
            "captcha_provider": row[1] or "capsolver",
            "captcha_key": row[2] or "",
            "proxy": row[3] or "",
            "emailqu_key": row[4] or "",
            "updated_at": row[5]
        }
    return {
        "user_id": user_id,
        "captcha_provider": "capsolver",
        "captcha_key": "",
        "proxy": "",
        "emailqu_key": "",
        "updated_at": ""
    }


def set_user_captcha(user_id: int, provider: str, key: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_configs (
            user_id INTEGER PRIMARY KEY,
            captcha_provider TEXT DEFAULT 'capsolver',
            captcha_key TEXT DEFAULT '',
            proxy TEXT DEFAULT '',
            emailqu_key TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    ''')
    cursor.execute('''
        INSERT INTO user_configs (user_id, captcha_provider, captcha_key, updated_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            captcha_provider = excluded.captcha_provider,
            captcha_key = excluded.captcha_key,
            updated_at = CURRENT_TIMESTAMP
    ''', (user_id, provider, key.strip()))
    conn.commit()
    conn.close()
    return True


def set_user_proxy(user_id: int, proxy: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_configs (
            user_id INTEGER PRIMARY KEY,
            captcha_provider TEXT DEFAULT 'capsolver',
            captcha_key TEXT DEFAULT '',
            proxy TEXT DEFAULT '',
            emailqu_key TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    ''')
    cursor.execute('''
        INSERT INTO user_configs (user_id, proxy, updated_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            proxy = excluded.proxy,
            updated_at = CURRENT_TIMESTAMP
    ''', (user_id, proxy.strip()))
    conn.commit()
    conn.close()
    return True


def reset_user_config(user_id: int) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_configs (
            user_id INTEGER PRIMARY KEY,
            captcha_provider TEXT DEFAULT 'capsolver',
            captcha_key TEXT DEFAULT '',
            proxy TEXT DEFAULT '',
            emailqu_key TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
    ''')
    cursor.execute("DELETE FROM user_configs WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return True

# -----------------------------------------------------------------
# PER-USER DEFAULT PASSWORD (user bisa simpan password default sendiri)
# -----------------------------------------------------------------
def get_user_default_password(user_id: int) -> str:
    """Get per-user saved default password. Falls back to global default."""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        # Ensure column exists
        try:
            cursor.execute("ALTER TABLE user_configs ADD COLUMN default_password TEXT DEFAULT ''")
            conn.commit()
        except Exception:
            pass  # Column already exists
        cursor.execute("SELECT default_password FROM user_configs WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        conn.close()
        if row and row[0]:
            return row[0]
    except Exception:
        pass
    return get_default_password()  # fallback to global default


def set_user_default_password(user_id: int, password: str) -> bool:
    """Save per-user default password in user_configs table."""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        # Ensure table and column exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_configs (
                user_id INTEGER PRIMARY KEY,
                captcha_provider TEXT DEFAULT 'capsolver',
                captcha_key TEXT DEFAULT '',
                proxy TEXT DEFAULT '',
                emailqu_key TEXT DEFAULT '',
                default_password TEXT DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        try:
            cursor.execute("ALTER TABLE user_configs ADD COLUMN default_password TEXT DEFAULT ''")
        except Exception:
            pass
        cursor.execute("""
            INSERT INTO user_configs (user_id, default_password, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                default_password = excluded.default_password,
                updated_at = CURRENT_TIMESTAMP
        """, (user_id, password.strip()))
        conn.commit()
        conn.close()
        return True
    except Exception as ex:
        print(f"[set_user_default_password error] {ex}")
        return False
