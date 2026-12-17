"""Maze rendering.  Maze layouts themselves are stored in SQLite."""

from __future__ import annotations

import pygame

from .constants import *


class Maze:
    def __init__(self, rows):
        self.grid = [list(row) for row in rows]
        self.rows = len(self.grid)
        self.cols = len(self.grid[0])
        self.pellets: dict[tuple[int, int], str] = {}
        for y in range(self.rows):
            for x in range(self.cols):
                c = self.grid[y][x]
                if c == ".":
                    self.pellets[(x, y)] = "dot"
                elif c == "o":
                    self.pellets[(x, y)] = "power"
        self.total_pellets = len(self.pellets)
        self._bg = None

    # Geometry --------------------------------------------------------------
    def wall_at(self, tx: int, ty: int, ghost: bool = False) -> bool:
        tx %= self.cols
        if ty < 0 or ty >= self.rows:
            return True
        c = self.grid[ty][tx]
        if c == "#":
            return True
        if c == "D":
            return not ghost
        return False

    def open_at(self, tx: int, ty: int, ghost: bool = False) -> bool:
        return not self.wall_at(tx, ty, ghost)

    def eat_pellet(self, tx: int, ty: int):
        return self.pellets.pop((tx, ty), None)

    # Rendering -------------------------------------------------------------
    def background(self) -> pygame.Surface:
        if self._bg is not None:
            return self._bg
        surf = pygame.Surface((MAZE_W, MAZE_H))
        surf.fill(BG)
        for y in range(self.rows):
            for x in range(self.cols):
                c = self.grid[y][x]
                px, py = x * TILE, y * TILE
                if c == "#":
                    for dx, dy, rect in (
                        (-1, 0, (0, 0, 2, TILE)),
                        (1, 0, (TILE - 2, 0, 2, TILE)),
                        (0, -1, (0, 0, TILE, 2)),
                        (0, 1, (0, TILE - 2, TILE, 2)),
                    ):
                        if not self.wall_at(x + dx, y + dy):
                            pygame.draw.rect(
                                surf, WALL, (px + rect[0], py + rect[1], rect[2], rect[3]))
                            if dx:
                                ix = px + (1 if dx < 0 else TILE - 3)
                                pygame.draw.rect(surf, WALL_HI, (ix, py, 1, TILE))
                            elif dy:
                                iy = py + (1 if dy < 0 else TILE - 3)
                                pygame.draw.rect(surf, WALL_HI, (px, iy, TILE, 1))
                elif c == "D":
                    pygame.draw.rect(surf, DOOR, (px, py + 6, TILE, 4))
        self._bg = surf
        return surf
