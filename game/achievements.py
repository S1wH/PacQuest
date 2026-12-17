"""Achievement checks, rewards and achievement-locked skins."""

from __future__ import annotations


class AchievementSystem:
    def __init__(self, app):
        self.app = app

    # -- metrics ------------------------------------------------------------
    def metrics(self, run: dict | None = None) -> dict:
        db = self.app.db
        content = self.app.content
        run = run or {}
        chapters_done = 0
        for chapter in content.chapters:
            levels = content.levels_of_chapter(chapter.id)
            if levels and all(db.is_level_completed(lvl.id) for lvl in levels):
                chapters_done += 1
            else:
                break
        owned = db.owned_skin_count()
        return {
            "clears": db.completed_count(),
            "ghosts": db.get_stat("ghosts_eaten"),
            "combo": run.get("max_combo", 0),
            "no_death": 1 if run.get("no_death") else 0,
            "chapter": chapters_done,
            "skins": owned,
            "skins_all": 1 if owned >= len(content.skins) else 0,
            "crystals": db.get_crystals(),
            "score": run.get("score", 0),
            "boss": 1 if db.is_level_completed(content.levels[-1].id) else 0,
            "fruit_total": db.get_stat("fruit_eaten"),
            "deaths_total": db.get_stat("deaths"),
            "skin_speed": int(run.get("skin_speed", 0)),
            "last_life": int(run.get("last_life", 0)),
            "powerfree": int(run.get("powerfree", 0)),
            "score_total": db.total_best_score(),
            "no_death_streak": db.get_stat("no_death_streak"),
        }

    # -- unlocking ----------------------------------------------------------
    def _grant_skins(self, achievement_id: str) -> None:
        db = self.app.db
        for skin in self.app.content.skins:
            if skin.get("unlock_achievement") == achievement_id and not db.is_skin_owned(skin["id"]):
                db.own_skin(skin["id"])
                self.app.notify_skin(skin)

    def _unlock(self, achievement) -> bool:
        if not self.app.db.unlock_achievement(achievement.id):
            return False
        self.app.db.add_crystals(achievement.reward)
        self.app.notify_achievement(achievement)
        self._grant_skins(achievement.id)
        return True

    def sync_skins(self) -> None:
        """Grant skins for achievements unlocked earlier (migration/safety)."""
        if self.app.db.account_id is None:
            return
        unlocked = self.app.db.unlocked_achievement_ids()
        for skin in self.app.content.skins:
            requirement = skin.get("unlock_achievement")
            if requirement and requirement in unlocked and not self.app.db.is_skin_owned(skin["id"]):
                self.app.db.own_skin(skin["id"])

    def check(self, run: dict | None = None):
        """Unlock every achievement whose condition is met. Returns new ones."""
        if self.app.db.account_id is None:
            return []
        unlocked = []
        # A few passes: rewards/skins from one achievement can satisfy another
        # (e.g. owning every skin, or the "all achievements" meta one).
        for _ in range(3):
            metrics = self.metrics(run)
            gained = False
            for achievement in self.app.content.achievements:
                if achievement.trigger == "achievements":
                    continue
                if metrics.get(achievement.trigger, 0) >= achievement.threshold:
                    if self._unlock(achievement):
                        unlocked.append(achievement)
                        gained = True
            total = len(self.app.db.unlocked_achievement_ids())
            for achievement in self.app.content.achievements:
                if achievement.trigger != "achievements":
                    continue
                if total >= achievement.threshold and self._unlock(achievement):
                    unlocked.append(achievement)
                    gained = True
            if not gained:
                break
        if unlocked:
            self.app.audio.play("achievement")
        return unlocked
