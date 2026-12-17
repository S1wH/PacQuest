"""Global constants: resolution, palette, directions."""

# Logical (pixel-art) resolution. Everything is drawn at this size and
# afterwards upscaled with nearest-neighbour filtering -> crisp pixels.
LOGICAL_W = 480
LOGICAL_H = 384
FPS = 60

TILE = 16
MAZE_COLS = 28
MAZE_ROWS = 21
MAZE_W = MAZE_COLS * TILE          # 448
MAZE_H = MAZE_ROWS * TILE          # 336
HUD_H = LOGICAL_H - MAZE_H         # 48
MAZE_X = (LOGICAL_W - MAZE_W) // 2 # 16
MAZE_Y = HUD_H

HOUSE_TILE_X = 10
HOUSE_TILE_Y = 9
HOUSE_W = 8
HOUSE_H = 3
DOOR_TILES = ((13, 9), (14, 9))
EXIT_TILE = (13, 8)
SPAWN_TILE = (13, 19)
FRUIT_TILE = (13, 12)

# Palette ------------------------------------------------------------------
BG = (7, 7, 18)
BG_PANEL = (14, 14, 34)
PANEL_EDGE = (82, 82, 150)
WALL = (30, 30, 190)
WALL_HI = (86, 86, 255)
WALL_DARK = (12, 12, 70)
DOOR = (255, 160, 200)
PELLET = (255, 224, 170)
POWER = (255, 190, 90)
WHITE = (240, 240, 255)
GRAY = (180, 180, 210)
DARK_GRAY = (140, 140, 170)
YELLOW = (255, 222, 45)
ORANGE = (255, 150, 40)
RED = (235, 60, 70)
PINK = (255, 140, 190)
CYAN = (90, 230, 255)
GREEN = (90, 235, 140)
PURPLE = (190, 110, 255)
MAGENTA = (255, 90, 210)
CRYSTAL = (110, 235, 255)
BLUE = (60, 110, 255)
FRIGHT = (40, 60, 220)
FRIGHT_FLASH = (230, 230, 255)

# Directions ---------------------------------------------------------------
UP = (0, -1)
DOWN = (0, 1)
LEFT = (-1, 0)
RIGHT = (1, 0)
STOP = (0, 0)

DIR_LIST = (UP, LEFT, DOWN, RIGHT)
DIR_OPPOSITE = {UP: DOWN, DOWN: UP, LEFT: RIGHT, RIGHT: LEFT}
DIR_ANGLE = {RIGHT: 0, DOWN: 90, LEFT: 180, UP: 270}

# Gameplay tuning ----------------------------------------------------------
PACMAN_SPEED = 6.8          # tiles / second (before skin bonus)
GHOST_BASE_SPEED = 6.3
FRIGHT_SPEED_MULT = 0.55
EYES_SPEED = 13.0
START_LIVES = 3
FRIGHT_BASE_TIME = 8.0

# Mode schedule (scatter/chase), seconds. Last chase is endless.
MODE_SCHEDULE = (
    ("scatter", 6.0),
    ("chase", 18.0),
    ("scatter", 5.0),
    ("chase", 20.0),
    ("scatter", 4.0),
    ("chase", 99999.0),
)

# Font sizes (logical pixels).  Keep these large enough for legible letters:
# at 480x384 the whole frame is upscaled, so small glyphs are the bottleneck.
FS_TINY = 12
FS_SMALL = 13
FS_NORMAL = 14
FS_LARGE = 18
FS_TITLE = 24
FS_HUGE = 34
