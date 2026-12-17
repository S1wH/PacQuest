"""Content repository: reads all game data from SQLite, caches it in Redis."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

CACHE_TTL = 3600


@dataclass(frozen=True)
class Level:
    id: str
    index: int
    chapter: int
    number: int
    name_key: str
    maze: int
    ghosts: tuple[str, ...]
    speed: float
    power_time: float
    reward: int


@dataclass(frozen=True)
class Chapter:
    id: int
    name_key: str
    desc_key: str


@dataclass(frozen=True)
class Rarity:
    id: str
    name_key: str
    label_key: str
    color: tuple


@dataclass(frozen=True)
class EnemyType:
    id: str
    name_key: str
    color: tuple


@dataclass(frozen=True)
class Achievement:
    id: str
    name_key: str
    desc_key: str
    icon: str
    color: tuple
    reward: int
    trigger: str
    threshold: int
    hidden: bool = False


@dataclass(frozen=True)
class Effect:
    id: str
    name_key: str
    desc_key: str
    color: tuple


@dataclass(frozen=True)
class LevelBundle:
    """Everything a level needs, loaded once and cached in Redis."""

    level: Level
    maze_id: int
    maze_name: str
    maze_rows: tuple[str, ...]
    ghosts: tuple[EnemyType, ...]


def _color(value):
    if isinstance(value, str):
        value = json.loads(value)
    return tuple(int(v) for v in value)


class Content:
    def __init__(self, db, cache):
        self.db = db
        self.cache = cache
        self.translations: dict[str, dict] = {}
        self._load()

    # -- generic cached loaders --------------------------------------------
    def _cached(self, key, loader):
        data = self.cache.get_json(key)
        if data is None:
            data = loader()
            self.cache.set_json(key, data, CACHE_TTL)
        return data

    def _rows(self, sql, params=()):
        return self.db.conn.execute(sql, params).fetchall()

    # -- raw queries --------------------------------------------------------
    def _query_mazes(self):
        return [{"id": r["id"], "name": r["name"], "rows": json.loads(r["rows"])}
                for r in self._rows("SELECT * FROM maze_defs ORDER BY id")]

    def _query_chapters(self):
        return [{"id": r["id"], "name_key": r["name_key"], "desc_key": r["desc_key"]}
                for r in self._rows("SELECT * FROM chapter_defs ORDER BY sort")]

    def _query_rarities(self):
        return [{"id": r["id"], "name_key": r["name_key"], "label_key": r["label_key"],
                 "color": json.loads(r["color"])}
                for r in self._rows("SELECT * FROM rarity_defs ORDER BY sort")]

    def _query_enemies(self):
        return [{"id": r["id"], "name_key": r["name_key"], "color": json.loads(r["color"])}
                for r in self._rows("SELECT * FROM enemy_defs ORDER BY sort")]

    def _query_skins(self):
        return [{
            "id": r["id"], "name_key": r["name_key"], "price": r["price"],
            "rarity": r["rarity"], "speed": r["speed"],
            "color": json.loads(r["color"]), "accent": json.loads(r["accent"]),
            "style": r["style"], "unlock_achievement": r["unlock_achievement"],
            "effect": r["effect"], "effect_value": r["effect_value"],
        } for r in self._rows("SELECT * FROM skin_defs ORDER BY sort")]

    def _query_levels(self):
        enemies: dict[str, list[str]] = {}
        for r in self._rows("SELECT level_id, enemy_id FROM level_enemies ORDER BY level_id, position"):
            enemies.setdefault(r["level_id"], []).append(r["enemy_id"])
        return [{
            "id": r["id"], "index": r["sort"], "chapter": r["chapter"],
            "number": r["number"], "name_key": r["name_key"], "maze": r["maze_id"],
            "ghosts": enemies.get(r["id"], []), "speed": r["speed"],
            "power_time": r["power_time"], "reward": r["reward"],
        } for r in self._rows("SELECT * FROM level_defs ORDER BY sort")]

    def _query_achievements(self):
        return [{
            "id": r["id"], "name_key": r["name_key"], "desc_key": r["desc_key"],
            "icon": r["icon"], "color": json.loads(r["color"]), "reward": r["reward"],
            "trigger": r["trigger"], "threshold": r["threshold"],
            "hidden": bool(r["hidden"]),
        } for r in self._rows("SELECT * FROM achievement_defs ORDER BY sort")]

    def _query_effects(self):
        return [{"id": r["id"], "name_key": r["name_key"], "desc_key": r["desc_key"],
                 "color": json.loads(r["color"])}
                for r in self._rows("SELECT * FROM effect_defs ORDER BY sort")]

    # -- loading ------------------------------------------------------------
    def _load(self):
        self.mazes = self._cached("mazes:all", self._query_mazes)
        self.mazes_by_id = {m["id"]: m for m in self.mazes}

        self.chapters = [
            Chapter(id=d["id"], name_key=d["name_key"], desc_key=d["desc_key"])
            for d in self._cached("chapters:all", self._query_chapters)
        ]
        self.rarities = [
            Rarity(id=d["id"], name_key=d["name_key"], label_key=d["label_key"],
                   color=_color(d["color"]))
            for d in self._cached("rarities:all", self._query_rarities)
        ]
        self.rarities_by_id = {r.id: r for r in self.rarities}
        self.enemies = [
            EnemyType(id=d["id"], name_key=d["name_key"], color=_color(d["color"]))
            for d in self._cached("enemies:all", self._query_enemies)
        ]
        self.enemies_by_id = {e.id: e for e in self.enemies}
        self.skins = [
            dict(d, color=_color(d["color"]), accent=_color(d["accent"]))
            for d in self._cached("skins:all", self._query_skins)
        ]
        self.levels = [
            Level(id=d["id"], index=d["index"], chapter=d["chapter"], number=d["number"],
                  name_key=d["name_key"], maze=d["maze"], ghosts=tuple(d["ghosts"]),
                  speed=d["speed"], power_time=d["power_time"], reward=d["reward"])
            for d in self._cached("levels:all", self._query_levels)
        ]
        self.achievements = [
            Achievement(id=d["id"], name_key=d["name_key"], desc_key=d["desc_key"],
                        icon=d["icon"], color=_color(d["color"]), reward=d["reward"],
                        trigger=d["trigger"], threshold=d["threshold"],
                        hidden=d["hidden"])
            for d in self._cached("achievements:all", self._query_achievements)
        ]
        self.achievements_by_id = {a.id: a for a in self.achievements}
        self.effects = [
            Effect(id=d["id"], name_key=d["name_key"], desc_key=d["desc_key"],
                   color=_color(d["color"]))
            for d in self._cached("effects:all", self._query_effects)
        ]
        self.effects_by_id = {e.id: e for e in self.effects}

    # -- levels -------------------------------------------------------------
    def level(self, index: int) -> Level:
        return self.levels[max(0, min(index, len(self.levels) - 1))]

    def level_bundle(self, index: int) -> LevelBundle:
        """Load a level (with maze and enemies) from cache or SQLite."""
        level = self.level(index)
        key = f"level:{level.id}"
        data = self.cache.get_json(key)
        if data is None:
            maze = self.mazes_by_id[level.maze]
            ghosts = [self.enemies_by_id[e] for e in level.ghosts if e in self.enemies_by_id]
            data = {
                "level": asdict(level),
                "maze": {"id": maze["id"], "name": maze["name"], "rows": maze["rows"]},
                "ghosts": [{"id": g.id, "name_key": g.name_key, "color": list(g.color)}
                           for g in ghosts],
            }
            self.cache.set_json(key, data, CACHE_TTL)
        ld = data["level"]
        cached_level = Level(
            id=ld["id"], index=ld["index"], chapter=ld["chapter"], number=ld["number"],
            name_key=ld["name_key"], maze=ld["maze"], ghosts=tuple(ld["ghosts"]),
            speed=ld["speed"], power_time=ld["power_time"], reward=ld["reward"],
        )
        ghosts = tuple(
            EnemyType(id=g["id"], name_key=g["name_key"], color=_color(g["color"]))
            for g in data["ghosts"]
        )
        return LevelBundle(
            level=cached_level, maze_id=data["maze"]["id"], maze_name=data["maze"]["name"],
            maze_rows=tuple(data["maze"]["rows"]), ghosts=ghosts,
        )

    def levels_of_chapter(self, chapter: int):
        return [l for l in self.levels if l.chapter == chapter]

    def chapter(self, chapter_id: int) -> Chapter:
        for chapter in self.chapters:
            if chapter.id == chapter_id:
                return chapter
        return self.chapters[0]

    def chapter_progress(self, chapter_id: int):
        levels = self.levels_of_chapter(chapter_id)
        done = sum(1 for lvl in levels if self.db.is_level_completed(lvl.id))
        return done, len(levels)

    def level_unlocked(self, index: int) -> bool:
        if index <= 0:
            return True
        if index >= len(self.levels):
            return False
        return self.db.is_level_completed(self.levels[index - 1].id)

    def chapter_unlocked(self, chapter_id: int) -> bool:
        levels = self.levels_of_chapter(chapter_id)
        return bool(levels) and self.level_unlocked(levels[0].index)

    # -- skins / enemies / text --------------------------------------------
    def skin(self, skin_id: str) -> dict:
        for skin in self.skins:
            if skin["id"] == skin_id:
                return skin
        return self.skins[0]

    @property
    def classic_skin(self) -> dict:
        return self.skin("classic")

    def rarity(self, rarity_id: str) -> Rarity:
        return self.rarities_by_id.get(rarity_id, self.rarities[0])

    @property
    def rarity_ids(self):
        return [r.id for r in self.rarities]

    def enemy(self, enemy_id: str) -> EnemyType | None:
        return self.enemies_by_id.get(enemy_id)

    def enemy_color(self, enemy_id: str):
        enemy = self.enemies_by_id.get(enemy_id)
        return enemy.color if enemy else (255, 255, 255)

    def achievement(self, achievement_id: str):
        return self.achievements_by_id.get(achievement_id)

    def effect(self, effect_id: str | None):
        if not effect_id:
            return None
        return self.effects_by_id.get(effect_id)

    def translate(self, lang: str, key: str, **kwargs) -> str:
        table = self.translations.get(lang)
        if table is None:
            table = self.cache.get_json(f"i18n:{lang}")
            if table is None:
                table = {r["key"]: r["value"]
                         for r in self._rows("SELECT key, value FROM translations WHERE lang = ?", (lang,))}
                self.cache.set_json(f"i18n:{lang}", table, CACHE_TTL)
            self.translations[lang] = table
        value = table.get(key, key)
        if kwargs:
            try:
                value = value.format(**kwargs)
            except (KeyError, IndexError):
                pass
        return value
