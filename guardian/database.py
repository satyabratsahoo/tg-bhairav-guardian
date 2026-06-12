import sqlite3
import os
import time
import contextlib
from typing import Dict, Any, List, Tuple, Optional
from guardian.config import DB_FILE

class DatabaseManager:
    def __init__(self, db_path: str = DB_FILE):
        self.db_path = db_path
        self._init_db()

    @contextlib.contextmanager
    def _conn_context(self):
        # 30 seconds timeout to prevent SQLite database lock issues
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _migrate_db(self, conn: sqlite3.Connection) -> None:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(settings)")
        columns = [row["name"] for row in cursor.fetchall()]
        
        # Original migrations
        if "media_filter_enabled" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN media_filter_enabled INTEGER DEFAULT 0")
        if "sticker_filter_enabled" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN sticker_filter_enabled INTEGER DEFAULT 0")
        if "forward_filter_enabled" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN forward_filter_enabled INTEGER DEFAULT 0")
        if "warn_penalty" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN warn_penalty TEXT DEFAULT 'ban'")
        if "language_filter_enabled" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN language_filter_enabled INTEGER DEFAULT 0")

        # Seen users reputation migration
        cursor.execute("PRAGMA table_info(seen_users)")
        user_cols = [row["name"] for row in cursor.fetchall()]
        if "reputation" not in user_cols:
            conn.execute("ALTER TABLE seen_users ADD COLUMN reputation INTEGER DEFAULT 100")

        # New security migrations (Group Profile, Phone Required, Firewall status)
        cursor.execute("PRAGMA table_info(settings)")
        columns = [row["name"] for row in cursor.fetchall()]
        if "group_profile" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN group_profile TEXT DEFAULT 'standard'")
        if "phone_required" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN phone_required INTEGER DEFAULT 0")
        if "firewall_enabled" not in columns:
            conn.execute("ALTER TABLE settings ADD COLUMN firewall_enabled INTEGER DEFAULT 1")

    def _init_db(self) -> None:
        with self._conn_context() as conn:
            # Settings table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    chat_id INTEGER PRIMARY KEY,
                    welcome_enabled INTEGER DEFAULT 1,
                    captcha_enabled INTEGER DEFAULT 1,
                    link_filter_enabled INTEGER DEFAULT 1,
                    anti_flood_enabled INTEGER DEFAULT 1,
                    warn_limit INTEGER DEFAULT 3,
                    media_filter_enabled INTEGER DEFAULT 0,
                    sticker_filter_enabled INTEGER DEFAULT 0,
                    forward_filter_enabled INTEGER DEFAULT 0,
                    warn_penalty TEXT DEFAULT 'ban',
                    language_filter_enabled INTEGER DEFAULT 0,
                    group_profile TEXT DEFAULT 'standard',
                    phone_required INTEGER DEFAULT 0,
                    firewall_enabled INTEGER DEFAULT 1
                )
            """)
            # Warnings table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS warnings (
                    chat_id INTEGER,
                    user_id INTEGER,
                    warn_count INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                )
            """)
            # Muted users table (temp mutes)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS muted_users (
                    chat_id INTEGER,
                    user_id INTEGER,
                    unmute_time REAL,
                    PRIMARY KEY (chat_id, user_id)
                )
            """)
            # Seen users mapping (for resolving username to user_id)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS seen_users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    updated_at REAL,
                    reputation INTEGER DEFAULT 100
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_seen_users_username ON seen_users(username)")
            
            # Chat members join times
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chat_members (
                    chat_id INTEGER,
                    user_id INTEGER,
                    joined_at REAL,
                    PRIMARY KEY (chat_id, user_id)
                )
            """)
            
            # Crowd-sourced DM spam reports
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    chat_id INTEGER,
                    target_id INTEGER,
                    reporter_id INTEGER,
                    PRIMARY KEY (chat_id, target_id, reporter_id)
                )
            """)

            # Verified Users (Phone/Identity verification status)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS verified_users (
                    user_id INTEGER PRIMARY KEY,
                    phone_number TEXT,
                    country_code TEXT,
                    verified_at REAL
                )
            """)

            # User logs (name/username change tracer logs)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    event_type TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    timestamp REAL
                )
            """)

            # Firewall Blacklist
            conn.execute("""
                CREATE TABLE IF NOT EXISTS firewall_blacklist (
                    user_id INTEGER PRIMARY KEY,
                    reason TEXT,
                    added_at REAL
                )
            """)

            # Group Rules Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS rules (
                    chat_id INTEGER PRIMARY KEY,
                    rules_text TEXT
                )
            """)

            # Group Statistics Table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS stats (
                    chat_id INTEGER,
                    event_type TEXT,
                    count INTEGER DEFAULT 0,
                    PRIMARY KEY (chat_id, event_type)
                )
            """)
            
            # Run migrations to ensure any existing DB has all the tables and columns
            self._migrate_db(conn)

    def get_chat_settings(self, chat_id: int) -> Dict[str, Any]:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM settings WHERE chat_id = ?", (chat_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            
            # Insert default settings if not exists
            cursor.execute(
                """INSERT INTO settings 
                   (chat_id, welcome_enabled, captcha_enabled, link_filter_enabled, anti_flood_enabled, warn_limit, 
                    media_filter_enabled, sticker_filter_enabled, forward_filter_enabled, warn_penalty, language_filter_enabled,
                    group_profile, phone_required, firewall_enabled) 
                   VALUES (?, 1, 1, 1, 1, 3, 0, 0, 0, 'ban', 0, 'standard', 0, 1)""",
                (chat_id,)
            )
            return {
                "chat_id": chat_id,
                "welcome_enabled": 1,
                "captcha_enabled": 1,
                "link_filter_enabled": 1,
                "anti_flood_enabled": 1,
                "warn_limit": 3,
                "media_filter_enabled": 0,
                "sticker_filter_enabled": 0,
                "forward_filter_enabled": 0,
                "warn_penalty": "ban",
                "language_filter_enabled": 0,
                "group_profile": "standard",
                "phone_required": 0,
                "firewall_enabled": 1
            }

    def update_chat_setting(self, chat_id: int, setting_name: str, value: Any) -> None:
        allowed_settings = [
            "welcome_enabled",
            "captcha_enabled",
            "link_filter_enabled",
            "anti_flood_enabled",
            "warn_limit",
            "media_filter_enabled",
            "sticker_filter_enabled",
            "forward_filter_enabled",
            "warn_penalty",
            "language_filter_enabled",
            "group_profile",
            "phone_required",
            "firewall_enabled"
        ]
        if setting_name not in allowed_settings:
            raise ValueError(f"Invalid setting name: {setting_name}")

        self.get_chat_settings(chat_id)
        with self._conn_context() as conn:
            conn.execute(
                f"UPDATE settings SET {setting_name} = ? WHERE chat_id = ?",
                (value, chat_id)
            )

    def get_warnings(self, chat_id: int, user_id: int) -> int:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT warn_count FROM warnings WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            row = cursor.fetchone()
            return row["warn_count"] if row else 0

    def add_warning(self, chat_id: int, user_id: int) -> int:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT warn_count FROM warnings WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            row = cursor.fetchone()
            if row:
                new_count = row["warn_count"] + 1
                cursor.execute(
                    "UPDATE warnings SET warn_count = ? WHERE chat_id = ? AND user_id = ?",
                    (new_count, chat_id, user_id)
                )
            else:
                new_count = 1
                cursor.execute(
                    "INSERT INTO warnings (chat_id, user_id, warn_count) VALUES (?, ?, ?)",
                    (chat_id, user_id, new_count)
                )
            return new_count

    def remove_warning(self, chat_id: int, user_id: int) -> int:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT warn_count FROM warnings WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            row = cursor.fetchone()
            if row:
                new_count = max(0, row["warn_count"] - 1)
                cursor.execute(
                    "UPDATE warnings SET warn_count = ? WHERE chat_id = ? AND user_id = ?",
                    (new_count, chat_id, user_id)
                )
            else:
                new_count = 0
            return new_count

    def reset_warnings(self, chat_id: int, user_id: int) -> None:
        with self._conn_context() as conn:
            conn.execute("DELETE FROM warnings WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    def mute_user(self, chat_id: int, user_id: int, duration_seconds: Optional[int]) -> None:
        unmute_time = time.time() + duration_seconds if duration_seconds is not None else None
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO muted_users (chat_id, user_id, unmute_time) VALUES (?, ?, ?)",
                (chat_id, user_id, unmute_time)
            )

    def unmute_user(self, chat_id: int, user_id: int) -> None:
        with self._conn_context() as conn:
            conn.execute("DELETE FROM muted_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    def is_user_muted(self, chat_id: int, user_id: int) -> bool:
        unmute_time = None
        has_record = False
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT unmute_time FROM muted_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            row = cursor.fetchone()
            if row:
                has_record = True
                unmute_time = row["unmute_time"]
                
        if has_record:
            if unmute_time is None:
                return True
            if time.time() < unmute_time:
                return True
            else:
                self.unmute_user(chat_id, user_id)
        return False

    def get_expired_mutes(self) -> List[Tuple[int, int]]:
        now = time.time()
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT chat_id, user_id FROM muted_users WHERE unmute_time IS NOT NULL AND unmute_time <= ?", (now,))
            return [(row["chat_id"], row["user_id"]) for row in cursor.fetchall()]

    def record_user(self, user_id: int, username: Optional[str], full_name: str) -> None:
        username_lower = username.lower() if username else None
        now = time.time()
        with self._conn_context() as conn:
            # Trace username or name changes
            cursor = conn.cursor()
            cursor.execute("SELECT username, full_name FROM seen_users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row:
                old_username = row["username"]
                old_full_name = row["full_name"]
                
                if username_lower != old_username:
                    conn.execute(
                        "INSERT INTO user_logs (user_id, event_type, old_value, new_value, timestamp) VALUES (?, 'username_change', ?, ?, ?)",
                        (user_id, old_username, username_lower, now)
                    )
                if full_name != old_full_name:
                    conn.execute(
                        "INSERT INTO user_logs (user_id, event_type, old_value, new_value, timestamp) VALUES (?, 'name_change', ?, ?, ?)",
                        (user_id, old_full_name, full_name, now)
                    )

            conn.execute(
                """INSERT OR REPLACE INTO seen_users (user_id, username, full_name, updated_at, reputation)
                   VALUES (?, ?, ?, ?, COALESCE((SELECT reputation FROM seen_users WHERE user_id = ?), 100))""",
                (user_id, username_lower, full_name, now, user_id)
            )

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        username_clean = username.lstrip("@").lower()
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT user_id, full_name FROM seen_users WHERE username = ?",
                (username_clean,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    # Join Times
    def record_join(self, chat_id: int, user_id: int) -> None:
        now = time.time()
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO chat_members (chat_id, user_id, joined_at) VALUES (?, ?, ?)",
                (chat_id, user_id, now)
            )

    def get_join_time(self, chat_id: int, user_id: int) -> float:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT joined_at FROM chat_members WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            row = cursor.fetchone()
            if row:
                return row["joined_at"]
                
        now = time.time()
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO chat_members (chat_id, user_id, joined_at) VALUES (?, ?, ?)",
                (chat_id, user_id, now)
            )
        return now

    # Crowd-sourced reporting
    def add_report(self, chat_id: int, target_id: int, reporter_id: int) -> int:
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO reports (chat_id, target_id, reporter_id) VALUES (?, ?, ?)",
                (chat_id, target_id, reporter_id)
            )
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(DISTINCT reporter_id) as count FROM reports WHERE chat_id = ? AND target_id = ?",
                (chat_id, target_id)
            )
            row = cursor.fetchone()
            return row["count"] if row else 0

    def clear_reports(self, chat_id: int, target_id: int) -> None:
        with self._conn_context() as conn:
            conn.execute("DELETE FROM reports WHERE chat_id = ? AND target_id = ?", (chat_id, target_id))

    # Reputation scoring
    def update_reputation(self, user_id: int, delta: int) -> int:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT reputation FROM seen_users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            current = row["reputation"] if row and row["reputation"] is not None else 100
            new_rep = max(0, min(100, current + delta))
            
            conn.execute(
                """INSERT INTO seen_users (user_id, username, full_name, updated_at, reputation)
                   VALUES (?, NULL, 'Unknown User', ?, ?)
                   ON CONFLICT(user_id) DO UPDATE SET reputation = ?""",
                (user_id, time.time(), new_rep, new_rep)
            )
            return new_rep

    def get_reputation(self, user_id: int) -> int:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT reputation FROM seen_users WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            return row["reputation"] if row and row["reputation"] is not None else 100

    # User History / Tracing Logs
    def get_user_logs(self, user_id: int) -> List[Dict[str, Any]]:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT event_type, old_value, new_value, timestamp FROM user_logs WHERE user_id = ? ORDER BY timestamp DESC", (user_id,))
            return [dict(row) for row in cursor.fetchall()]

    # Verification status
    def is_user_verified(self, user_id: int) -> bool:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM verified_users WHERE user_id = ?", (user_id,))
            return cursor.fetchone() is not None

    def record_verification(self, user_id: int, phone: str, country: str) -> None:
        now = time.time()
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO verified_users (user_id, phone_number, country_code, verified_at) VALUES (?, ?, ?, ?)",
                (user_id, phone, country, now)
            )

    # Firewall Blacklist
    def is_user_blacklisted(self, user_id: int) -> bool:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM firewall_blacklist WHERE user_id = ?", (user_id,))
            return cursor.fetchone() is not None

    def blacklist_user(self, user_id: int, reason: str) -> None:
        now = time.time()
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO firewall_blacklist (user_id, reason, added_at) VALUES (?, ?, ?)",
                (user_id, reason, now)
            )

    def unblacklist_user(self, user_id: int) -> None:
        with self._conn_context() as conn:
            conn.execute("DELETE FROM firewall_blacklist WHERE user_id = ?", (user_id,))

    # Group Rules
    def get_rules(self, chat_id: int) -> Optional[str]:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT rules_text FROM rules WHERE chat_id = ?", (chat_id,))
            row = cursor.fetchone()
            return row["rules_text"] if row else None

    def set_rules(self, chat_id: int, rules_text: str) -> None:
        with self._conn_context() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO rules (chat_id, rules_text) VALUES (?, ?)",
                (chat_id, rules_text)
            )

    # Group Stats
    def increment_stat(self, chat_id: int, event_type: str, delta: int = 1) -> None:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT count FROM stats WHERE chat_id = ? AND event_type = ?", (chat_id, event_type))
            row = cursor.fetchone()
            if row:
                conn.execute(
                    "UPDATE stats SET count = count + ? WHERE chat_id = ? AND event_type = ?",
                    (delta, chat_id, event_type)
                )
            else:
                conn.execute(
                    "INSERT INTO stats (chat_id, event_type, count) VALUES (?, ?, ?)",
                    (chat_id, event_type, delta)
                )

    def get_stats(self, chat_id: int) -> Dict[str, int]:
        with self._conn_context() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT event_type, count FROM stats WHERE chat_id = ?", (chat_id,))
            return {row["event_type"]: row["count"] for row in cursor.fetchall()}
