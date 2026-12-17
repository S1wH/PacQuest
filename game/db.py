"""SQLite persistence: settings, accounts, progress, wallet, skins, achievements."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import shutil
from pathlib import Path

from . import loader

DEFAULT_SETTINGS = {
    "language": "ru",
    "brightness": "100",
    "music": "60",
    "sfx": "80",
    "display": "auto",
}

STARTING_CRYSTALS = 20
PBKDF2_ITERATIONS = 120_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Players ----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS accounts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    salt          TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login    TEXT
);
CREATE TABLE IF NOT EXISTS account_profile (
    account_id    INTEGER PRIMARY KEY,
    crystals      INTEGER NOT NULL DEFAULT 0,
    selected_skin TEXT NOT NULL DEFAULT 'classic'
);
CREATE TABLE IF NOT EXISTS account_skins (
    account_id INTEGER NOT NULL,
    skin_id    TEXT NOT NULL,
    PRIMARY KEY (account_id, skin_id)
);
CREATE TABLE IF NOT EXISTS account_progress (
    account_id INTEGER NOT NULL,
    level_id   TEXT NOT NULL,
    completed  INTEGER NOT NULL DEFAULT 0,
    best_score INTEGER NOT NULL DEFAULT 0,
    clears     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, level_id)
);
CREATE TABLE IF NOT EXISTS account_stats (
    account_id INTEGER NOT NULL,
    key        TEXT NOT NULL,
    value      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (account_id, key)
);
CREATE TABLE IF NOT EXISTS account_achievements (
    account_id     INTEGER NOT NULL,
    achievement_id TEXT NOT NULL,
    unlocked_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (account_id, achievement_id)
);

-- Content (filled by game.loader from content/*.json) -----------------------
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS maze_defs (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    rows TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS level_defs (
    id         TEXT PRIMARY KEY,
    chapter    INTEGER NOT NULL,
    number     INTEGER NOT NULL,
    name_key   TEXT NOT NULL,
    maze_id    INTEGER NOT NULL,
    speed      REAL NOT NULL,
    power_time REAL NOT NULL,
    reward     INTEGER NOT NULL,
    sort       INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS level_enemies (
    level_id  TEXT NOT NULL,
    position  INTEGER NOT NULL,
    enemy_id  TEXT NOT NULL,
    PRIMARY KEY (level_id, position)
);
CREATE TABLE IF NOT EXISTS enemy_defs (
    id       TEXT PRIMARY KEY,
    name_key TEXT NOT NULL,
    color    TEXT NOT NULL,
    sort     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS chapter_defs (
    id       INTEGER PRIMARY KEY,
    name_key TEXT NOT NULL,
    desc_key TEXT NOT NULL,
    sort     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS skin_defs (
    id       TEXT PRIMARY KEY,
    name_key TEXT NOT NULL,
    price    INTEGER NOT NULL,
    rarity   TEXT NOT NULL,
    speed    REAL NOT NULL,
    color    TEXT NOT NULL,
    accent   TEXT NOT NULL,
    style    TEXT NOT NULL,
    sort     INTEGER NOT NULL,
    unlock_achievement TEXT,
    effect   TEXT,
    effect_value REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS rarity_defs (
    id        TEXT PRIMARY KEY,
    name_key  TEXT NOT NULL,
    label_key TEXT NOT NULL,
    color     TEXT NOT NULL,
    sort      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS effect_defs (
    id       TEXT PRIMARY KEY,
    name_key TEXT NOT NULL,
    desc_key TEXT NOT NULL,
    color    TEXT NOT NULL,
    sort     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS achievement_defs (
    id        TEXT PRIMARY KEY,
    name_key  TEXT NOT NULL,
    desc_key  TEXT NOT NULL,
    icon      TEXT NOT NULL,
    color     TEXT NOT NULL,
    reward    INTEGER NOT NULL,
    trigger   TEXT NOT NULL,
    threshold INTEGER NOT NULL,
    sort      INTEGER NOT NULL,
    hidden    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS translations (
    lang  TEXT NOT NULL,
    key   TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (lang, key)
);
"""


class SaveDB:
    """Thin SQLite wrapper used by the whole game."""

    def __init__(self, path: str | Path | None = None):
        if path is None:
            path = Path(__file__).resolve().parent.parent / "save.db"
        self.path = Path(path)
        existed = self.path.exists() and self.path.stat().st_size > 0
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if existed:
            # cheap safety net: keep one backup from before this launch
            try:
                shutil.copy2(self.path, self.path.with_name(self.path.name + ".bak"))
            except OSError:
                pass
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self._migrate_columns()
        self._seed_defaults()
        # Loader: if the DB file was missing/empty (or content is stale),
        # insert every maze, level, enemy, skin, rarity, chapter, achievement
        # and translation.
        self.content_hash = loader.ensure_content(self.conn, database_was_new=not existed)
        self.was_new = not existed
        self.account_id: int | None = None
        self.conn.commit()

    def _seed_defaults(self) -> None:
        for key, value in DEFAULT_SETTINGS.items():
            self.conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (key, value))

    def _migrate_columns(self) -> None:
        """Add columns introduced by newer content versions."""
        def columns(table):
            return {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
        if "unlock_achievement" not in columns("skin_defs"):
            self.conn.execute("ALTER TABLE skin_defs ADD COLUMN unlock_achievement TEXT")
        if "effect" not in columns("skin_defs"):
            self.conn.execute("ALTER TABLE skin_defs ADD COLUMN effect TEXT")
        if "effect_value" not in columns("skin_defs"):
            self.conn.execute(
                "ALTER TABLE skin_defs ADD COLUMN effect_value REAL NOT NULL DEFAULT 0")
        if "hidden" not in columns("achievement_defs"):
            self.conn.execute(
                "ALTER TABLE achievement_defs ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")

    # -- meta ---------------------------------------------------------------
    def get_meta(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))
        self.conn.commit()

    # -- accounts -----------------------------------------------------------
    @staticmethod
    def _hash_password(password: str, salt_hex: str) -> str:
        salt = bytes.fromhex(salt_hex)
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                  PBKDF2_ITERATIONS).hex()

    def account_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) AS n FROM accounts").fetchone()["n"])

    def account_names(self, limit: int | None = None) -> list[str]:
        rows = self.conn.execute(
            "SELECT username FROM accounts "
            "ORDER BY COALESCE(last_login, created_at) DESC, username COLLATE NOCASE")
        names = [r["username"] for r in rows]
        return names[:limit] if limit else names

    def account_exists(self, username: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM accounts WHERE username = ?", (username.strip(),)).fetchone()
        return row is not None

    def account_name(self) -> str:
        if self.account_id is None:
            return ""
        row = self.conn.execute(
            "SELECT username FROM accounts WHERE id = ?", (self.account_id,)).fetchone()
        return row["username"] if row else ""

    def _default_skin(self) -> str:
        row = self.conn.execute(
            "SELECT id FROM skin_defs ORDER BY sort LIMIT 1").fetchone()
        return row["id"] if row else "classic"

    def _init_account(self, account_id: int) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO account_profile(account_id, crystals, selected_skin) "
            "VALUES (?, ?, ?)", (account_id, STARTING_CRYSTALS, self._default_skin()))
        self.conn.execute(
            "INSERT OR IGNORE INTO account_skins(account_id, skin_id) VALUES (?, ?)",
            (account_id, self._default_skin()))
        self.conn.commit()

    def create_account(self, username: str, password: str) -> int:
        username = username.strip()
        if not username:
            raise ValueError("empty username")
        salt = secrets.token_hex(16)
        digest = self._hash_password(password, salt)
        try:
            cur = self.conn.execute(
                "INSERT INTO accounts(username, password_hash, salt) VALUES (?, ?, ?)",
                (username, digest, salt))
        except sqlite3.IntegrityError as exc:
            raise ValueError("username exists") from exc
        self.conn.commit()
        account_id = int(cur.lastrowid)
        self._init_account(account_id)
        self._claim_legacy(account_id)
        self.login(account_id)
        return account_id

    def authenticate(self, username: str, password: str) -> int | None:
        row = self.conn.execute(
            "SELECT * FROM accounts WHERE username = ?", (username.strip(),)).fetchone()
        if row is None:
            return None
        digest = self._hash_password(password, row["salt"])
        if hmac.compare_digest(digest, row["password_hash"]):
            return int(row["id"])
        return None

    def login(self, account_id: int) -> None:
        self.account_id = account_id
        self._init_account(account_id)
        self.conn.execute(
            "UPDATE accounts SET last_login = CURRENT_TIMESTAMP WHERE id = ?", (account_id,))
        row = self.conn.execute(
            "SELECT username FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row:
            self.set_meta("last_account", row["username"])
        self.conn.commit()

    def logout(self) -> None:
        self.account_id = None

    def _claim_legacy(self, account_id: int) -> None:
        """Move data from the old single-player tables into the first account."""
        if self.get_meta("legacy_claimed"):
            return
        tables = {r["name"] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"profile", "progress", "skins"} <= tables:
            return
        with self.conn:
            profile = self.conn.execute(
                "SELECT crystals, selected_skin FROM profile WHERE id = 1").fetchone()
            if profile:
                self.conn.execute(
                    "UPDATE account_profile SET crystals = ?, selected_skin = ? "
                    "WHERE account_id = ?",
                    (profile["crystals"], profile["selected_skin"], account_id))
            for row in self.conn.execute("SELECT skin_id FROM skins WHERE owned = 1"):
                self.conn.execute(
                    "INSERT OR IGNORE INTO account_skins(account_id, skin_id) VALUES (?, ?)",
                    (account_id, row["skin_id"]))
            for row in self.conn.execute("SELECT * FROM progress"):
                self.conn.execute(
                    "INSERT OR IGNORE INTO account_progress(account_id, level_id, completed, "
                    "best_score, clears) VALUES (?, ?, ?, ?, ?)",
                    (account_id, row["level_id"], row["completed"], row["best_score"],
                     row["clears"]))
            self.conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES ('legacy_claimed', '1')")

    def _aid(self) -> int:
        if self.account_id is None:
            raise RuntimeError("No account is logged in")
        return self.account_id

    def all_accounts(self):
        """Hall of fame: every account with aggregate stats."""
        rows = self.conn.execute(
            """
            SELECT a.id, a.username,
                   COALESCE(p.crystals, 0) AS crystals,
                   COALESCE((SELECT SUM(best_score) FROM account_progress
                             WHERE account_id = a.id), 0) AS total_score,
                   COALESCE((SELECT COUNT(*) FROM account_progress
                             WHERE account_id = a.id AND completed = 1), 0) AS levels_done,
                   COALESCE((SELECT COUNT(*) FROM account_achievements
                             WHERE account_id = a.id), 0) AS achievements
            FROM accounts a
            LEFT JOIN account_profile p ON p.account_id = a.id
            ORDER BY total_score DESC, levels_done DESC, crystals DESC,
                     a.username COLLATE NOCASE
            """
        ).fetchall()
        return [dict(r) for r in rows]

    # Settings --------------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
        self.conn.commit()

    # Wallet ----------------------------------------------------------------
    def get_crystals(self) -> int:
        row = self.conn.execute(
            "SELECT crystals FROM account_profile WHERE account_id = ?", (self._aid(),)).fetchone()
        return int(row["crystals"]) if row else 0

    def add_crystals(self, amount: int) -> int:
        self.conn.execute(
            "UPDATE account_profile SET crystals = MAX(0, crystals + ?) WHERE account_id = ?",
            (int(amount), self._aid()))
        self.conn.commit()
        return self.get_crystals()

    def spend_crystals(self, amount: int) -> bool:
        if amount > self.get_crystals():
            return False
        self.conn.execute(
            "UPDATE account_profile SET crystals = crystals - ? WHERE account_id = ?",
            (int(amount), self._aid()))
        self.conn.commit()
        return True

    # Skins -----------------------------------------------------------------
    def is_skin_owned(self, skin_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM account_skins WHERE account_id = ? AND skin_id = ?",
            (self._aid(), skin_id)).fetchone()
        return row is not None

    def own_skin(self, skin_id: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO account_skins(account_id, skin_id) VALUES (?, ?)",
            (self._aid(), skin_id))
        self.conn.commit()

    def owned_skin_count(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM account_skins WHERE account_id = ?",
            (self._aid(),)).fetchone()
        return int(row["n"]) if row else 0

    def selected_skin(self) -> str:
        row = self.conn.execute(
            "SELECT selected_skin FROM account_profile WHERE account_id = ?",
            (self._aid(),)).fetchone()
        return row["selected_skin"] if row else self._default_skin()

    def select_skin(self, skin_id: str) -> None:
        self.conn.execute(
            "UPDATE account_profile SET selected_skin = ? WHERE account_id = ?",
            (skin_id, self._aid()))
        self.conn.commit()

    # Stats / achievements --------------------------------------------------
    def get_stat(self, key: str) -> int:
        row = self.conn.execute(
            "SELECT value FROM account_stats WHERE account_id = ? AND key = ?",
            (self._aid(), key)).fetchone()
        return int(row["value"]) if row else 0

    def bump_stat(self, key: str, amount: int = 1) -> int:
        self.conn.execute(
            "INSERT INTO account_stats(account_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(account_id, key) DO UPDATE SET value = value + excluded.value",
            (self._aid(), key, int(amount)))
        self.conn.commit()
        return self.get_stat(key)

    def set_stat(self, key: str, value: int) -> None:
        self.conn.execute(
            "INSERT INTO account_stats(account_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(account_id, key) DO UPDATE SET value = excluded.value",
            (self._aid(), key, int(value)))
        self.conn.commit()

    def has_achievement(self, achievement_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM account_achievements WHERE account_id = ? AND achievement_id = ?",
            (self._aid(), achievement_id)).fetchone()
        return row is not None

    def unlock_achievement(self, achievement_id: str) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO account_achievements(account_id, achievement_id) "
            "VALUES (?, ?)", (self._aid(), achievement_id))
        self.conn.commit()
        return cur.rowcount > 0

    def unlocked_achievement_ids(self) -> set[str]:
        rows = self.conn.execute(
            "SELECT achievement_id FROM account_achievements WHERE account_id = ?",
            (self._aid(),))
        return {r["achievement_id"] for r in rows}

    # Progress --------------------------------------------------------------
    def level_progress(self, level_id: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM account_progress WHERE account_id = ? AND level_id = ?",
            (self._aid(), level_id)).fetchone()

    def is_level_completed(self, level_id: str) -> bool:
        row = self.level_progress(level_id)
        return bool(row and row["completed"])

    def completed_count(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM account_progress WHERE account_id = ? AND completed = 1",
            (self._aid(),)).fetchone()
        return int(row["n"]) if row else 0

    def best_score(self, level_id: str) -> int:
        row = self.level_progress(level_id)
        return int(row["best_score"]) if row else 0

    def record_level(self, level_id: str, score: int) -> tuple[bool, int]:
        """Store a finished run. Returns (first_clear, best_score)."""
        row = self.level_progress(level_id)
        first = not (row and row["completed"])
        if row is None:
            self.conn.execute(
                "INSERT INTO account_progress(account_id, level_id, completed, best_score, clears) "
                "VALUES (?, ?, 1, ?, 1)", (self._aid(), level_id, int(score)))
        else:
            self.conn.execute(
                "UPDATE account_progress SET completed = 1, clears = clears + 1, "
                "best_score = MAX(best_score, ?) WHERE account_id = ? AND level_id = ?",
                (int(score), self._aid(), level_id))
        self.conn.commit()
        return first, self.best_score(level_id)

    def total_clears(self) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(clears), 0) AS n FROM account_progress WHERE account_id = ?",
            (self._aid(),)).fetchone()
        return int(row["n"]) if row else 0

    def total_best_score(self) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(SUM(best_score), 0) AS n FROM account_progress "
            "WHERE account_id = ? AND completed = 1", (self._aid(),)).fetchone()
        return int(row["n"]) if row else 0

    def close(self) -> None:
        self.conn.close()
