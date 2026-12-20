"""The actual Pac-Man gameplay scene: state machine, collisions, HUD."""

from __future__ import annotations

import math

import pygame

from .assets import (dim_text_layer, draw_fruit, draw_ghost, draw_life, draw_pacman,
                     draw_pellet, draw_power, text)
from .constants import *
from .entities import Ghost, Pacman
from .mazes import Maze
from .ui import pixel_panel

_KEYMAP = {
    pygame.K_UP: UP, pygame.K_w: UP,
    pygame.K_DOWN: DOWN, pygame.K_s: DOWN,
    pygame.K_LEFT: LEFT, pygame.K_a: LEFT,
    pygame.K_RIGHT: RIGHT, pygame.K_d: RIGHT,
}


class GameScene:
    def __init__(self, app, level_index: int):
        self.app = app
        self.level_index = max(0, min(level_index, len(app.content.levels) - 1))
        self.level = app.content.levels[self.level_index]
        # Level is loaded once and cached in Redis (maze, enemies, tuning).
        self.bundle = app.content.level_bundle(self.level_index)
        self.maze = Maze(self.bundle.maze_rows)
        self.bg = self.maze.background()
        self.skin = app.content.skin(app.db.selected_skin())
        self.time = 0.0
        self.score = 0
        self._setup_skin_effects()
        self.lives = self.start_lives
        self.best = app.db.best_score(self.level.id)
        self.popups: list[dict] = []
        self.reward = 0
        self.new_record = False
        self.max_combo = 0
        self.deaths = 0
        self.unlocked_achievements = []
        self.prev_state = "playing"
        self.eaten_count = 0
        self.power_eaten = 0
        self.fruit_spawned = 0
        self.fruit = None
        self._reset_actors()
        self.state = "ready"
        self.timer = 2.2
        self.overlay_sel = 0
        self._overlay_rects = []
        self.app.audio.play_music("game")
        self.app.audio.play("ready")

    # -- setup --------------------------------------------------------------
    def _setup_skin_effects(self):
        """Passive bonuses of the equipped skin."""
        self.skin_effect = self.skin.get("effect")
        value = float(self.skin.get("effect_value") or 0)
        self.score_mult = 1.0
        self.combo_base = 200
        self.fright_bonus = 0.0
        self.burst_bonus = 0.0
        self.burst_timer = 0.0
        self.ghost_speed_scale = 1.0
        self.magnet = False
        self.phase_seconds = 0.0
        self.phase_timer = 0.0
        self.shield_charges = 0
        self.revive_charges = 0
        self.invuln = 0.0
        self.start_lives = START_LIVES
        effect = self.skin_effect
        if effect == "score_up":
            self.score_mult = 1.0 + value / 100.0
        elif effect == "combo_x2":
            self.combo_base = int(200 * value)
        elif effect == "fright_plus":
            self.fright_bonus = value
        elif effect == "speed_burst":
            self.burst_bonus = value / 100.0
        elif effect == "ghost_slow":
            self.ghost_speed_scale = max(0.5, 1.0 - value / 100.0)
        elif effect == "pellet_magnet":
            self.magnet = True
        elif effect == "phase":
            self.phase_seconds = value
        elif effect == "shield":
            self.shield_charges = 1
        elif effect == "revive":
            self.revive_charges = 1
        self.effect = self.app.content.effect(effect)

    def _make_ghosts(self):
        ghosts = []
        speed = self.level.speed * self.ghost_speed_scale
        for i, enemy in enumerate(self.bundle.ghosts):
            slot = (11.5 + (i % 6), 10.5)
            ghosts.append(Ghost(enemy.id, slot, speed, 0.8 + i * 1.6, i))
        return ghosts

    def _reset_actors(self):
        self.pacman = Pacman(self.skin)
        self.ghosts = self._make_ghosts()
        self.fright = 0.0
        self.combo = 0
        self.mode_index = 0
        self.mode, dur = MODE_SCHEDULE[0]
        self.mode_timer = dur
        self.fruit = None
        self.burst_timer = 0.0
        self.phase_timer = 0.0
        self.invuln = 0.0

    def _respawn(self):
        self._reset_actors()
        self.state = "ready"
        self.timer = 1.6
        self.app.audio.play("ready")

    # -- input --------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            for i, rect in enumerate(self._overlay_rects):
                if rect.collidepoint(event.pos):
                    self.overlay_sel = i
                    break
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            options = self._options()
            for i, rect in enumerate(self._overlay_rects):
                if rect.collidepoint(event.pos) and i < len(options):
                    self.overlay_sel = i
                    self.app.audio.play("menu_select")
                    self._activate(options[i][1])
                    break
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if self.state in ("playing", "ready"):
            if k == pygame.K_ESCAPE:
                self.prev_state = self.state
                self.state = "paused"
                self.overlay_sel = 0
                return
            if k in _KEYMAP:
                self.pacman.want = _KEYMAP[k]
        elif self.state == "paused":
            if k == pygame.K_ESCAPE:
                self.state = self.prev_state
                return
            self._menu_key(k)
        elif self.state in ("clear", "game_over"):
            self._menu_key(k)

    def _options(self):
        if self.state == "paused":
            return [("resume", "resume"), ("restart", "restart"), ("menu", "menu")]
        if self.state == "clear":
            opts = []
            if self.level_index == len(self.app.content.levels) - 1:
                opts.append(("epilogue", "epilogue"))
            elif self.level_index + 1 < len(self.app.content.levels):
                opts.append(("next_level", "next"))
            opts.append(("retry", "retry"))
            opts.append(("menu", "menu"))
            return opts
        if self.state == "game_over":
            return [("retry", "retry"), ("menu", "menu")]
        return []

    def _menu_key(self, k):
        opts = self._options()
        if not opts:
            return
        if k in (pygame.K_UP, pygame.K_w):
            self.overlay_sel = (self.overlay_sel - 1) % len(opts)
            self.app.audio.play("menu_move")
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.overlay_sel = (self.overlay_sel + 1) % len(opts)
            self.app.audio.play("menu_move")
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.app.audio.play("menu_select")
            self._activate(opts[self.overlay_sel][1])

    def _activate(self, action):
        if action == "resume":
            self.state = self.prev_state
        elif action in ("restart", "retry"):
            self.app.change_scene(GameScene(self.app, self.level_index))
        elif action == "next":
            self.app.change_scene(GameScene(self.app, self.level_index + 1))
        elif action == "epilogue":
            from .scenes import StoryScene
            self.app.change_scene(StoryScene(self.app, ending=True))
        elif action == "menu":
            from .scenes import MenuScene
            self.app.change_scene(MenuScene(self.app))

    # -- update -------------------------------------------------------------
    def update(self, dt):
        self.time += dt
        for p in self.popups:
            p["timer"] -= dt
        self.popups = [p for p in self.popups if p["timer"] > 0]

        if self.state == "ready":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "playing"
        elif self.state == "playing":
            self._update_play(dt)
        elif self.state == "dying":
            self.timer -= dt
            if self.timer <= 0:
                self._after_death()

    def _update_play(self, dt):
        # skin effect timers (applied before movement)
        if self.burst_timer > 0:
            self.burst_timer -= dt
        self.pacman.speed_boost = self.burst_bonus if self.burst_timer > 0 else 0.0
        if self.phase_timer > 0:
            self.phase_timer -= dt
        self.pacman.untrackable = self.phase_timer > 0
        if self.invuln > 0:
            self.invuln -= dt

        self.pacman.update(dt, self.maze)
        self._eat_pellets()

        if self.fright > 0:
            self.fright -= dt
            if self.fright <= 0:
                self.fright = 0
                for g in self.ghosts:
                    g.frightened = False
                if self.phase_seconds:
                    self.phase_timer = self.phase_seconds
        else:
            self.mode_timer -= dt
            if self.mode_timer <= 0:
                self.mode_index = min(self.mode_index + 1, len(MODE_SCHEDULE) - 1)
                self.mode, dur = MODE_SCHEDULE[self.mode_index]
                self.mode_timer = dur
                for g in self.ghosts:
                    if g.state == "active" and not g.frightened:
                        g.dir = DIR_OPPOSITE[g.dir]

        for g in self.ghosts:
            if getattr(g, "stun", 0.0) > 0:
                g.stun -= dt
                continue
            g.update(dt, self.maze, self.pacman, self.ghosts, self.mode)

        self._collisions()
        if self.state != "playing":
            return

        if self.fruit:
            self.fruit["timer"] -= dt
            if self.fruit["timer"] <= 0:
                self.fruit = None
            else:
                fx, fy = self.fruit["tile"]
                if (self.pacman.x - (fx + 0.5)) ** 2 + (self.pacman.y - (fy + 0.5)) ** 2 < 0.4 ** 2:
                    value = 100 + self.level_index * 25
                    gained = self._add_score(value)
                    self._popup(fx + 0.5, fy + 0.5, str(gained), ORANGE)
                    self.app.audio.play("fruit")
                    self.app.db.bump_stat("fruit_eaten", 1)
                    self.fruit = None

        if not self.maze.pellets:
            self._finish_level()

    def _add_score(self, points):
        gained = int(round(points * self.score_mult))
        self.score += gained
        return gained

    def _eat_pellets(self):
        tx, ty = self.pacman.tile()
        tiles = [(tx, ty)]
        if self.magnet:
            for dx, dy in DIR_LIST:
                if not self.maze.wall_at(tx + dx, ty + dy):
                    tiles.append((tx + dx, ty + dy))
        for x, y in tiles:
            self._eat_pellet_at(x, y)

    def _eat_pellet_at(self, tx, ty):
        kind = self.maze.eat_pellet(tx, ty)
        if kind is None:
            return
        self.eaten_count += 1
        if kind == "dot":
            self._add_score(10)
            self.app.audio.waka()
        else:
            self._add_score(50)
            self.power_eaten += 1
            self.fright = self.level.power_time + self.fright_bonus
            if self.burst_bonus:
                self.burst_timer = 3.0
            if self.skin_effect == "shield":
                self.shield_charges = 1
            self.combo = 0
            for g in self.ghosts:
                if g.state == "active":
                    g.frightened = True
                    g.dir = DIR_OPPOSITE[g.dir]
            self.app.audio.play("power")
        if self.eaten_count >= 70 and self.fruit_spawned < 1:
            self._spawn_fruit()
        elif self.eaten_count >= 170 and self.fruit_spawned < 2:
            self._spawn_fruit()

    def _spawn_fruit(self):
        self.fruit_spawned += 1
        self.fruit = {"tile": FRUIT_TILE, "timer": 9.0}

    def _popup(self, tx, ty, label, color=WHITE):
        self.popups.append({"x": tx, "y": ty, "text": label, "color": color,
                            "timer": 0.9, "dur": 0.9})

    def _collisions(self):
        if self.invuln > 0:
            return
        px, py = self.pacman.x, self.pacman.y
        for g in self.ghosts:
            if g.state != "active" or getattr(g, "stun", 0.0) > 0:
                continue
            if (g.x - px) ** 2 + (g.y - py) ** 2 > 0.5 ** 2:
                continue
            if g.frightened:
                self._eat_ghost(g)
            elif self.shield_charges > 0:
                self.shield_charges -= 1
                self.invuln = 2.0
                g.eat(self.maze)
                self._popup(g.x, g.y, self.t("shield_saved"), CYAN)
                self.app.audio.play("extra_life")
            else:
                self._die()
                return

    def _eat_ghost(self, g):
        self.app.audio.play("eat_ghost")
        if g.gtype == "tank" and g.hp > 1:
            g.hp -= 1
            g.stun = 1.2
            gained = self._add_score(100)
            self._popup(g.x, g.y, str(gained), GREEN)
            return
        value = self.combo_base * (2 ** min(self.combo, 3))
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)
        gained = self._add_score(value)
        self._popup(g.x, g.y, str(gained), CYAN)
        g.eat(self.maze)
        g.stun = 0.0
        self.app.db.bump_stat("ghosts_eaten", 1)

    def _die(self):
        self.state = "dying"
        self.timer = 1.5
        self.fright = 0.0
        self.deaths += 1
        self.app.db.bump_stat("deaths", 1)
        self.app.audio.play("death")

    def _after_death(self):
        if self.revive_charges > 0:
            self.revive_charges -= 1
            self.app.audio.play("extra_life")
            self._respawn()
            self.invuln = 2.0
            # Phoenix flame: rebirth frightens every ghost for a few seconds.
            self.fright = 5.0
            for g in self.ghosts:
                g.frightened = True
            return
        self.lives -= 1
        if self.lives <= 0:
            self.state = "game_over"
            self.overlay_sel = 0
            self.app.audio.play("game_over")
        else:
            self._respawn()

    def _finish_level(self):
        prev_best = self.best
        first, best = self.app.db.record_level(self.level.id, self.score)
        self.best = best
        self.new_record = self.score > prev_best
        self.reward = self.level.reward if first else max(1, self.level.reward // 3)
        if self.skin_effect == "crystal_boost":
            value = float(self.skin.get("effect_value") or 0)
            self.reward += max(1, int(round(self.reward * value / 100.0)))
        self.app.db.add_crystals(self.reward)
        if self.deaths == 0:
            self.app.db.set_stat(
                "no_death_streak", self.app.db.get_stat("no_death_streak") + 1)
        else:
            self.app.db.set_stat("no_death_streak", 0)
        self.unlocked_achievements = self.app.achievements.check({
            "score": self.score,
            "max_combo": self.max_combo,
            "no_death": self.deaths == 0,
            "last_life": 1 if self.lives == 1 else 0,
            "powerfree": 1 if self.power_eaten == 0 else 0,
            "skin_speed": int(self.skin.get("speed", 0.0) * 100),
        })
        self.state = "clear"
        self.overlay_sel = 0
        self.app.audio.play("level_clear")

    # -- drawing ------------------------------------------------------------
    def draw(self, surf):
        surf.fill(BG)
        self._draw_hud(surf)
        surf.blit(self.bg, (MAZE_X, MAZE_Y))
        self._draw_pellets(surf)
        if self.fruit and (self.fruit["timer"] > 3 or int(self.time * 6) % 2 == 0):
            fx, fy = self.fruit["tile"]
            draw_fruit(surf, MAZE_X + (fx + 0.5) * TILE, MAZE_Y + (fy + 0.5) * TILE)
        if self.state != "dying":
            for g in self.ghosts:
                self._draw_ghost(surf, g)
        self._draw_pacman(surf)
        self._draw_popups(surf)
        if self.state == "ready":
            text(surf, self.t("ready"), FS_NORMAL, YELLOW,
                 (LOGICAL_W // 2, MAZE_Y + 13 * TILE), anchor="midtop", bold=True)
            if self.effect is not None:
                text(surf, self.t(self.effect.name_key), FS_TINY, self.effect.color,
                     (LOGICAL_W // 2, MAZE_Y + 13 * TILE + 17), anchor="midtop", bold=True)
        if self.state in ("paused", "clear", "game_over"):
            self._draw_overlay(surf)

    def t(self, key, **kw):
        return self.app.t(key, **kw)

    def _draw_hud(self, surf):
        text(surf, self.t("score"), FS_TINY, GRAY, (12, 2))
        text(surf, f"{self.score:06d}", FS_NORMAL, WHITE, (12, 13), bold=True)
        text(surf, self.t("high_score"), FS_TINY, GRAY, (LOGICAL_W - 12, 2), anchor="topright")
        text(surf, f"{self.best:06d}", FS_NORMAL, WHITE, (LOGICAL_W - 12, 13), anchor="topright")
        label = f"{self.level.chapter}-{self.level.number}  " + self.t(self.level.name_key)
        text(surf, label, FS_SMALL, YELLOW, (LOGICAL_W // 2, 2), anchor="midtop")
        total = max(0, self.lives)
        start = LOGICAL_W // 2 - (total - 1) * 6
        for i in range(total):
            draw_life(surf, start + i * 12, 35, self.skin)

    def _draw_pellets(self, surf):
        for (x, y), kind in self.maze.pellets.items():
            px = MAZE_X + x * TILE + TILE // 2
            py = MAZE_Y + y * TILE + TILE // 2
            if kind == "dot":
                draw_pellet(surf, px, py)
            else:
                draw_power(surf, px, py, self.time)

    def _draw_ghost(self, surf, g):
        gx, gy = g.draw_xy(self.time)
        flash = g.frightened and self.fright < 2 and int(self.fright * 8) % 2 == 0
        draw_ghost(surf, MAZE_X + gx * TILE, MAZE_Y + gy * TILE, g.gtype, g.dir,
                   self.app.content.enemy_color(g.gtype),
                   frightened=g.frightened, flash=flash,
                   eaten=g.state == "eaten", frame=int(self.time * 10))

    def _draw_pacman(self, surf):
        px = MAZE_X + self.pacman.x * TILE
        py = MAZE_Y + self.pacman.y * TILE
        if self.state == "dying":
            progress = 1.0 - max(0.0, self.timer) / 1.5
            mouth = 8 + 170 * progress
        else:
            mouth = self.pacman.mouth()
        draw_pacman(surf, px, py, 6.5, mouth, self.pacman.dir, self.skin, self.time)
        if self.state in ("dying", "game_over"):
            return
        if self.burst_timer > 0:
            dx, dy = self.pacman.dir
            for off in (-4, 4):
                x1 = int(px - dx * 8 + (-dy) * off)
                y1 = int(py - dy * 8 + dx * off)
                x2 = int(px - dx * 14 + (-dy) * off)
                y2 = int(py - dy * 14 + dx * off)
                pygame.draw.line(surf, (255, 180, 60), (x1, y1), (x2, y2))
        if self.shield_charges > 0:
            radius = 9 + (1 if int(self.time * 4) % 2 else 0)
            pygame.draw.circle(surf, (90, 230, 255), (int(px), int(py)), radius, 1)
        if self.phase_timer > 0:
            pygame.draw.circle(surf, (190, 120, 255), (int(px), int(py)), 10, 1)
        if self.invuln > 0:
            pygame.draw.circle(surf, WHITE, (int(px), int(py)), 11, 1)

    def _draw_popups(self, surf):
        for p in self.popups:
            ratio = 1.0 - p["timer"] / p["dur"]
            x = MAZE_X + p["x"] * TILE
            y = MAZE_Y + p["y"] * TILE - ratio * 8
            text(surf, p["text"], FS_SMALL, p["color"], (x, y), anchor="midtop", bold=True)

    def _draw_overlay(self, surf):
        self._overlay_rects = []
        dim = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 175))
        surf.blit(dim, (0, 0))
        dim_text_layer(175)

        options = self._options()
        info = []
        if self.state == "clear":
            info.append((self.t("level_score", n=self.score), WHITE, FS_NORMAL))
            info.append((self.t("crystals_earned", n=self.reward), CRYSTAL, FS_NORMAL))
            if self.new_record:
                info.append((self.t("new_record"), ORANGE, FS_SMALL))
            if self.level_index == len(self.app.content.levels) - 1:
                info.append((self.t("all_clear"), GREEN, FS_SMALL))
            for ach in self.unlocked_achievements[:3]:
                info.append((f"{self.t(ach.name_key)}  +{ach.reward}", ach.color, FS_SMALL))
            if len(self.unlocked_achievements) > 3:
                info.append((f"+{len(self.unlocked_achievements) - 3} …", GRAY, FS_SMALL))
        elif self.state == "game_over":
            info.append((self.t("level_score", n=self.score), WHITE, FS_NORMAL))

        height = 44 + len(info) * 16 + len(options) * 22 + 10
        rect = pygame.Rect(80, max(20, (LOGICAL_H - height) // 2), 320, height)
        pixel_panel(surf, rect)
        if self.state == "paused":
            head = self.t("pause")
        elif self.state == "game_over":
            head = self.t("game_over")
        else:
            head = self.t("level_clear")
        text(surf, head, FS_LARGE, YELLOW, (rect.centerx, rect.y + 12),
             anchor="midtop", bold=True)

        y = rect.y + 40
        for label, color, size in info:
            text(surf, label, size, color, (rect.centerx, y), anchor="midtop")
            y += 16
        y += 6
        for i, (label_key, _action) in enumerate(options):
            selected = i == self.overlay_sel
            rect_i = text(surf, self.t(label_key), FS_NORMAL,
                          YELLOW if selected else GRAY,
                          (rect.centerx, y + i * 22), anchor="midtop", bold=selected)
            self._overlay_rects.append(rect_i.inflate(24, 8))
            if selected:
                pygame.draw.polygon(surf, YELLOW, [
                    (rect_i.left - 12, rect_i.centery - 3),
                    (rect_i.left - 7, rect_i.centery),
                    (rect_i.left - 12, rect_i.centery + 3)])
