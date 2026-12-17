"""Shared pixel-UI drawing helpers."""

from __future__ import annotations

import math

import pygame

from .assets import draw_crystal, draw_ghost, draw_pacman, text, text_width
from .constants import *
from .mazes import Maze

_menu_bg = None


def menu_background(surface, time: float, content) -> None:
    global _menu_bg
    if _menu_bg is None:
        bg = pygame.Surface((LOGICAL_W, LOGICAL_H))
        bg.fill(BG)
        maze = Maze(content.mazes[0]["rows"]).background().copy()
        maze.set_alpha(20)
        bg.blit(maze, ((LOGICAL_W - MAZE_W) // 2, (LOGICAL_H - MAZE_H) // 2))
        for y in range(8, LOGICAL_H, 16):
            for x in range(8, LOGICAL_W, 16):
                if (x // 8 + y // 8) % 3 == 0:
                    bg.set_at((x, y), (18, 18, 42))
        _menu_bg = bg
    surface.blit(_menu_bg, (0, 0))
    # little chase animation along the bottom
    y = LOGICAL_H - 26
    for x in range(24, LOGICAL_W - 24, 14):
        pygame.draw.rect(surface, (60, 55, 40), (x, y, 2, 2))
    x = int((time * 46) % (LOGICAL_W + 120)) - 60
    draw_ghost(surface, x + 34, y, "ambusher", LEFT,
               content.enemy_color("ambusher"), frame=int(time * 8))
    draw_pacman(surface, x, y, 7, 8 + 30 * abs(math.sin(time * 9)), RIGHT,
                content.classic_skin, time)


def pixel_panel(surface, rect, fill=BG_PANEL, border=PANEL_EDGE, shadow=True):
    rect = pygame.Rect(rect)
    if shadow:
        pygame.draw.rect(surface, (3, 3, 9), rect.move(2, 2))
    pygame.draw.rect(surface, fill, rect)
    pygame.draw.rect(surface, border, rect, 1)
    inner = rect.inflate(-6, -6)
    if inner.width > 4 and inner.height > 4:
        pygame.draw.rect(surface, (26, 26, 58), inner, 1)
    # pixel corner notches
    for cx, cy in ((rect.left, rect.top), (rect.right - 2, rect.top),
                   (rect.left, rect.bottom - 2), (rect.right - 2, rect.bottom - 2)):
        pygame.draw.rect(surface, BG, (cx, cy, 2, 2))


def selector_brackets(surface, rect, color=YELLOW, pad=2, size=4):
    rect = pygame.Rect(rect).inflate(pad * 2, pad * 2)
    x, y, w, h = rect
    for (cx, cy, dx, dy) in (
        (x, y, 1, 1), (x + w - size, y, -1, 1),
        (x, y + h - size, 1, -1), (x + w - size, y + h - size, -1, -1),
    ):
        sx = cx if dx > 0 else cx + size
        sy = cy if dy > 0 else cy + size
        pygame.draw.rect(surface, color, (min(cx, sx), cy, size, 1))
        pygame.draw.rect(surface, color, (cx, min(cy, sy), 1, size))


def wallet(surface, crystals: int):
    w = text_width(str(crystals), FS_NORMAL, True)
    draw_crystal(surface, LOGICAL_W - 16 - w - 10, 14, 5)
    text(surface, str(crystals), FS_NORMAL, CRYSTAL, (LOGICAL_W - 12, 9), anchor="topright", bold=True)


def back_button(surface, label):
    rect = pygame.Rect(10, 8, 66, 16)
    pygame.draw.rect(surface, BG_PANEL, rect)
    pygame.draw.rect(surface, PANEL_EDGE, rect, 1)
    text(surface, "◀ " + label, FS_TINY, GRAY, rect.center, anchor="center")
    return rect


def hint_bar(surface, hints, y=LOGICAL_H - 14):
    label = "   ".join(hints)
    text(surface, label, FS_TINY, GRAY, (LOGICAL_W // 2, y), anchor="midtop")


def title(surface, label, y=16, color=YELLOW):
    text(surface, label, FS_LARGE, color, (LOGICAL_W // 2, y), anchor="midtop", bold=True, shadow=(80, 60, 0))


def progress_bar(surface, rect, ratio, color=CRYSTAL, bg=(30, 30, 60)):
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, bg, rect)
    fill = rect.copy()
    fill.width = int(rect.width * max(0.0, min(1.0, ratio)))
    if fill.width > 0:
        pygame.draw.rect(surface, color, fill)
    pygame.draw.rect(surface, PANEL_EDGE, rect, 1)


def slider(surface, rect, value, selected, color=YELLOW):
    rect = pygame.Rect(rect)
    value = max(0, min(100, value))
    pygame.draw.rect(surface, (30, 30, 60), rect)
    fill = rect.copy()
    fill.width = int(rect.width * value / 100)
    pygame.draw.rect(surface, CYAN if selected else (70, 120, 150), fill)
    pygame.draw.rect(surface, PANEL_EDGE, rect, 1)
    knob_x = rect.x + int(rect.width * value / 100)
    pygame.draw.rect(surface, color if selected else GRAY, (knob_x - 2, rect.y - 3, 4, rect.height + 6))


def menu_item(surface, label, x, y, selected, size=FS_NORMAL, color=None, anchor="midtop"):
    col = color or (YELLOW if selected else GRAY)
    rect = text(surface, label, size, col, (x, y), anchor=anchor, bold=selected)
    if selected:
        ax = rect.left - 12 if anchor.endswith("left") or anchor == "midtop" else rect.left - 12
        blink = (pygame.time.get_ticks() // 250) % 2 == 0
        if blink:
            pygame.draw.polygon(surface, YELLOW,
                                [(ax, rect.centery - 3), (ax + 5, rect.centery), (ax, rect.centery + 3)])
    return rect
