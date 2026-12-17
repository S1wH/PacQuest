"""Movement, Pac-Man and the ghost AI."""

from __future__ import annotations

import math
import random
from collections import deque

from .constants import *

EPS = 1e-6


class Mover:
    """Grid-locked smooth movement in tile coordinates."""

    def __init__(self, tx=0, ty=0):
        self.x = tx + 0.5
        self.y = ty + 0.5
        self.dir = STOP

    def set_tile(self, tx, ty):
        self.x, self.y = tx + 0.5, ty + 0.5

    def tile(self):
        return int(self.x) % MAZE_COLS, int(self.y)

    def wrap(self):
        if self.x < 0:
            self.x += MAZE_COLS
        elif self.x >= MAZE_COLS:
            self.x -= MAZE_COLS

    def advance(self, dist, wall_fn, on_center):
        remaining = dist
        guard = 0
        while remaining > EPS and guard < 4:
            guard += 1
            tx, ty = int(self.x), int(self.y)
            cx, cy = tx + 0.5, ty + 0.5
            if abs(self.x - cx) < 1e-4 and abs(self.y - cy) < 1e-4:
                self.x, self.y = cx, cy
                on_center(tx, ty)
                if self.dir == STOP:
                    return
                if wall_fn(tx + self.dir[0], ty + self.dir[1]):
                    return
            if self.dir[0] > 0:
                nx = math.floor(self.x - 0.5 + 1e-9) + 1.5
            elif self.dir[0] < 0:
                nx = math.ceil(self.x - 0.5 - 1e-9) - 0.5
            else:
                nx = self.x
            if self.dir[1] > 0:
                ny = math.floor(self.y - 0.5 + 1e-9) + 1.5
            elif self.dir[1] < 0:
                ny = math.ceil(self.y - 0.5 - 1e-9) - 0.5
            else:
                ny = self.y
            d = abs(nx - self.x) + abs(ny - self.y)
            if d < 1e-9:
                d = 1.0
            step = min(remaining, d)
            self.x += self.dir[0] * step
            self.y += self.dir[1] * step
            remaining -= step
            if step >= d - 1e-9:
                self.x, self.y = nx, ny
            self.wrap()


class Pacman(Mover):
    def __init__(self, skin, spawn=SPAWN_TILE):
        super().__init__(*spawn)
        self.skin = skin
        self.speed_mult = 1.0 + float(skin.get("speed", 0.0))
        self.speed_boost = 0.0
        self.untrackable = False
        self.dir = LEFT
        self.want = LEFT
        self.anim = 0.0
        self.maze = None

    def reset(self, spawn=SPAWN_TILE):
        self.set_tile(*spawn)
        self.dir = LEFT
        self.want = LEFT
        self.anim = 0.0
        self.speed_boost = 0.0

    def update(self, dt, maze):
        self.maze = maze
        if self.want != STOP and self.want == DIR_OPPOSITE.get(self.dir):
            self.dir = self.want
        speed = PACMAN_SPEED * (self.speed_mult + self.speed_boost)
        self.advance(speed * dt, lambda tx, ty: maze.wall_at(tx, ty), self._decide)
        if self.dir != STOP:
            self.anim += dt

    def _decide(self, tx, ty):
        if self.want != STOP and self.maze.open_at(tx + self.want[0], ty + self.want[1]):
            self.dir = self.want

    def mouth(self):
        return 8.0 + 32.0 * abs(math.sin(self.anim * 11.0))


class Ghost(Mover):
    SPEED_MOD = {"hunter": 1.18, "tank": 0.82, "phantom": 1.05}

    def __init__(self, gtype, slot, speed_mult, release_delay, slot_index=0):
        super().__init__(int(slot[0]), int(slot[1]))
        self.x, self.y = slot
        self.gtype = gtype
        self.speed_mult = speed_mult
        self.release = release_delay
        self.state = "house"
        self.dir = LEFT
        self.frightened = False
        self.hp = 2 if gtype == "tank" else 1
        self.path: list[tuple[int, int]] = []
        self.bob = random.random() * 6.28
        self.slot_index = slot_index
        self.stun = 0.0

    # -- helpers ------------------------------------------------------------
    def speed(self):
        base = GHOST_BASE_SPEED * self.speed_mult * self.SPEED_MOD.get(self.gtype, 1.0)
        if self.frightened:
            base *= FRIGHT_SPEED_MULT
        return base

    def _target(self, pacman, ghosts, mode):
        px, py = pacman.tile()
        corners = {
            "shadow": (MAZE_COLS - 2, 1),
            "ambusher": (1, 1),
            "flanker": (MAZE_COLS - 2, MAZE_ROWS - 2),
            "wanderer": (1, MAZE_ROWS - 2),
            "tank": (MAZE_COLS - 2, MAZE_ROWS // 2),
        }
        if getattr(pacman, "untrackable", False):
            return corners.get(self.gtype, (MAZE_COLS // 2, MAZE_ROWS // 2))
        if mode == "scatter" and self.gtype in corners:
            return corners[self.gtype]
        dx, dy = pacman.dir
        if self.gtype == "shadow":
            return px, py
        if self.gtype == "ambusher":
            return px + 4 * dx, py + 4 * dy
        if self.gtype == "flanker":
            ax, ay = px + 2 * dx, py + 2 * dy
            if ghosts:
                bx, by = ghosts[0].tile()
            else:
                bx, by = px, py
            return 2 * ax - bx, 2 * ay - by
        if self.gtype == "wanderer":
            tx, ty = self.tile()
            if (tx - px) ** 2 + (ty - py) ** 2 > 64:
                return px, py
            return 1, MAZE_ROWS - 2
        return px, py

    def _can_enter(self, maze, tx, ty):
        if maze.wall_at(tx, ty, ghost=True):
            return False
        if (tx % maze.cols, ty) in DOOR_TILES:
            return False
        return True

    # -- house --------------------------------------------------------------
    def _exit_house(self, dt):
        spd = 2.4
        target_x, target_y = 13.5, 8.5
        if abs(self.x - target_x) > 0.02:
            self.x += math.copysign(min(spd * dt, abs(self.x - target_x)), target_x - self.x)
        elif self.y > target_y + 1e-3:
            self.y -= min(spd * dt, self.y - target_y)
        else:
            self.x, self.y = target_x, target_y
            self.state = "active"
            self.dir = LEFT

    def _enter_house(self, dt):
        spd = 2.8
        target_x, target_y = 13.5, 10.5
        if abs(self.x - target_x) > 0.02:
            self.x += math.copysign(min(spd * dt, abs(self.x - target_x)), target_x - self.x)
        elif self.y < target_y - 1e-3:
            self.y += min(spd * dt, target_y - self.y)
        else:
            self.x, self.y = target_x, target_y
            self.state = "house"
            self.release = 0.7
            self.frightened = False
            self.hp = 2 if self.gtype == "tank" else 1

    # -- eyes ---------------------------------------------------------------
    def _compute_path(self, maze, goal):
        start = self.tile()
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            for d in DIR_LIST:
                nx, ny = cur[0] + d[0], cur[1] + d[1]
                if nx < 0 or nx >= maze.cols or ny < 0 or ny >= maze.rows:
                    continue
                nxt = (nx, ny)
                if nxt in prev:
                    continue
                if maze.wall_at(nx, ny, ghost=True):
                    continue
                prev[nxt] = cur
                q.append(nxt)
        if goal not in prev:
            return []
        path = []
        cur = goal
        while cur != start:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        return path

    def _follow_path(self, tx, ty):
        while self.path and self.path[0] == (tx, ty):
            self.path.pop(0)
        if not self.path:
            self.dir = STOP
            return
        nx, ny = self.path[0]
        self.dir = (nx - tx, ny - ty)

    # -- main update --------------------------------------------------------
    def update(self, dt, maze, pacman, ghosts, mode):
        if self.state == "house":
            self.release -= dt
            if self.release <= 0:
                self.state = "exiting"
        elif self.state == "exiting":
            self._exit_house(dt)
        elif self.state == "entering":
            self._enter_house(dt)
        elif self.state == "eaten":
            self._follow_path(*self.tile())
            if not self.path:
                self.state = "entering"
                return
            self.advance(EYES_SPEED * dt,
                         lambda tx, ty: maze.wall_at(tx, ty, ghost=True),
                         lambda tx, ty: self._follow_path(tx, ty))
            if self.tile() == EXIT_TILE and not self.path:
                self.state = "entering"
                self.x, self.y = 13.5, 8.5
        else:
            self.advance(
                self.speed() * dt,
                lambda tx, ty: maze.wall_at(tx, ty, ghost=True),
                lambda tx, ty: self._decide(tx, ty, maze, pacman, ghosts, mode),
            )

    def _decide(self, tx, ty, maze, pacman, ghosts, mode):
        options = []
        reverse = DIR_OPPOSITE.get(self.dir)
        allow_reverse = self.gtype == "phantom"
        for d in DIR_LIST:
            if d == reverse and not allow_reverse:
                continue
            if not self._can_enter(maze, tx + d[0], ty + d[1]):
                continue
            options.append(d)
        if not options:
            if reverse:
                self.dir = reverse
            return
        if self.frightened:
            self.dir = random.choice(options)
        elif self.gtype == "phantom" and random.random() < 0.10:
            self.dir = random.choice(options)
        else:
            target = self._target(pacman, ghosts, mode)
            self.dir = min(
                options,
                key=lambda d: (tx + d[0] - target[0]) ** 2 + (ty + d[1] - target[1]) ** 2,
            )

    def eat(self, maze):
        self.state = "eaten"
        self.frightened = False
        self.path = self._compute_path(maze, EXIT_TILE)

    def draw_xy(self, time):
        if self.state == "house":
            return self.x, self.y + math.sin(time * 3 + self.bob) * 0.12
        return self.x, self.y
