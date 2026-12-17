"""Application shell: window / fullscreen, fixed logical resolution, main loop."""

from __future__ import annotations

import pygame

from .audio import Audio
from .cache import Cache
from .constants import *
from .content import Content
from .db import SaveDB
from .achievements import AchievementSystem


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("PAC QUEST")
        self.clock = pygame.time.Clock()
        self.running = True
        self.logical = pygame.Surface((LOGICAL_W, LOGICAL_H))

        self.db = SaveDB()
        self.settings = {
            "language": self.db.get_setting("language", "ru"),
            "brightness": int(self.db.get_setting("brightness", "100")),
            "music": int(self.db.get_setting("music", "60")),
            "sfx": int(self.db.get_setting("sfx", "80")),
            "display": self.db.get_setting("display", "auto"),
        }
        self._window_display = self.settings["display"]
        if self._window_display == "fullscreen":
            self._window_display = "auto"
        self._dest_rect = pygame.Rect(0, 0, LOGICAL_W, LOGICAL_H)
        self._present = None
        self._icon = None
        self.scale = 1

        # Redis cache + content repository (all game data comes from SQLite).
        self.cache = Cache(namespace=f"c{self.db.content_hash[:12]}")
        self.content = Content(self.db, self.cache)

        self.apply_display()
        self.audio = Audio(self.settings["sfx"], self.settings["music"])
        self.achievements = AchievementSystem(self)
        self.toasts: list[dict] = []
        self._brightness_surface = None
        self._build_brightness()

        from .scenes import AuthScene
        self.scene = AuthScene(self)

    # -- display ------------------------------------------------------------
    def desktop_size(self):
        info = pygame.display.Info()
        return info.current_w, info.current_h

    def display_options(self):
        dw, dh = self.desktop_size()
        opts = ["auto", "480x384"]
        if dw >= 960 and dh >= 768:
            opts.append("960x768")
        if dw >= 1440 and dh >= 1152:
            opts.append("1440x1152")
        opts.append("fullscreen")
        return opts

    def display_label(self, value: str) -> str:
        if value == "auto":
            return self.t("display_auto")
        if value == "fullscreen":
            return self.t("display_fullscreen")
        return value.replace("x", "×")

    def apply_display(self):
        value = self.settings.get("display", "auto")
        options = self.display_options()
        if value not in options:
            value = "auto"
            self.settings["display"] = value
            self.db.set_setting("display", value)
        try:
            if value == "fullscreen":
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                size = self._window_size(value)
                self.screen = pygame.display.set_mode(size)
        except pygame.error:
            self.screen = pygame.display.set_mode((LOGICAL_W, LOGICAL_H))
        self._recompute_present()
        self._apply_icon()

    def _window_size(self, value: str):
        dw, dh = self.desktop_size()
        if value == "auto" or "x" not in value:
            scale = max(1, min(dw // LOGICAL_W, dh // LOGICAL_H))
            scale = min(scale, 3)
            self.scale = scale
            return LOGICAL_W * scale, LOGICAL_H * scale
        w, h = (int(p) for p in value.split("x"))
        self.scale = max(1, w // LOGICAL_W)
        return w, h

    def _recompute_present(self):
        sw, sh = self.screen.get_size()
        if self.settings.get("display") == "fullscreen":
            k = min(sw / LOGICAL_W, sh / LOGICAL_H)
            w = max(1, int(LOGICAL_W * k))
            h = max(1, int(LOGICAL_H * k))
        else:
            w, h = sw, sh
        self._dest_rect = pygame.Rect((sw - w) // 2, (sh - h) // 2, w, h)
        self._present = None if (w, h) == (sw, sh) else pygame.Surface((w, h))
        self._text_layer = pygame.Surface((sw, sh), pygame.SRCALPHA)

    def _apply_icon(self):
        if self._icon is None:
            from .assets import draw_pacman
            self._icon = pygame.Surface((32, 32), pygame.SRCALPHA)
            draw_pacman(self._icon, 16, 16, 14, 32, RIGHT, self.content.classic_skin)
        pygame.display.set_icon(self._icon)

    def present(self):
        if self._present is None:
            pygame.transform.scale(self.logical, self._dest_rect.size, self.screen)
        else:
            pygame.transform.scale(self.logical, self._dest_rect.size, self._present)
            self.screen.fill((0, 0, 0))
            self.screen.blit(self._present, self._dest_rect.topleft)
        # sharp, native-resolution text on top of the upscaled pixel art
        self.screen.blit(self._text_layer, (0, 0))
        if self._brightness_surface is not None:
            overlay = pygame.transform.scale(self._brightness_surface, self.screen.get_size())
            self.screen.blit(overlay, (0, 0))

    def toggle_fullscreen(self):
        if self.settings["display"] == "fullscreen":
            self.set_setting("display", self._window_display)
        else:
            self._window_display = self.settings["display"]
            self.set_setting("display", "fullscreen")

    def _map_mouse(self, event):
        if event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            r = self._dest_rect
            if r.w > 0 and r.h > 0:
                x = (event.pos[0] - r.x) * LOGICAL_W / r.w
                y = (event.pos[1] - r.y) * LOGICAL_H / r.h
                event.pos = (int(x), int(y))
        return event

    # -- helpers ------------------------------------------------------------
    def t(self, key, **kw):
        return self.content.translate(self.settings["language"], key, **kw)

    def change_scene(self, scene):
        self.scene = scene

    def login(self, account_id: int):
        self.db.login(account_id)
        from .scenes import MenuScene
        self.change_scene(MenuScene(self))

    def logout(self):
        self.db.logout()
        from .scenes import AuthScene
        self.change_scene(AuthScene(self))

    # -- achievement toasts ------------------------------------------------
    def notify(self, icon, color, title_text, name, reward=None):
        self.toasts.append({"icon": icon, "color": color, "title": title_text,
                            "name": name, "reward": reward,
                            "timer": 3.8, "total": 3.8})
        del self.toasts[:-3]

    def notify_achievement(self, achievement):
        self.notify(achievement.icon, achievement.color,
                    self.t("achievement_toast_title"), self.t(achievement.name_key),
                    achievement.reward)

    def notify_skin(self, skin):
        self.notify("crystal", (175, 130, 255), self.t("skin_toast_title"),
                    self.t(skin["name_key"]))

    def _update_toasts(self, dt):
        for toast in self.toasts:
            toast["timer"] -= dt
        self.toasts = [toast for toast in self.toasts if toast["timer"] > 0]

    def _draw_toasts(self, surf):
        from .assets import draw_badge_icon, draw_crystal, text, wrap_text
        for i, toast in enumerate(self.toasts):
            color = toast["color"]
            elapsed = toast["total"] - toast["timer"]
            slide = int(30 * max(0.0, (0.25 - elapsed) / 0.25))
            w, h = 250, 40
            x = LOGICAL_W - 8 - w + slide
            y = 8 + i * (h + 6)
            rect = pygame.Rect(x, y, w, h)
            pygame.draw.rect(surf, (4, 4, 12), rect.move(2, 2))
            pygame.draw.rect(surf, (16, 16, 38), rect)
            pygame.draw.rect(surf, color, rect, 1)
            draw_badge_icon(surf, toast["icon"], x + 18, y + 20, color, r=10)
            text(surf, toast["title"], FS_TINY, color, (x + 36, y + 5), bold=True)
            name = wrap_text(toast["name"], FS_SMALL, w - 36 - 52, max_lines=1)
            text(surf, name[0] if name else "", FS_SMALL, WHITE, (x + 36, y + 18))
            if toast["reward"] is not None:
                draw_crystal(surf, x + w - 34, y + 20, 3)
                text(surf, f"+{toast['reward']}", FS_TINY, CRYSTAL, (x + w - 8, y + 14),
                     anchor="topright")

    def set_setting(self, key, value):
        self.settings[key] = value
        self.db.set_setting(key, str(value))
        if key == "brightness":
            self._build_brightness()
        elif key == "music":
            self.audio.set_music_volume(value)
        elif key == "sfx":
            self.audio.set_sfx_volume(value)
        elif key == "display":
            if value != "fullscreen":
                self._window_display = value
            self.apply_display()

    def _build_brightness(self):
        value = self.settings["brightness"]
        if value == 100:
            self._brightness_surface = None
            return
        surf = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        if value < 100:
            surf.fill((0, 0, 0, int((100 - value) / 50 * 200)))
        else:
            surf.fill((255, 255, 235, int((value - 100) / 50 * 120)))
        self._brightness_surface = surf

    # -- loop ---------------------------------------------------------------
    def frame(self, scene=None):
        """Draw one frame: pixel art in the logical buffer, text natively."""
        from .assets import set_text_layer
        scene = scene or self.scene
        self._text_layer.fill((0, 0, 0, 0))
        set_text_layer(self._text_layer, self.logical,
                       self._dest_rect.w / LOGICAL_W, self._dest_rect.h / LOGICAL_H,
                       self._dest_rect.topleft)
        try:
            scene.draw(self.logical)
            self._draw_toasts(self.logical)
        finally:
            set_text_layer(None)
        self.present()

    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    self.toggle_fullscreen()
                else:
                    self.scene.handle_event(self._map_mouse(event))
            self.scene.update(dt)
            self._update_toasts(dt)
            self.frame()
            pygame.display.flip()

    def shutdown(self):
        self.db.close()
        pygame.quit()
