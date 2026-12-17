"""Procedural pixel art, fonts and skins.  No external asset files."""

from __future__ import annotations

import colorsys
import math
from functools import lru_cache

import pygame

from .constants import *


# Fonts ---------------------------------------------------------------------
_FONT_NAMES = "dejavusansmono,dejavusans,liberationmono,freesans,notosansmono"
_font_cache: dict[tuple[int, bool], pygame.font.Font] = {}


def font(size: int, bold: bool = False) -> pygame.font.Font:
    key = (size, bold)
    cached = _font_cache.get(key)
    if cached is None:
        path = pygame.font.match_font(_FONT_NAMES)
        cached = pygame.font.Font(path, size) if path else pygame.font.Font(None, size)
        cached.set_bold(bold)
        _font_cache[key] = cached
    return cached


@lru_cache(maxsize=4096)
def _render_text(string: str, size: int, color: tuple, bold: bool, gap: int = 1):
    """Render text with antialiasing, supersampling and a letter gap.

    *size* is the final pixel height, *gap* the extra space between glyphs.
    Small sizes are drawn at 3x (or 2x) and downscaled smoothly, which keeps
    every letter distinct instead of merging into a blob.
    """
    factor = 3 if size <= 12 else (2 if size <= 18 else 1)
    if factor == 1:
        return font(size, bold).render(string, True, color)
    big = font(size * factor, bold)
    spaced = max(1, gap) * factor
    widths = [big.size(ch)[0] for ch in string]
    total_w = sum(widths) + spaced * max(0, len(string) - 1)
    height = big.get_height()
    canvas = pygame.Surface((max(1, total_w), max(1, height)), pygame.SRCALPHA)
    x = 0
    for ch, w in zip(string, widths):
        canvas.blit(big.render(ch, True, color), (x, 0))
        x += w + spaced
    return pygame.transform.smoothscale(
        canvas, (max(1, total_w // factor), max(1, height // factor)))


# Optional high-resolution text layer.  When active, text that would be drawn
# on the logical surface is rasterised at the window resolution instead, so
# letters stay perfectly sharp while the pixel-art is upscaled.
_text_layer = None
_dim_cache: dict[tuple[tuple[int, int], int], pygame.Surface] = {}


def set_text_layer(layer=None, logical=None, scale_x=1.0, scale_y=1.0, offset=(0, 0)):
    global _text_layer
    _text_layer = None if layer is None else (layer, logical, scale_x, scale_y, offset)


def dim_text_layer(alpha: int):
    if _text_layer is None:
        return
    layer = _text_layer[0]
    alpha = max(0, min(255, int(alpha)))
    key = (layer.get_size(), alpha)
    dim = _dim_cache.get(key)
    if dim is None:
        dim = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
        dim.fill((0, 0, 0, alpha))
        _dim_cache[key] = dim
    layer.blit(dim, (0, 0))


def text(surface, string, size, color, pos, anchor="topleft", bold=False, shadow=None):
    color = tuple(color)
    string = str(string)
    layer = _text_layer
    if layer is not None:
        layer_surf, logical, scale_x, scale_y, (off_x, off_y) = layer
        base = (0, 0)
        clip = None
        if surface is not logical:
            if surface.get_parent() is logical:
                base = surface.get_abs_offset()
                clip = pygame.Rect(base[0] * scale_x + off_x, base[1] * scale_y + off_y,
                                   surface.get_width() * scale_x,
                                   surface.get_height() * scale_y)
            else:
                layer = None
        if layer is not None:
            native_size = max(1, int(round(size * scale_y)))
            gap = max(1, int(round(scale_y)))
            native = _render_text(string, native_size, color, bold, gap)
            native_pos = ((pos[0] + base[0]) * scale_x + off_x,
                          (pos[1] + base[1]) * scale_y + off_y)
            native_rect = native.get_rect(**{anchor: native_pos})
            previous = layer_surf.get_clip()
            if clip is not None:
                layer_surf.set_clip(clip)
            if shadow is not None:
                shadow_img = _render_text(string, native_size, tuple(shadow), bold, gap)
                layer_surf.blit(shadow_img, native_rect.move(max(1, int(scale_x)),
                                                            max(1, int(scale_y))))
            layer_surf.blit(native, native_rect)
            layer_surf.set_clip(previous)
            measure = _render_text(string, size, color, bold, 1)
            return measure.get_rect(**{anchor: pos})
    img = _render_text(string, size, color, bold, 1)
    rect = img.get_rect(**{anchor: pos})
    if shadow is not None:
        surface.blit(_render_text(string, size, tuple(shadow), bold, 1), rect.move(1, 1))
    surface.blit(img, rect)
    return rect


def text_width(string, size, bold=False) -> int:
    return _render_text(str(string), size, WHITE, bold, 1).get_width()


# Colours -------------------------------------------------------------------
def lerp_color(a, b, k):
    k = max(0.0, min(1.0, k))
    return (
        int(a[0] + (b[0] - a[0]) * k),
        int(a[1] + (b[1] - a[1]) * k),
        int(a[2] + (b[2] - a[2]) * k),
    )


# Skins ---------------------------------------------------------------------
def skin_color(skin: dict, time: float):
    style = skin["style"]
    if style == "neon":
        k = (math.sin(time * 5.0) + 1.0) * 0.5
        return lerp_color(skin["color"], skin["accent"], k)
    if style == "rainbow":
        r, g, b = colorsys.hsv_to_rgb((time * 0.2) % 1.0, 0.68, 1.0)
        return int(r * 255), int(g * 255), int(b * 255)
    return skin["color"]


# Pac-Man -------------------------------------------------------------------
def _orbit(surface, cx, cy, radius, color, time, count=3, phase=0.0, squash=0.85):
    for i in range(count):
        angle = time * 2.3 + phase + i * (2 * math.pi / count)
        px = cx + math.cos(angle) * (radius + 3)
        py = cy + math.sin(angle) * (radius + 3) * squash
        pygame.draw.rect(surface, color, (int(px), int(py), 1, 1))


def draw_pacman(surface, cx, cy, radius, mouth_deg, facing, skin, time=0.0):
    """Mouth_deg: 0 (closed) .. 180 (vanished)."""
    color = skin_color(skin, time)
    angle = DIR_ANGLE.get(facing, 0)
    mouth_deg = max(0.0, min(180.0, mouth_deg))
    if mouth_deg >= 179.5:
        return
    n = 20
    a0 = math.radians(angle + mouth_deg)
    a1 = math.radians(angle - mouth_deg + 360)
    pts = [(cx, cy)]
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    pygame.draw.polygon(surface, color, pts)

    style = skin["style"]
    accent = skin["accent"]
    if style == "shadow":                     # legendary: void outline + embers
        pygame.draw.polygon(surface, accent, pts, 1)
        _orbit(surface, cx, cy, radius, accent, time, 3, 1.7, 0.95)
    elif style == "gold":                    # mythic: shine + sparkles
        pygame.draw.polygon(surface, (255, 175, 35), pts, 1)
        _orbit(surface, cx, cy, radius, (255, 255, 235), time, 4, 0.6)
        shine = time * 2.7
        sx = cx + math.cos(shine) * (radius - 2)
        sy = cy + math.sin(shine) * (radius - 2)
        pygame.draw.rect(surface, (255, 255, 255), (int(sx), int(sy), 1, 1))
    elif style == "royal":                  # mythic: crown + golden orbit
        _orbit(surface, cx, cy, radius, accent, time, 4, 0.0, 0.8)
        base_y = int(cy - radius - 2)
        crown = [(cx - 5, base_y), (cx - 5, base_y - 4), (cx - 2, base_y - 2),
                 (cx, base_y - 5), (cx + 2, base_y - 2), (cx + 5, base_y - 4),
                 (cx + 5, base_y)]
        pygame.draw.polygon(surface, accent, crown)
        pygame.draw.rect(surface, (120, 40, 160), (cx - 5, base_y, 10, 1))
        for jewel in (-3, 0, 3):
            pygame.draw.rect(surface, (255, 255, 255), (cx + jewel, base_y - 2, 1, 1))
    elif style == "neon":                   # legendary: pulsing ring + orbit
        ring = lerp_color(skin["color"], accent, (math.sin(time * 5) + 1) / 2)
        pygame.draw.circle(surface, ring, (cx, cy), int(radius + 2), 1)
        _orbit(surface, cx, cy, radius, accent, time, 4, 3.1)
    elif style == "rainbow":                # mythic: hue-cycling body
        _orbit(surface, cx, cy, radius, (255, 255, 255), time, 4, 1.2)
    elif style == "fire":                   # mythic: embers + flame tip
        _orbit(surface, cx, cy, radius, accent, time, 3, 0.9, 0.7)
        flicker = int((math.sin(time * 14) + 1) * 2)
        pygame.draw.polygon(surface, accent, [
            (cx - 3, cy - radius - 1), (cx, cy - radius - 5 - flicker),
            (cx + 3, cy - radius - 1)])
        pygame.draw.rect(surface, (255, 255, 220), (cx - 1, cy - int(radius) - 2, 2, 2))
    elif style == "star":                   # mythic: twinkling constellation
        _orbit(surface, cx, cy, radius, (255, 255, 255), time, 5, 0.3, 0.9)
        spots = ((radius, -radius), (-radius, radius // 2), (radius // 2, radius))
        sx, sy = spots[int(time * 6) % 3]
        pygame.draw.rect(surface, (255, 255, 255), (int(cx + sx), int(cy + sy), 1, 1))
    elif style == "ice":
        pygame.draw.rect(surface, WHITE, (cx - radius * 0.45, cy - radius * 0.6, 2, 1))


def draw_life(surface, cx, cy, skin):
    draw_pacman(surface, cx, cy, 4, 28, RIGHT, skin)


# Ghosts --------------------------------------------------------------------
def _eyes(surface, x, y, facing, frightened=False, hollow=False, gtype=""):
    if frightened:
        pygame.draw.rect(surface, WHITE, (x - 4, y - 3, 2, 2))
        pygame.draw.rect(surface, WHITE, (x + 2, y - 3, 2, 2))
        return
    eye_color = WHITE
    pupil_color = (30, 30, 160)
    for ex in (x - 4, x + 1):
        pygame.draw.rect(surface, eye_color, (ex, y - 3, 3, 4))
    dx = 1 if facing == RIGHT else (-1 if facing == LEFT else 0)
    dy = 1 if facing == DOWN else (-1 if facing == UP else 0)
    for ex in (x - 4, x + 1):
        px = ex + 1 + dx
        py = y - 2 + dy
        if gtype == "wanderer":
            px += (1 if (pygame.time.get_ticks() // 300) % 2 else -1)
        pygame.draw.rect(surface, pupil_color, (px, py, 1, 2))
    if gtype == "hunter":
        pygame.draw.line(surface, (120, 0, 90), (x - 5, y - 5), (x - 1, y - 4))
        pygame.draw.line(surface, (120, 0, 90), (x + 4, y - 5), (x, y - 4))
    elif gtype == "tank":
        pygame.draw.rect(surface, (20, 90, 40), (x - 6, y + 3, 12, 2))


def draw_ghost(surface, cx, cy, gtype, facing, body_color, frightened=False, flash=False,
               eaten=False, frame=0):
    x, y = int(cx), int(cy)
    r = 7 if gtype != "tank" else 8
    if eaten:
        _eyes(surface, x, y, facing, hollow=True, gtype="")
        return
    if frightened:
        color = FRIGHT_FLASH if flash else FRIGHT
    else:
        color = body_color

    # dome
    pygame.draw.circle(surface, color, (x, y - 1), r)
    pygame.draw.rect(surface, color, (x - r, y - 1, r * 2, 6))
    # wavy skirt
    bottom = y + 7 if gtype != "phantom" else y + 9
    pts = [(x - r, y + 4)]
    for i in range(6):
        px = x - r + (2 * r) * (i + 0.5) / 6
        py = bottom - 3 if (i + (frame // 8)) % 2 == 0 else bottom
        pts.append((px, py))
    pts.append((x + r, y + 4))
    pygame.draw.polygon(surface, color, pts)

    if frightened:
        _eyes(surface, x, y, facing, frightened=True)
        # zig-zag mouth
        for i in range(3):
            mx = x - 3 + i * 3
            my = y + 3 + (1 if i % 2 == 0 else 0)
            pygame.draw.rect(surface, WHITE, (mx, my, 2, 1))
        return

    _eyes(surface, x, y, facing, gtype=gtype)
    if gtype == "phantom":
        pygame.draw.rect(surface, (60, 30, 90), (x - 5, y + 5, 2, 2))
    elif gtype == "tank":
        pygame.draw.rect(surface, (190, 255, 200), (x - 5, y + 2, 10, 1))
        pygame.draw.rect(surface, (20, 90, 40), (x - 6, y + 3, 2, 2))
        pygame.draw.rect(surface, (20, 90, 40), (x + 4, y + 3, 2, 2))
    elif gtype == "ambusher":
        pygame.draw.rect(surface, (200, 60, 120), (x - 5, y - 5, 2, 1))
        pygame.draw.rect(surface, (200, 60, 120), (x + 3, y - 5, 2, 1))


# Pickups -------------------------------------------------------------------
def draw_pellet(surface, x, y):
    pygame.draw.rect(surface, PELLET, (x - 1, y - 1, 2, 2))


def draw_power(surface, x, y, time=0.0):
    r = 3 if (time * 4) % 2 < 1 else 4
    pygame.draw.circle(surface, POWER, (x, y), r)


def draw_fruit(surface, cx, cy, frame=0):
    cx, cy = int(cx), int(cy)
    pygame.draw.circle(surface, (225, 35, 60), (cx - 3, cy + 2), 3)
    pygame.draw.circle(surface, (250, 80, 90), (cx + 3, cy + 3), 3)
    pygame.draw.line(surface, (90, 200, 90), (cx - 3, cy - 1), (cx + 2, cy - 5))
    pygame.draw.line(surface, (90, 200, 90), (cx + 3, cy), (cx + 2, cy - 5))
    pygame.draw.circle(surface, (120, 230, 120), (cx + 3, cy - 6), 1)


def draw_crystal(surface, cx, cy, size=5, color=CRYSTAL):
    cx, cy = int(cx), int(cy)
    pts = [(cx, cy - size), (cx + size * 0.7, cy), (cx, cy + size), (cx - size * 0.7, cy)]
    pygame.draw.polygon(surface, color, pts)
    pygame.draw.polygon(surface, WHITE, pts, 1)
    pygame.draw.line(surface, WHITE, (cx, cy - size), (cx, cy + size), 1)


def wrap_text(string, size, max_width, max_lines=2, bold=False):
    """Split text into at most *max_lines* lines that fit *max_width*."""
    words = str(string).split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if text_width(candidate, size, bold) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
            if len(lines) >= max_lines:
                break
    if current and len(lines) < max_lines:
        lines.append(current)
    if lines and len(lines) == max_lines:
        consumed = len(" ".join(lines))
        if consumed < len(str(string)):
            last = lines[-1]
            while last and text_width(last + "…", size, bold) > max_width:
                last = last[:-1]
            lines[-1] = last + "…"
    return lines


def draw_badge_icon(surface, icon, cx, cy, color, r=7):
    """Small procedural icons for achievements."""
    cx, cy = int(cx), int(cy)
    if icon == "star":
        pts = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            rad = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rad * math.cos(angle), cy + rad * math.sin(angle)))
        pygame.draw.polygon(surface, color, pts)
    elif icon == "ghost":
        draw_ghost(surface, cx, cy, "phantom", LEFT, color, frame=0)
    elif icon == "flame":
        pygame.draw.polygon(surface, color, [
            (cx, cy - r), (cx + r * 0.8, cy + r * 0.5),
            (cx, cy + r * 0.15), (cx - r * 0.8, cy + r * 0.5)])
        pygame.draw.polygon(surface, (255, 255, 200), [
            (cx, cy - r * 0.2), (cx + r * 0.3, cy + r * 0.45),
            (cx - r * 0.3, cy + r * 0.45)])
    elif icon == "shield":
        pts = [(cx, cy - r), (cx + r * 0.8, cy - r * 0.5), (cx + r * 0.6, cy + r * 0.5),
               (cx, cy + r), (cx - r * 0.6, cy + r * 0.5), (cx - r * 0.8, cy - r * 0.5)]
        pygame.draw.polygon(surface, color, pts)
        pygame.draw.polygon(surface, (255, 255, 255), pts, 1)
    elif icon == "trophy":
        pygame.draw.rect(surface, color, (cx - 4, cy - r, 8, 7))
        pygame.draw.polygon(surface, color, [(cx - 4, cy - r + 1), (cx - 7, cy - r + 4),
                                            (cx - 4, cy - r + 6)])
        pygame.draw.polygon(surface, color, [(cx + 4, cy - r + 1), (cx + 7, cy - r + 4),
                                            (cx + 4, cy - r + 6)])
        pygame.draw.rect(surface, color, (cx - 1, cy - 1, 2, 4))
        pygame.draw.rect(surface, color, (cx - 4, cy + 3, 8, 2))
    elif icon == "crystal":
        draw_crystal(surface, cx, cy, r, color)
    elif icon == "crown":
        pts = [(cx - r, cy + r * 0.6), (cx - r, cy - r * 0.5), (cx - r * 0.4, cy + r * 0.1),
               (cx, cy - r), (cx + r * 0.4, cy + r * 0.1), (cx + r, cy - r * 0.5),
               (cx + r, cy + r * 0.6)]
        pygame.draw.polygon(surface, color, pts)
        pygame.draw.rect(surface, color, (cx - r, cy + r * 0.6, 2 * r, 2))
    elif icon == "skull":
        pygame.draw.circle(surface, color, (cx, cy - 1), r)
        pygame.draw.rect(surface, color, (cx - 3, cy + 2, 6, 4))
        pygame.draw.rect(surface, BG, (cx - 3, cy - 3, 2, 3))
        pygame.draw.rect(surface, BG, (cx + 1, cy - 3, 2, 3))
        pygame.draw.rect(surface, BG, (cx - 1, cy + 3, 1, 2))
        pygame.draw.rect(surface, BG, (cx + 1, cy + 3, 1, 2))
    elif icon == "flag":
        pygame.draw.rect(surface, (210, 210, 230), (cx - int(r * 0.7), cy - r, 2, 2 * r))
        pygame.draw.polygon(surface, color, [
            (cx - int(r * 0.5), cy - r), (cx + r, cy - int(r * 0.35)),
            (cx - int(r * 0.5), cy + int(r * 0.2))])
        pygame.draw.rect(surface, (255, 255, 255), (cx - int(r * 0.5) + 1, cy - r + 2, 2, 1))
    elif icon == "bolt":
        pts = [(cx - int(r * 0.2), cy - r), (cx + int(r * 0.6), cy - r),
               (cx + int(r * 0.1), cy - int(r * 0.1)), (cx + int(r * 0.5), cy - int(r * 0.1)),
               (cx - int(r * 0.6), cy + r), (cx - int(r * 0.1), cy + int(r * 0.1)),
               (cx - int(r * 0.5), cy + int(r * 0.1))]
        pygame.draw.polygon(surface, color, pts)
        pygame.draw.polygon(surface, (255, 255, 255), [
            (cx - int(r * 0.1), cy - int(r * 0.7)), (cx + int(r * 0.2), cy - int(r * 0.7)),
            (cx - int(r * 0.1), cy - int(r * 0.2))])
    elif icon == "medal":
        pygame.draw.polygon(surface, (220, 80, 80), [
            (cx - int(r * 0.5), cy - r), (cx - int(r * 0.05), cy - r),
            (cx + int(r * 0.15), cy - int(r * 0.15)), (cx - int(r * 0.3), cy - int(r * 0.15))])
        pygame.draw.polygon(surface, (80, 140, 255), [
            (cx + int(r * 0.1), cy - r), (cx + int(r * 0.55), cy - r),
            (cx + int(r * 0.35), cy - int(r * 0.15)), (cx - int(r * 0.05), cy - int(r * 0.15))])
        pygame.draw.circle(surface, color, (cx, cy + int(r * 0.3)), int(r * 0.65))
        pygame.draw.circle(surface, (255, 255, 255), (cx, cy + int(r * 0.3)), int(r * 0.65), 1)
        pygame.draw.circle(surface, (255, 255, 220), (cx, cy + int(r * 0.3)),
                           max(1, int(r * 0.22)))
    elif icon == "maze":
        pygame.draw.rect(surface, color, (cx - r, cy - r, 2 * r, 2 * r), 1)
        pygame.draw.line(surface, color, (cx - r, cy - int(r * 0.4)), (cx, cy - int(r * 0.4)))
        pygame.draw.line(surface, color, (cx, cy - int(r * 0.4)), (cx, cy + int(r * 0.2)))
        pygame.draw.line(surface, color, (cx + r, cy + int(r * 0.1)), (cx - int(r * 0.4), cy + int(r * 0.1)))
        pygame.draw.line(surface, color, (cx - int(r * 0.4), cy + int(r * 0.1)),
                         (cx - int(r * 0.4), cy + r))
        pygame.draw.rect(surface, (255, 255, 255), (cx - r + 1, cy - r + 1, 1, 1))
    elif icon == "mask":
        pygame.draw.ellipse(surface, color, (cx - r, cy - int(r * 0.8), 2 * r, int(r * 1.5)))
        pygame.draw.rect(surface, BG, (cx - int(r * 0.55), cy - int(r * 0.3),
                                      int(r * 0.35), int(r * 0.3)))
        pygame.draw.rect(surface, BG, (cx + int(r * 0.2), cy - int(r * 0.3),
                                      int(r * 0.35), int(r * 0.3)))
        pygame.draw.line(surface, (255, 255, 255), (cx - int(r * 0.5), cy + int(r * 0.35)),
                         (cx + int(r * 0.5), cy + int(r * 0.35)))
    elif icon == "cherry":
        pygame.draw.circle(surface, color, (cx - 4, cy + 3), max(2, r // 2))
        pygame.draw.circle(surface, (255, 150, 160), (cx + 4, cy + 4), max(2, r // 2))
        pygame.draw.line(surface, (90, 210, 90), (cx - 4, cy), (cx + 2, cy - 6))
        pygame.draw.line(surface, (90, 210, 90), (cx + 4, cy + 1), (cx + 2, cy - 6))
        pygame.draw.circle(surface, (130, 235, 130), (cx + 3, cy - 7), 1)
    elif icon == "rocket":
        pygame.draw.polygon(surface, color, [(cx, cy - r), (cx + 3, cy + 2),
                                            (cx, cy + r // 2), (cx - 3, cy + 2)])
        pygame.draw.polygon(surface, (255, 140, 40), [(cx - 2, cy + 2), (cx, cy + r),
                                                     (cx + 2, cy + 2)])
        pygame.draw.rect(surface, (255, 240, 120), (cx - 1, cy + 3, 2, 3))
        pygame.draw.polygon(surface, (200, 200, 230), [(cx - 3, cy + 1), (cx - 5, cy + 5),
                                                       (cx - 2, cy + 4)])
        pygame.draw.polygon(surface, (200, 200, 230), [(cx + 3, cy + 1), (cx + 5, cy + 5),
                                                       (cx + 2, cy + 4)])
        pygame.draw.circle(surface, (255, 255, 255), (cx, cy - 2), 1)
    elif icon == "heart":
        pygame.draw.circle(surface, color, (cx - r // 2, cy - r // 3), r // 2)
        pygame.draw.circle(surface, color, (cx + r // 2, cy - r // 3), r // 2)
        pygame.draw.polygon(surface, color, [(cx - r, cy - r // 6), (cx + r, cy - r // 6),
                                            (cx, cy + r)])
        pygame.draw.rect(surface, (255, 255, 255), (cx - r // 2 - 1, cy - r // 2, 1, 1))
    elif icon == "eye":
        pygame.draw.ellipse(surface, color, (cx - r, cy - r // 2, 2 * r, r))
        pygame.draw.circle(surface, (20, 30, 70), (cx, cy), max(2, r // 2))
        pygame.draw.circle(surface, (255, 255, 255), (cx - 1, cy - 1), 1)
    elif icon == "clock":
        pygame.draw.circle(surface, color, (cx, cy), r, 1)
        pygame.draw.line(surface, color, (cx, cy), (cx, cy - r + 3))
        pygame.draw.line(surface, color, (cx, cy), (cx + r - 4, cy + 1))
        pygame.draw.rect(surface, (255, 255, 255), (cx - 1, cy - r, 2, 1))
    elif icon == "diamond":
        pts = [(cx, cy - r), (cx + r, cy - 2), (cx, cy + r), (cx - r, cy - 2)]
        pygame.draw.polygon(surface, color, pts)
        pygame.draw.polygon(surface, (255, 255, 255),
                            [(cx, cy - r), (cx + r, cy - 2), (cx, cy + 1), (cx - r, cy - 2)], 1)
        pygame.draw.line(surface, (255, 255, 255), (cx, cy + 1), (cx, cy + r))
    elif icon == "planet":
        pygame.draw.circle(surface, color, (cx, cy), r - 2)
        pygame.draw.ellipse(surface, (255, 230, 140), (cx - r, cy - 3, 2 * r, 7), 1)
        pygame.draw.circle(surface, (255, 255, 255), (cx - 2, cy - 2), 1)
    elif icon == "spark":
        pts = [(cx, cy - r), (cx + 2, cy - 2), (cx + r, cy), (cx + 2, cy + 2),
               (cx, cy + r), (cx - 2, cy + 2), (cx - r, cy), (cx - 2, cy - 2)]
        pygame.draw.polygon(surface, color, pts)
        pygame.draw.circle(surface, (255, 255, 255), (cx, cy), 1)
    elif icon == "infinity":
        pygame.draw.circle(surface, color, (cx - r // 2, cy), max(3, r // 2), 2)
        pygame.draw.circle(surface, color, (cx + r // 2, cy), max(3, r // 2), 2)
        pygame.draw.rect(surface, (255, 255, 255), (cx - 1, cy - 1, 2, 2))
    elif icon == "question":
        text(surface, "?", int(r * 2.2), color, (cx, cy), anchor="center", bold=True)
    else:
        pygame.draw.circle(surface, color, (cx, cy), r)


def draw_lock(surface, cx, cy, color=GRAY):
    cx, cy = int(cx), int(cy)
    pygame.draw.rect(surface, color, (cx - 4, cy - 1, 8, 6))
    pygame.draw.rect(surface, BG, (cx - 1, cy + 1, 2, 2))
    pygame.draw.arc(surface, color, (cx - 3, cy - 6, 6, 8), 0, math.pi, 1)
