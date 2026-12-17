"""Content loader: keeps the SQLite content tables in sync with ``content/*.json``.

The loader checks whether the database file exists / has content and inserts
everything (mazes, levels, enemies, skins, rarities, chapters, translations)
when needed.  It can also be run manually::

    python -m game.loader            # ensure the default save.db is seeded
    python -m game.loader --force    # re-seed even if the hash matches
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"
CONTENT_FILES = ("mazes", "levels", "skins", "enemies", "chapters", "rarities",
                 "achievements", "effects", "translations")
SEED_VERSION = 3

CONTENT_TABLES = (
    "maze_defs",
    "level_defs",
    "level_enemies",
    "enemy_defs",
    "chapter_defs",
    "skin_defs",
    "rarity_defs",
    "achievement_defs",
    "effect_defs",
    "translations",
)


def content_path(name: str) -> Path:
    return CONTENT_DIR / f"{name}.json"


def load_json(name: str):
    with open(content_path(name), encoding="utf-8") as fh:
        return json.load(fh)


def content_hash() -> str:
    digest = hashlib.sha256()
    for name in CONTENT_FILES:
        digest.update(content_path(name).read_bytes())
    return digest.hexdigest()


def content_counts(conn: sqlite3.Connection):
    return conn.execute(
        "SELECT (SELECT COUNT(*) FROM level_defs), (SELECT COUNT(*) FROM skin_defs), "
        "(SELECT COUNT(*) FROM maze_defs), (SELECT COUNT(*) FROM translations)"
    ).fetchone()


def content_ready(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key = 'content_hash'").fetchone()
    counts = content_counts(conn)
    return bool(row) and all(counts) and row[0] == content_hash()


def ensure_content(conn: sqlite3.Connection, force: bool = False,
                   database_was_new: bool = False) -> str:
    """Seed the DB if the file/content is missing or stale. Returns the hash."""
    digest = content_hash()
    if force or database_was_new or not content_ready(conn):
        seed_content(conn, digest)
    return digest


def seed_content(conn: sqlite3.Connection, digest: str | None = None) -> str:
    digest = digest or content_hash()
    mazes = load_json("mazes")
    levels = load_json("levels")
    skins = load_json("skins")
    enemies = load_json("enemies")
    chapters = load_json("chapters")
    rarities = load_json("rarities")
    achievements = load_json("achievements")
    effects = load_json("effects")
    translations = load_json("translations")

    with conn:
        for table in CONTENT_TABLES:
            conn.execute(f"DELETE FROM {table}")

        conn.executemany(
            "INSERT INTO maze_defs(id, name, rows) VALUES (?, ?, ?)",
            [(m["id"], m["name"], json.dumps(m["rows"])) for m in mazes],
        )
        conn.executemany(
            "INSERT INTO level_defs(id, chapter, number, name_key, maze_id, speed, "
            "power_time, reward, sort) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(l["id"], l["chapter"], l["number"], l["name_key"], l["maze_id"],
              l["speed"], l["power_time"], l["reward"], l["sort"]) for l in levels],
        )
        conn.executemany(
            "INSERT INTO level_enemies(level_id, position, enemy_id) VALUES (?, ?, ?)",
            [(l["id"], pos, enemy) for l in levels for pos, enemy in enumerate(l["enemies"])],
        )
        conn.executemany(
            "INSERT INTO enemy_defs(id, name_key, color, sort) VALUES (?, ?, ?, ?)",
            [(e["id"], e["name_key"], json.dumps(e["color"]), e["sort"]) for e in enemies],
        )
        conn.executemany(
            "INSERT INTO chapter_defs(id, name_key, desc_key, sort) VALUES (?, ?, ?, ?)",
            [(c["id"], c["name_key"], c["desc_key"], c["sort"]) for c in chapters],
        )
        conn.executemany(
            "INSERT INTO skin_defs(id, name_key, price, rarity, speed, color, accent, "
            "style, sort, unlock_achievement, effect, effect_value) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(s["id"], s["name_key"], s["price"], s["rarity"], s["speed"],
              json.dumps(s["color"]), json.dumps(s["accent"]), s["style"], s["sort"],
              s.get("unlock_achievement"), s.get("effect"),
              s.get("effect_value", 0)) for s in skins],
        )
        conn.executemany(
            "INSERT INTO rarity_defs(id, name_key, label_key, color, sort) "
            "VALUES (?, ?, ?, ?, ?)",
            [(r["id"], r["name_key"], r["label_key"], json.dumps(r["color"]), r["sort"])
             for r in rarities],
        )
        conn.executemany(
            "INSERT INTO achievement_defs(id, name_key, desc_key, icon, color, reward, "
            "trigger, threshold, sort, hidden) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(a["id"], a["name_key"], a["desc_key"], a["icon"], json.dumps(a["color"]),
              a["reward"], a["trigger"], a["threshold"], a["sort"],
              1 if a.get("hidden") else 0) for a in achievements],
        )
        conn.executemany(
            "INSERT INTO effect_defs(id, name_key, desc_key, color, sort) "
            "VALUES (?, ?, ?, ?, ?)",
            [(e["id"], e["name_key"], e["desc_key"], json.dumps(e["color"]), e["sort"])
             for e in effects],
        )
        conn.executemany(
            "INSERT INTO translations(lang, key, value) VALUES (?, ?, ?)",
            [(lang, key, value) for lang, table in translations.items()
             for key, value in table.items()],
        )
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('content_hash', ?)", (digest,))
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('seed_version', ?)",
            (str(SEED_VERSION),))
    return digest


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Seed PAC QUEST content into SQLite")
    parser.add_argument("--db", default=None, help="path to save.db")
    parser.add_argument("--force", action="store_true", help="re-seed even if up to date")
    args = parser.parse_args(argv)

    from .db import SaveDB  # local import: db imports the loader

    db = SaveDB(args.db)
    if args.force:
        seed_content(db.conn)
        db.conn.commit()
    counts = content_counts(db.conn)
    print(f"DB: {db.path}")
    print(f"content hash: {db.content_hash[:16]}...")
    print(f"levels={counts[0]} skins={counts[1]} mazes={counts[2]} translations={counts[3]}")
    db.close()


if __name__ == "__main__":
    main()
