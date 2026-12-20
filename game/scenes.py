"""Menu scenes: auth, main menu, chapters, levels, shop, awards, settings."""

from __future__ import annotations

import math

import pygame

from .assets import (draw_badge_icon, draw_crystal, draw_ghost, draw_lock,
                     draw_pacman, lerp_color, text, text_width, wrap_text)
from .constants import *
from .gameplay import GameScene
from .i18n import LANG_EN, LANG_RU
from .ui import (back_button, hint_bar, menu_background, menu_item, pixel_panel,
                 progress_bar, selector_brackets, slider, title, wallet)


class Scene:
    """Base menu scene with keyboard + mouse support."""

    def __init__(self, app):
        self.app = app
        self.time = 0.0
        self.sel = 0
        self._targets = []
        self._mouse_pos = (0, 0)

    def t(self, key, **kw):
        return self.app.t(key, **kw)

    # -- mouse click zones (rebuilt every draw) ------------------------------
    def begin(self):
        self._targets = []

    def target(self, rect, on_click=None, on_hover=None):
        self._targets.append((pygame.Rect(rect), on_click, on_hover))

    def handle_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self._mouse_pos = event.pos
            for rect, _, hover in self._targets:
                if rect.collidepoint(event.pos):
                    if hover:
                        hover()
                    break
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_pos = event.pos
            for rect, click, _ in self._targets:
                if rect.collidepoint(event.pos):
                    if click:
                        click()
                    break
            return True
        return False

    def update(self, dt):
        self.time += dt

    def draw(self, surf):
        pass

    def draw_bg(self, surf):
        menu_background(surf, self.time, self.app.content)

    def draw_tab(self, surf, rect, label, active, color=YELLOW, size=FS_TINY):
        pygame.draw.rect(surf, (36, 36, 80) if active else BG_PANEL, rect)
        pygame.draw.rect(surf, color if active else PANEL_EDGE, rect, 1)
        text(surf, label, size, color if active else GRAY, rect.center,
             anchor="center", bold=active)

    def move(self, delta, count):
        if count <= 0:
            return
        self.sel = (self.sel + delta) % count
        self.app.audio.play("menu_move")

    def hover(self, index):
        if index != self.sel:
            self.sel = index

    def play_music(self):
        self.app.audio.play_music("menu")


# ---------------------------------------------------------------------------
class AuthScene(Scene):
    """Nickname + password login / registration."""

    def __init__(self, app):
        super().__init__(app)
        self.mode = "login"
        self.username = ""
        self.password = ""
        self.focus = 0
        self.error = ""
        self.show_password = False
        pygame.key.start_text_input()
        self.play_music()

    def _set_mode(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.error = ""
        self.app.audio.play("menu_move")

    def _insert(self, chars):
        chars = "".join(ch for ch in chars if ch.isprintable() and ch not in "\t\r\n")
        if not chars:
            return
        field = "username" if self.focus == 0 else "password"
        limit = 16 if field == "username" else 32
        value = getattr(self, field) + chars
        setattr(self, field, value[:limit])
        self.error = ""

    def _backspace(self):
        field = "username" if self.focus == 0 else "password"
        setattr(self, field, getattr(self, field)[:-1])
        self.error = ""

    def _submit(self):
        name = self.username.strip()
        if len(name) < 2 or len(name) > 16:
            self.error = self.t("auth_error_name")
            self.app.audio.play("error")
            return
        if len(self.password) < 3:
            self.error = self.t("auth_error_password")
            self.app.audio.play("error")
            return
        if self.mode == "login":
            if not self.app.db.account_exists(name):
                self.error = self.t("auth_error_no_account")
                self.app.audio.play("error")
                return
            account = self.app.db.authenticate(name, self.password)
            if account is None:
                self.error = self.t("auth_error_password")
                self.app.audio.play("error")
                return
            self._enter(account)
        else:
            try:
                account = self.app.db.create_account(name, self.password)
            except ValueError:
                self.error = self.t("auth_error_exists")
                self.app.audio.play("error")
                return
            self._enter(account)

    def _enter(self, account_id):
        pygame.key.stop_text_input()
        self.app.audio.play("menu_select")
        self.app.login(account_id)

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type == pygame.TEXTINPUT:
            self._insert(event.text)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self._backspace()
            elif event.key in (pygame.K_TAB, pygame.K_UP, pygame.K_DOWN):
                self.focus = 1 - self.focus
                self.app.audio.play("menu_move")
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.focus == 0 and not self.password:
                    self.focus = 1
                    self.app.audio.play("menu_move")
                else:
                    self._submit()
            elif event.key == pygame.K_ESCAPE:
                self.password = ""
                self.error = ""

    def _field(self, surf, rect, value, masked, focused):
        pygame.draw.rect(surf, (18, 18, 42), rect)
        pygame.draw.rect(surf, YELLOW if focused else PANEL_EDGE, rect, 1)
        shown = ("•" * len(value)) if masked else value
        if focused and int(self.time * 3) % 2 == 0:
            shown += "_"
        text(surf, shown, FS_NORMAL, WHITE, (rect.x + 7, rect.centery),
             anchor="midleft")

    def draw(self, surf):
        self.draw_bg(surf)
        text(surf, self.t("app_title"), FS_HUGE, YELLOW, (LOGICAL_W // 2, 16),
             anchor="midtop", bold=True, shadow=(120, 70, 0))
        text(surf, self.t("subtitle"), FS_SMALL, GRAY, (LOGICAL_W // 2, 58),
             anchor="midtop")
        self.begin()

        tabs = ((self.t("auth_login_tab"), "login"), (self.t("auth_register_tab"), "register"))
        for i, (label, mode) in enumerate(tabs):
            rect = pygame.Rect(100 + i * 140, 78, 140, 18)
            self.draw_tab(surf, rect, label, self.mode == mode)
            self.target(rect, lambda m=mode: self._set_mode(m))

        panel = pygame.Rect(70, 102, 340, 174)
        pixel_panel(surf, panel)

        name_rect = pygame.Rect(90, 126, 300, 26)
        pass_rect = pygame.Rect(90, 172, 300, 26)
        button = pygame.Rect(90, 204, 300, 26)
        text(surf, self.t("auth_username"), FS_SMALL,
             YELLOW if self.focus == 0 else GRAY, (90, 112))
        self._field(surf, name_rect, self.username, False, self.focus == 0)
        text(surf, self.t("auth_password"), FS_SMALL,
             YELLOW if self.focus == 1 else GRAY, (90, 158))
        self._field(surf, pass_rect, self.password, not self.show_password, self.focus == 1)
        eye = pygame.Rect(pass_rect.right - 18, pass_rect.y + 6, 14, 14)
        pygame.draw.ellipse(surf, YELLOW if self.show_password else GRAY, eye, 1)
        pygame.draw.circle(surf, YELLOW if self.show_password else GRAY, eye.center, 2)
        self.target(eye, lambda: setattr(self, "show_password", not self.show_password))
        self.target(name_rect, lambda: setattr(self, "focus", 0))
        self.target(pass_rect, lambda: setattr(self, "focus", 1))

        label = self.t("auth_login") if self.mode == "login" else self.t("auth_register")
        pygame.draw.rect(surf, (50, 44, 10), button)
        pygame.draw.rect(surf, YELLOW, button, 1)
        text(surf, label, FS_NORMAL, YELLOW, button.center, anchor="center", bold=True)
        self.target(button, self._submit)

        if self.error:
            text(surf, self.error, FS_SMALL, RED, (LOGICAL_W // 2, 238), anchor="midtop")
        hint_bar(surf, [self.t("auth_hint")])


# ---------------------------------------------------------------------------
class MenuScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.items = ("menu_play", "menu_shop", "menu_awards", "menu_settings",
                      "menu_account", "menu_quit")
        self.play_music()

    def _activate(self, index):
        self.app.audio.play("menu_select")
        if index == 0:
            self.app.change_scene(ChapterSelectScene(self.app))
        elif index == 1:
            self.app.change_scene(ShopScene(self.app))
        elif index == 2:
            self.app.change_scene(AwardsScene(self.app))
        elif index == 3:
            self.app.change_scene(SettingsScene(self.app))
        elif index == 4:
            self.app.logout()
        else:
            self.app.running = False

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k in (pygame.K_UP, pygame.K_w):
            self.move(-1, len(self.items))
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.move(1, len(self.items))
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._activate(self.sel)

    def draw(self, surf):
        self.draw_bg(surf)
        text(surf, self.t("app_title"), FS_HUGE, YELLOW,
             (LOGICAL_W // 2, 24), anchor="midtop", bold=True, shadow=(120, 70, 0))
        text(surf, self.t("subtitle"), FS_SMALL, GRAY,
             (LOGICAL_W // 2, 66), anchor="midtop")
        draw_ghost(surf, LOGICAL_W // 2 - 96, 98, "ambusher", LEFT,
                   self.app.content.enemy_color("ambusher"), frame=int(self.time * 8))
        draw_ghost(surf, LOGICAL_W // 2 + 96, 98, "flanker", RIGHT,
                   self.app.content.enemy_color("flanker"), frame=int(self.time * 8))
        name = self.app.db.account_name()
        if name:
            text(surf, self.t("player_label", name=name), FS_TINY, GRAY, (10, 8))
        self.begin()
        for i, key in enumerate(self.items):
            rect = menu_item(surf, self.t(key), LOGICAL_W // 2, 122 + i * 28, i == self.sel)
            self.target(rect.inflate(36, 10),
                        lambda i=i: self._activate(i),
                        lambda i=i: self.hover(i))
        hint_bar(surf, [self.t("hint_nav"), self.t("hint_confirm")])


# ---------------------------------------------------------------------------
class ChapterSelectScene(Scene):
    def __init__(self, app, sel: int = 0):
        super().__init__(app)
        self.sel = sel
        self.play_music()

    def _activate(self):
        chapter = self.app.content.chapters[self.sel]
        if self.app.content.chapter_unlocked(chapter.id):
            self.app.audio.play("menu_select")
            if not self.app.db.get_stat(f"story_seen_{chapter.id}"):
                self.app.change_scene(StoryScene(self.app, chapter=chapter.id))
            else:
                self.app.change_scene(LevelSelectScene(self.app, chapter.id))
        else:
            self.app.audio.play("error")

    def _back(self):
        self.app.audio.play("menu_back")
        self.app.change_scene(MenuScene(self.app))

    def _click(self, index):
        self.sel = index
        self._activate()

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k in (pygame.K_UP, pygame.K_w):
            self.move(-1, len(self.app.content.chapters))
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.move(1, len(self.app.content.chapters))
        elif k == pygame.K_ESCAPE:
            self._back()
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._activate()

    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self.t("chapters_title"))
        self.begin()
        self.target(back_button(surf, self.t("back")), self._back)
        for i, chapter in enumerate(self.app.content.chapters):
            rect = pygame.Rect(50, 48 + i * 62, 380, 54)
            selected = i == self.sel
            pixel_panel(surf, rect)
            if selected:
                selector_brackets(surf, rect)
            self.target(rect, lambda i=i: self._click(i), lambda i=i: self.hover(i))
            locked = not self.app.content.chapter_unlocked(chapter.id)
            text(surf, self.t(chapter.name_key), FS_NORMAL,
                 YELLOW if selected else WHITE, (rect.x + 12, rect.y + 5), bold=selected)
            text(surf, self.t(chapter.desc_key), FS_TINY, GRAY, (rect.x + 12, rect.y + 21))
            if locked:
                draw_lock(surf, rect.right - 22, rect.centery + 4)
                text(surf, self.t("locked"), FS_TINY, GRAY,
                     (rect.right - 36, rect.centery + 2), anchor="topright")
            else:
                done, total = self.app.content.chapter_progress(chapter.id)
                progress_bar(surf, (rect.x + 12, rect.y + 39, 230, 6), done / total)
                text(surf, self.t("level_progress", done=done, total=total), FS_TINY, GRAY,
                     (rect.right - 12, rect.y + 34), anchor="topright")
        hint_bar(surf, [self.t("hint_nav"), self.t("hint_confirm"), self.t("hint_back")])


# ---------------------------------------------------------------------------
class LevelSelectScene(Scene):
    def __init__(self, app, chapter: int):
        super().__init__(app)
        self.chapter = chapter
        self.levels = app.content.levels_of_chapter(chapter)
        self.play_music()

    def _cards(self):
        for i, lvl in enumerate(self.levels):
            col, row = i % 2, i // 2
            yield lvl, pygame.Rect(35 + col * 220, 56 + row * 96, 190, 88)

    def _activate(self):
        lvl = self.levels[self.sel]
        if self.app.content.level_unlocked(lvl.index):
            self.app.audio.play("menu_select")
            self.app.change_scene(GameScene(self.app, lvl.index))
        else:
            self.app.audio.play("error")

    def _click(self, index):
        self.sel = index
        self._activate()

    def _back(self):
        self.app.audio.play("menu_back")
        self.app.change_scene(ChapterSelectScene(self.app, self.chapter - 1))

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k in (pygame.K_UP, pygame.K_w):
            self.move(-2, len(self.levels))
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.move(2, len(self.levels))
        elif k in (pygame.K_LEFT, pygame.K_a):
            self.move(-1, len(self.levels))
        elif k in (pygame.K_RIGHT, pygame.K_d):
            self.move(1, len(self.levels))
        elif k == pygame.K_ESCAPE:
            self._back()
        elif k == pygame.K_l:
            self.app.change_scene(StoryScene(self.app, chapter=self.chapter))
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._activate()

    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self.t("levels_title"))
        chapter = self.app.content.chapter(self.chapter)
        self.begin()
        self.target(back_button(surf, self.t("back")), self._back)
        sub = text(surf, self.t(chapter.name_key), FS_TINY, GRAY,
                   (LOGICAL_W // 2, 38), anchor="midtop")
        self.target(sub.inflate(16, 6),
                    lambda: self.app.change_scene(StoryScene(self.app, chapter=self.chapter)))
        for i, (lvl, rect) in enumerate(self._cards()):
            selected = i == self.sel
            unlocked = self.app.content.level_unlocked(lvl.index)
            pixel_panel(surf, rect, fill=(16, 16, 38) if unlocked else (10, 10, 20))
            if selected:
                selector_brackets(surf, rect)
            self.target(rect, lambda i=i: self._click(i), lambda i=i: self.hover(i))
            text(surf, f"{self.t('level')} {lvl.number}", FS_TINY, GRAY, (rect.x + 8, rect.y + 5))
            text(surf, self.t(lvl.name_key), FS_SMALL,
                 YELLOW if selected and unlocked else (WHITE if unlocked else DARK_GRAY),
                 (rect.x + 8, rect.y + 16), bold=selected)
            best = self.app.db.best_score(lvl.id)
            if best:
                text(surf, f"{self.t('best')}: {best}", FS_TINY, CRYSTAL,
                     (rect.x + 8, rect.y + 30))
            if unlocked:
                for j, gtype in enumerate(lvl.ghosts):
                    gx = rect.x + 17 + j * 20
                    draw_ghost(surf, gx, rect.y + 64, gtype, LEFT,
                               self.app.content.enemy_color(gtype), frame=int(self.time * 8))
            else:
                dim = pygame.Surface(rect.size, pygame.SRCALPHA)
                dim.fill((0, 0, 0, 130))
                surf.blit(dim, rect.topleft)
                draw_lock(surf, rect.centerx, rect.centery)
                text(surf, self.t("locked"), FS_TINY, GRAY,
                     (rect.centerx, rect.centery + 14), anchor="midtop")
        hint_bar(surf, [self.t("hint_nav"), self.t("hint_confirm"), self.t("hint_back")])


# ---------------------------------------------------------------------------
class ShopScene(Scene):
    TOP = 72
    CARD_W = 150
    CARD_H = 84
    COL_STEP = 155
    ROW_STEP = 90
    COLS = 3
    VISIBLE_ROWS = 3

    def __init__(self, app):
        super().__init__(app)
        self.message = ""
        self.message_timer = 0.0
        self.tab = 0          # 0 = not owned, 1 = owned
        self.rarity = "all"
        self.sel = 0
        self.scroll_row = 0
        self.hover_index = None
        self.rarity_filters = ("all", *self.app.content.rarity_ids)
        self.app.achievements.sync_skins()
        self._refresh()
        if not self.items:
            self.tab = 1
            self._refresh()
        self.play_music()

    # -- data ---------------------------------------------------------------
    def _refresh(self):
        db = self.app.db
        owned_tab = self.tab == 1
        items = [s for s in self.app.content.skins if db.is_skin_owned(s["id"]) == owned_tab]
        if self.rarity != "all":
            items = [s for s in items if s["rarity"] == self.rarity]
        self.items = items
        self.sel = self.sel % len(items) if items else 0
        self.owned_count = db.owned_skin_count()

    def _reset_view(self):
        self.sel = 0
        self.scroll_row = 0

    def _set_tab(self, tab):
        if tab == self.tab:
            return
        self.tab = tab
        self._reset_view()
        self._refresh()
        self.app.audio.play("menu_move")

    def _cycle_rarity(self, delta):
        i = self.rarity_filters.index(self.rarity)
        self.rarity = self.rarity_filters[(i + delta) % len(self.rarity_filters)]
        self._reset_view()
        self._refresh()
        self.app.audio.play("menu_move")

    def _set_rarity(self, rarity):
        if rarity == self.rarity:
            return
        self.rarity = rarity
        self._reset_view()
        self._refresh()
        self.app.audio.play("menu_move")

    def _activate(self):
        if not self.items:
            return
        skin = self.items[self.sel]
        db = self.app.db
        if db.is_skin_owned(skin["id"]):
            if db.selected_skin() != skin["id"]:
                db.select_skin(skin["id"])
                self.app.audio.play("menu_select")
            else:
                self.app.audio.play("menu_move")
            return
        locked = self._locked_skin(skin)
        if locked is not None:
            self.app.audio.play("error")
            self.message = self.t("requires_achievement",
                                  name=self._achievement_label(locked))
            self.message_timer = 2.0
            return
        if db.get_crystals() >= skin["price"]:
            db.spend_crystals(skin["price"])
            db.own_skin(skin["id"])
            db.select_skin(skin["id"])
            self.app.audio.play("buy")
            unlocked = self.app.achievements.check()
            self.message = (self.t(unlocked[0].name_key) + "!"
                            if unlocked else self.t("purchased"))
            self.message_timer = 2.0
            self._refresh()
        else:
            self.app.audio.play("error")
            self.message = self.t("not_enough")
            self.message_timer = 2.0

    def _click_card(self, index):
        if index != self.sel:
            self.sel = index
            self.app.audio.play("menu_move")
        else:
            self._activate()

    def _hover_card(self, index):
        self.hover_index = index

    def _locked_skin(self, skin):
        """Achievement required by this skin, if it is still locked."""
        req = skin.get("unlock_achievement")
        if not req or self.app.db.is_skin_owned(skin["id"]):
            return None
        return self.app.content.achievement(req)

    def _achievement_label(self, achievement):
        if achievement is None:
            return "?"
        if achievement.hidden and not self.app.db.has_achievement(achievement.id):
            return self.t("achievement_secret_name")
        return self.t(achievement.name_key)

    def _back(self):
        self.app.audio.play("menu_back")
        self.app.change_scene(MenuScene(self.app))

    # -- selection / scrolling ---------------------------------------------
    def _move_sel(self, delta):
        if not self.items:
            return
        self.sel = max(0, min(self.sel + delta, len(self.items) - 1))
        self.app.audio.play("menu_move")

    def _ensure_visible(self):
        rows = (len(self.items) + self.COLS - 1) // self.COLS
        row = self.sel // self.COLS
        if row < self.scroll_row:
            self.scroll_row = row
        elif row >= self.scroll_row + self.VISIBLE_ROWS:
            self.scroll_row = row - self.VISIBLE_ROWS + 1
        self.scroll_row = max(0, min(self.scroll_row, max(0, rows - self.VISIBLE_ROWS)))

    # -- input --------------------------------------------------------------
    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type == pygame.MOUSEWHEEL:
            self._move_sel(-event.y * self.COLS)
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k in (pygame.K_UP, pygame.K_w):
            self._move_sel(-self.COLS)
        elif k in (pygame.K_DOWN, pygame.K_s):
            self._move_sel(self.COLS)
        elif k in (pygame.K_LEFT, pygame.K_a):
            self._move_sel(-1)
        elif k in (pygame.K_RIGHT, pygame.K_d):
            self._move_sel(1)
        elif k == pygame.K_TAB:
            self._set_tab(1 - self.tab)
        elif k == pygame.K_r:
            self._cycle_rarity(1)
        elif k == pygame.K_ESCAPE:
            self._back()
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._activate()

    def update(self, dt):
        super().update(dt)
        if self.message_timer > 0:
            self.message_timer -= dt
            if self.message_timer <= 0:
                self.message = ""

    # -- layout -------------------------------------------------------------
    def _card_rect(self, i):
        row, col = divmod(i, self.COLS)
        return pygame.Rect(10 + col * self.COL_STEP,
                           self.TOP + (row - self.scroll_row) * self.ROW_STEP,
                           self.CARD_W, self.CARD_H)

    def _tab_rects(self):
        return (pygame.Rect(30, 32, 210, 18), pygame.Rect(250, 32, 210, 18))

    def _rarity_rects(self):
        return [pygame.Rect(10 + i * 92, 54, 90, 16)
                for i in range(len(self.rarity_filters))]

    def _draw_scrollbar(self, surf):
        rows = (len(self.items) + self.COLS - 1) // self.COLS
        if rows <= self.VISIBLE_ROWS:
            return
        track = pygame.Rect(473, self.TOP, 5, self.VISIBLE_ROWS * self.ROW_STEP - 8)
        pygame.draw.rect(surf, (20, 20, 40), track)
        pygame.draw.rect(surf, PANEL_EDGE, track, 1)
        thumb = max(18, int(track.h * self.VISIBLE_ROWS / rows))
        max_scroll = rows - self.VISIBLE_ROWS
        offset = int((track.h - thumb) * self.scroll_row / max(1, max_scroll))
        pygame.draw.rect(surf, YELLOW, (track.x + 1, track.y + offset, track.w - 2, thumb))

    # -- drawing ------------------------------------------------------------
    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self.t("shop_title"), y=6)
        wallet(surf, self.app.db.get_crystals())
        self.begin()
        self.target(back_button(surf, self.t("back")), self._back)

        # big categories: owned / not owned
        tab_labels = (self.t("shop_unowned_tab"), self.t("shop_owned_tab"))
        total = len(self.app.content.skins)
        counts = (total - self.owned_count, self.owned_count)
        for i, rect in enumerate(self._tab_rects()):
            active = self.tab == i
            self.draw_tab(surf, rect, f"{tab_labels[i]} {counts[i]}", active)
            self.target(rect, lambda i=i: self._set_tab(i))

        # rarity categories
        for i, rarity in enumerate(self.rarity_filters):
            rect = self._rarity_rects()[i]
            active = self.rarity == rarity
            color = YELLOW if rarity == "all" else self.app.content.rarity(rarity).color
            label = (self.t("rarity_all") if rarity == "all"
                     else self.t(self.app.content.rarity(rarity).name_key))
            self.draw_tab(surf, rect, label, active, color=color)
            self.target(rect, lambda r=rarity: self._set_rarity(r))

        if not self.items:
            empty = self.t("shop_empty_owned") if self.tab == 1 else self.t("shop_empty_unowned")
            text(surf, empty, FS_NORMAL, GRAY, (LOGICAL_W // 2, 170), anchor="midtop")

        self._ensure_visible()
        db = self.app.db
        selected_skin = db.selected_skin()
        rows_total = (len(self.items) + self.COLS - 1) // self.COLS
        for row in range(self.scroll_row, min(rows_total, self.scroll_row + self.VISIBLE_ROWS)):
            for col in range(self.COLS):
                i = row * self.COLS + col
                if i >= len(self.items):
                    break
                skin = self.items[i]
                rect = self._card_rect(i)
                selected = i == self.sel
                owned = db.is_skin_owned(skin["id"])
                equipped = selected_skin == skin["id"]
                pixel_panel(surf, rect)
                if selected:
                    selector_brackets(surf, rect)
                self.target(rect, lambda i=i: self._click_card(i),
                            lambda i=i: self._hover_card(i))
                if i == self.hover_index and not selected:
                    pygame.draw.rect(surf, (70, 70, 130), rect.inflate(2, 2), 1)
                rarity = self.app.content.rarity(skin["rarity"])
                pygame.draw.rect(surf, rarity.color, (rect.x + 1, rect.y + 1, 2, rect.h - 2))
                if skin["rarity"] in ("mythic", "legendary"):
                    k = (math.sin(self.time * 3 + i * 0.9) + 1) / 2
                    glow = lerp_color(rarity.color, (255, 255, 255), k * 0.55)
                    pygame.draw.rect(surf, glow, rect.inflate(2, 2), 1)
                draw_pacman(surf, rect.x + 18, rect.y + 11, 7,
                            8 + 28 * abs(math.sin(self.time * 4)), RIGHT, skin, self.time)
                name = wrap_text(self.t(skin["name_key"]), FS_SMALL, rect.w - 40,
                                 max_lines=1)
                text(surf, name[0] if name else "", FS_SMALL,
                     YELLOW if selected else WHITE, (rect.x + 32, rect.y + 4), bold=selected)
                text(surf, self.t(rarity.label_key), FS_TINY,
                     rarity.color, (rect.x + 8, rect.y + 20))
                speed_label = (f"+{int(round(skin['speed'] * 100))}%"
                               if skin["speed"] > 0 else "")
                if speed_label:
                    text(surf, speed_label, FS_TINY, GREEN,
                         (rect.right - 8, rect.y + 20), anchor="topright")
                if equipped:
                    text(surf, self.t("equipped"), FS_TINY, GREEN,
                         (rect.x + 8, rect.y + 36))
                elif owned:
                    text(surf, self.t("owned"), FS_TINY, GRAY, (rect.x + 8, rect.y + 36))
                else:
                    locked = self._locked_skin(skin)
                    if locked is not None:
                        draw_lock(surf, rect.x + 12, rect.y + 42, rarity.color)
                        label = wrap_text(self._achievement_label(locked), FS_TINY,
                                          rect.w - 28, max_lines=1)
                        text(surf, label[0] if label else "", FS_TINY, rarity.color,
                             (rect.x + 20, rect.y + 36))
                    else:
                        draw_crystal(surf, rect.x + 11, rect.y + 42, 4)
                        text(surf, str(skin["price"]), FS_TINY, CRYSTAL,
                             (rect.x + 22, rect.y + 36))
                effect = self.app.content.effect(skin.get("effect"))
                if effect is not None:
                    lines = wrap_text(self.t(effect.name_key), FS_TINY,
                                      rect.w - 16, max_lines=2)
                    for j, line in enumerate(lines):
                        text(surf, line, FS_TINY, effect.color,
                             (rect.x + 8, rect.y + 52 + j * 14))
        self._draw_scrollbar(surf)
        if self.message:
            text(surf, self.message, FS_SMALL, ORANGE,
                 (LOGICAL_W // 2, 340), anchor="midtop", bold=True)
        elif self.items:
            skin = self.items[self.sel]
            effect = self.app.content.effect(skin.get("effect"))
            if effect is not None:
                line = f"{self.t(effect.name_key)}: {self.t(effect.desc_key)}"
                color = effect.color
            elif skin["speed"] > 0:
                line = self.t("skin_speed_only", n=int(round(skin["speed"] * 100)))
                color = GREEN
            else:
                line = self.t("skin_no_bonus")
                color = GRAY
            wrapped = wrap_text(line, FS_TINY, 462, max_lines=2)
            for j, part in enumerate(wrapped):
                text(surf, part, FS_TINY, color,
                     (LOGICAL_W // 2, 340 + j * 14), anchor="midtop")
        hint_bar(surf, [self.t("hint_shop"), self.t("hint_tab"),
                        self.t("hint_rarity")])


# ---------------------------------------------------------------------------
class AwardsScene(Scene):
    """Two tabs: achievements (one per row, scrollable) and hall of fame."""

    ACH_TOP = 74
    VIEW_BOTTOM = 332
    ROW_H = 58
    HEADER_H = 20
    GAP = 4
    HALL_ROW = 40
    HALL_GAP = 4

    def __init__(self, app):
        super().__init__(app)
        self.tab = 0
        self.scroll = 0
        self.play_music()

    # -- data ---------------------------------------------------------------
    def _switch_tab(self, tab):
        if tab == self.tab:
            return
        self.tab = tab
        self.sel = 0
        self.scroll = 0
        self.app.audio.play("menu_move")

    def _achievements(self):
        return self.app.content.achievements

    def _unlocked(self):
        return self.app.db.unlocked_achievement_ids()

    def _hall(self):
        return self.app.db.all_accounts()

    def _entries(self):
        unlocked = self._unlocked()
        entries = []
        for have, key in ((True, "awards_earned"), (False, "awards_not_earned")):
            group = [a for a in self._achievements() if (a.id in unlocked) == have]
            if group:
                entries.append(("header", key, len(group), have))
                entries.extend(("ach", a, have) for a in group)
        return entries

    def _ach_count(self):
        return sum(1 for entry in self._entries() if entry[0] == "ach")

    def _count(self):
        return self._ach_count() if self.tab == 0 else len(self._hall())

    # -- input --------------------------------------------------------------
    def _move(self, delta):
        count = self._count()
        if count <= 0:
            return
        self.sel = max(0, min(self.sel + delta, count - 1))
        self.app.audio.play("menu_move")

    def _back(self):
        self.app.audio.play("menu_back")
        self.app.change_scene(MenuScene(self.app))

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type == pygame.MOUSEWHEEL:
            self._move(-event.y)
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k == pygame.K_TAB:
            self._switch_tab(1 - self.tab)
        elif k in (pygame.K_UP, pygame.K_w):
            self._move(-1)
        elif k in (pygame.K_DOWN, pygame.K_s):
            self._move(1)
        elif k == pygame.K_ESCAPE:
            self._back()

    # -- drawing ------------------------------------------------------------
    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self.t("awards_title"), y=6)
        self.begin()
        self.target(back_button(surf, self.t("back")), self._back)
        labels = (self.t("awards_tab_achievements"), self.t("awards_tab_hall"))
        for i, rect in enumerate(
                (pygame.Rect(50, 32, 180, 18), pygame.Rect(250, 32, 180, 18))):
            self.draw_tab(surf, rect, labels[i], self.tab == i)
            self.target(rect, lambda i=i: self._switch_tab(i))
        if self.tab == 0:
            self._draw_achievements(surf)
        else:
            self._draw_hall(surf)
        hint_bar(surf, [self.t("hint_tab"), self.t("hint_nav"), self.t("hint_back")])

    # achievements ----------------------------------------------------------
    def _ach_layout(self):
        rows, positions = [], {}
        y = 0
        index = 0
        for entry in self._entries():
            height = self.HEADER_H if entry[0] == "header" else self.ROW_H
            rows.append((entry, y, height))
            if entry[0] == "ach":
                positions[index] = y
                index += 1
            y += height + self.GAP
        return rows, y, positions

    def _draw_achievements(self, surf):
        total = len(self._achievements())
        done = len(self._unlocked())
        text(surf, self.t("achievements_progress", done=done, total=total),
             FS_SMALL, GRAY, (16, 54))
        progress_bar(surf, (185, 57, 263, 6), done / max(1, total), color=GREEN)

        rows, content_h, positions = self._ach_layout()
        if not rows:
            return
        self.sel = max(0, min(self.sel, max(0, len(positions) - 1)))
        view_h = self.VIEW_BOTTOM - self.ACH_TOP
        sel_y = positions.get(self.sel, 0)
        if sel_y < self.scroll:
            self.scroll = sel_y
        elif sel_y + self.ROW_H > self.scroll + view_h:
            self.scroll = sel_y + self.ROW_H - view_h
        self.scroll = max(0, min(self.scroll, max(0, content_h - view_h)))

        clip = surf.subsurface((0, self.ACH_TOP, LOGICAL_W, view_h))
        index = 0
        for entry, y, height in rows:
            draw_y = y - self.scroll
            if draw_y + height < 0 or draw_y > view_h:
                if entry[0] == "ach":
                    index += 1
                continue
            if entry[0] == "header":
                self._draw_ach_header(clip, entry[1], entry[2], entry[3], draw_y)
            else:
                rect = pygame.Rect(16, draw_y, 430, height)
                self._draw_ach_row(clip, entry[1], entry[2], rect, index == self.sel)
                self.target(pygame.Rect(16, self.ACH_TOP + draw_y, 430, height),
                            lambda i=index: setattr(self, "sel", i),
                            lambda i=index: setattr(self, "sel", i))
                index += 1
        self._draw_scrollbar(surf, self.ACH_TOP, view_h, content_h)

    def _draw_ach_header(self, surf, key, count, have, y):
        color = GREEN if have else GRAY
        label = f"{self.t(key)} · {count}"
        text(surf, label, FS_SMALL, color, (18, y + 1), bold=True)
        line_x = 18 + text_width(label, FS_SMALL, True) + 8
        pygame.draw.line(surf, (45, 45, 78), (line_x, y + 8), (446, y + 8))

    def _draw_ach_row(self, surf, ach, have, rect, selected):
        secret = ach.hidden and not have
        pixel_panel(surf, rect, fill=(22, 22, 48) if have else (11, 11, 22))
        if selected:
            selector_brackets(surf, rect)
        if have:
            pygame.draw.rect(surf, ach.color, rect, 1)
        icon_rect = pygame.Rect(rect.x + 4, rect.y + 7, 44, 44)
        pygame.draw.rect(surf, (28, 28, 58), icon_rect)
        icon_color = (90, 90, 115) if secret else (ach.color if have else (100, 100, 130))
        pygame.draw.rect(surf, icon_color, icon_rect, 1)
        draw_badge_icon(surf, "question" if secret else ach.icon,
                        icon_rect.centerx, icon_rect.centery, icon_color, r=10)

        left = rect.x + 56
        right = rect.right - 92
        name = (self.t("achievement_secret_name") if secret else self.t(ach.name_key))
        name = wrap_text(name, FS_NORMAL, right - left, max_lines=1)
        text(surf, name[0] if name else "", FS_NORMAL,
             GRAY if secret else (ach.color if have else WHITE),
             (left, rect.y + 4), bold=True)
        desc = self.t("achievement_secret_desc") if secret else self.t(ach.desc_key)
        for line_no, line in enumerate(
                wrap_text(desc, FS_SMALL, right - left, max_lines=2)):
            text(surf, line, FS_SMALL, (200, 200, 225) if have else GRAY,
                 (left, rect.y + 23 + line_no * 14))

        # reserved right column: reward on top, state below
        column = rect.right - 12
        reward = "?" if secret else f"+{ach.reward}"
        draw_crystal(surf, column - text_width(reward, FS_SMALL) - 10, rect.y + 10, 3)
        text(surf, reward, FS_SMALL, CRYSTAL if have else GRAY,
             (column, rect.y + 4), anchor="topright")
        if have:
            text(surf, self.t("awards_received"), FS_TINY, GREEN,
                 (column, rect.y + 26), anchor="topright")
        else:
            draw_lock(surf, column - 44, rect.y + 38, GRAY)
            text(surf, self.t("locked"), FS_TINY, GRAY,
                 (column - 52, rect.y + 30), anchor="topright")

    # hall of fame ----------------------------------------------------------
    def _draw_hall(self, surf):
        accounts = self._hall()
        if not accounts:
            text(surf, self.t("hall_empty"), FS_NORMAL, GRAY,
                 (LOGICAL_W // 2, 160), anchor="midtop")
            return
        top = 60
        view_h = self.VIEW_BOTTOM - top
        row_h, gap = self.HALL_ROW, self.HALL_GAP
        content_h = len(accounts) * (row_h + gap)
        self.sel = max(0, min(self.sel, len(accounts) - 1))
        sel_y = self.sel * (row_h + gap)
        if sel_y < self.scroll:
            self.scroll = sel_y
        elif sel_y + row_h > self.scroll + view_h:
            self.scroll = sel_y + row_h - view_h
        self.scroll = max(0, min(self.scroll, max(0, content_h - view_h)))
        clip = surf.subsurface((0, top, LOGICAL_W, view_h))
        me = self.app.db.account_id
        medals = ((255, 205, 60), (200, 205, 225), (210, 140, 80))
        for index, acc in enumerate(accounts):
            y = index * (row_h + gap) - self.scroll
            if y + row_h < 0 or y > view_h:
                continue
            rect = pygame.Rect(16, y, 430, row_h)
            selected = index == self.sel
            is_me = acc["id"] == me
            pixel_panel(clip, rect, fill=(18, 18, 42) if is_me else BG_PANEL)
            if selected:
                selector_brackets(clip, rect)
            self.target(pygame.Rect(16, top + y, 430, row_h),
                        lambda i=index: setattr(self, "sel", i),
                        lambda i=index: setattr(self, "sel", i))
            rank_color = medals[index] if index < 3 else GRAY
            pygame.draw.circle(clip, rank_color, (rect.x + 18, rect.centery), 8)
            text(clip, str(index + 1), FS_SMALL, BG, (rect.x + 18, rect.centery),
                 anchor="center", bold=True)
            name = acc["username"] + (f"  ({self.t('hall_you')})" if is_me else "")
            text(clip, name, FS_NORMAL, YELLOW if is_me else WHITE,
                 (rect.x + 34, rect.y + 3), bold=is_me)
            details = (f"{self.t('hall_levels', n=acc['levels_done'])}   "
                       f"{self.t('hall_score', n=acc['total_score'])}   "
                       f"{self.t('hall_achievements', n=acc['achievements'])}")
            text(clip, details, FS_TINY, GRAY, (rect.x + 34, rect.y + 20))
            draw_crystal(clip, rect.right - 44, rect.centery, 4)
            text(clip, str(acc["crystals"]), FS_SMALL, CRYSTAL,
                 (rect.right - 12, rect.centery), anchor="midright")
        self._draw_scrollbar(surf, top, view_h, content_h)

    def _draw_scrollbar(self, surf, top, view_h, content_h):
        if content_h <= view_h:
            return
        track = pygame.Rect(452, top, 6, view_h)
        pygame.draw.rect(surf, (20, 20, 40), track)
        pygame.draw.rect(surf, PANEL_EDGE, track, 1)
        thumb_h = max(18, int(view_h * view_h / content_h))
        offset = int((view_h - thumb_h) * self.scroll / max(1, content_h - view_h))
        pygame.draw.rect(surf, YELLOW, (track.x + 1, top + offset, track.w - 2, thumb_h))


# ---------------------------------------------------------------------------
class SettingsScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.rows = ("display", "brightness", "language", "sfx", "music")
        self.play_music()

    # -- actions ------------------------------------------------------------
    def _adjust(self, delta):
        row = self.rows[self.sel]
        s = self.app.settings
        if row == "display":
            options = self.app.display_options()
            cur = s["display"] if s["display"] in options else options[0]
            index = options.index(cur)
            self.app.set_setting("display", options[(index + delta) % len(options)])
        elif row == "brightness":
            self.app.set_setting("brightness", max(50, min(150, s["brightness"] + delta * 10)))
        elif row == "sfx":
            self.app.set_setting("sfx", max(0, min(100, s["sfx"] + delta * 10)))
            self.app.audio.play("waka1")
        elif row == "music":
            self.app.set_setting("music", max(0, min(100, s["music"] + delta * 10)))
        elif row == "language":
            new = LANG_EN if s["language"] == LANG_RU else LANG_RU
            self.app.set_setting("language", new)
        self.app.audio.play("menu_move")

    def _set_slider(self, row, x):
        frac = max(0.0, min(1.0, (x - 250) / 140))
        if row == "brightness":
            value = int(round((50 + frac * 100) / 10) * 10)
            value = max(50, min(150, value))
        else:
            value = int(round(frac * 100 / 10) * 10)
        self.app.set_setting(row, value)
        if row == "sfx":
            self.app.audio.play("waka1")
        else:
            self.app.audio.play("menu_move")

    def _click_row(self, index):
        self.sel = index
        row = self.rows[index]
        if row in ("display", "language"):
            self._adjust(1)
        elif row in ("brightness", "sfx", "music"):
            if self._mouse_pos[0] >= 240:
                self._set_slider(row, self._mouse_pos[0])
            else:
                self.app.audio.play("menu_move")

    def _back(self):
        self.app.audio.play("menu_back")
        self.app.change_scene(MenuScene(self.app))

    # -- input --------------------------------------------------------------
    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        k = event.key
        if k in (pygame.K_UP, pygame.K_w):
            self.move(-1, len(self.rows))
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.move(1, len(self.rows))
        elif k == pygame.K_ESCAPE:
            self._back()
        elif k in (pygame.K_LEFT, pygame.K_a):
            self._adjust(-1)
        elif k in (pygame.K_RIGHT, pygame.K_d):
            self._adjust(1)

    # -- drawing ------------------------------------------------------------
    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self.t("settings_title"))
        self.begin()
        self.target(back_button(surf, self.t("back")), self._back)
        for i, row in enumerate(self.rows):
            y = 84 + i * 54
            selected = i == self.sel
            rect = pygame.Rect(70, y - 12, 340, 38)
            if selected:
                selector_brackets(surf, rect, pad=0)
            self.target(rect, lambda i=i: self._click_row(i), lambda i=i: self.hover(i))
            label = {
                "display": self.t("settings_display"),
                "brightness": self.t("settings_brightness"),
                "language": self.t("settings_language"),
                "sfx": self.t("settings_sfx"),
                "music": self.t("settings_music"),
            }[row]
            text(surf, label, FS_NORMAL, YELLOW if selected else WHITE,
                 (90, y), bold=selected)
            if row == "display":
                value = self.app.settings["display"]
                text(surf, f"◀  {self.app.display_label(value)}  ▶", FS_SMALL, CYAN,
                     (400, y + 2), anchor="topright")
            elif row == "language":
                lang = self.app.settings["language"]
                value = self.t("lang_ru") if lang == LANG_RU else self.t("lang_en")
                text(surf, f"◀  {value}  ▶", FS_SMALL, CYAN, (400, y + 2), anchor="topright")
            else:
                value = self.app.settings[row]
                fill = value - 50 if row == "brightness" else value
                slider(surf, (250, y + 4, 140, 7), fill, selected)
                text(surf, f"{value}%", FS_SMALL, CYAN, (470, y), anchor="topright")
        hint_bar(surf, [self.t("hint_adjust"), self.t("hint_back")])


# ---------------------------------------------------------------------------
class StoryScene(Scene):
    """Chapter intro and final epilogue narration."""

    def __init__(self, app, chapter: int | None = None, ending: bool = False):
        super().__init__(app)
        self.chapter = chapter
        self.ending = ending
        self.play_music()

    def _heading(self):
        if self.ending:
            return self.t("ending_title")
        return self.t(self.app.content.chapter(self.chapter).name_key)

    def _lore(self):
        key = "ending_lore" if self.ending else f"chapter_{self.chapter}_lore"
        return self.t(key)

    def _continue(self):
        self.app.audio.play("menu_select")
        if self.ending:
            self.app.change_scene(MenuScene(self.app))
        else:
            self.app.db.set_stat(f"story_seen_{self.chapter}", 1)
            self.app.change_scene(LevelSelectScene(self.app, self.chapter))

    def _skip(self):
        self.app.audio.play("menu_back")
        if self.ending:
            self.app.change_scene(MenuScene(self.app))
        else:
            self.app.change_scene(LevelSelectScene(self.app, self.chapter))

    def handle_event(self, event):
        if super().handle_event(event):
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._continue()
        elif event.key == pygame.K_ESCAPE:
            self._skip()

    def draw(self, surf):
        self.draw_bg(surf)
        title(surf, self._heading(), y=14)
        panel = pygame.Rect(40, 52, 400, 258)
        pixel_panel(surf, panel)
        content = self.app.content
        draw_pacman(surf, panel.x + 34, panel.y + 30, 12,
                    8 + 30 * abs(math.sin(self.time * 5)), RIGHT,
                    content.classic_skin, self.time)
        draw_ghost(surf, panel.x + 74, panel.y + 30, "shadow", LEFT,
                   content.enemy_color("shadow"), frame=int(self.time * 8))
        draw_ghost(surf, panel.x + 96, panel.y + 30, "ambusher", LEFT,
                   content.enemy_color("ambusher"), frame=int(self.time * 8))
        lines = wrap_text(self._lore(), FS_SMALL, panel.w - 28, max_lines=12)
        y = panel.y + 54
        for line in lines:
            text(surf, line, FS_SMALL, WHITE, (panel.x + 14, y))
            y += 16
        self.begin()
        buttons = (
            (pygame.Rect(LOGICAL_W // 2 - 118, 326, 140, 22), self.t("story_continue"),
             self._continue, True),
            (pygame.Rect(LOGICAL_W // 2 + 32, 326, 96, 22), self.t("story_skip"),
             self._skip, False),
        )
        for rect, label, action, primary in buttons:
            pygame.draw.rect(surf, (40, 36, 10) if primary else BG_PANEL, rect)
            pygame.draw.rect(surf, YELLOW if primary else PANEL_EDGE, rect, 1)
            text(surf, label, FS_SMALL, YELLOW if primary else GRAY,
                 rect.center, anchor="center", bold=primary)
            self.target(rect, action)
        hint_bar(surf, [self.t("story_hint")])
