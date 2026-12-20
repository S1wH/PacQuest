"""Chiptune synthesis: music and SFX generated at runtime (no asset files)."""

from __future__ import annotations

import array
import math
import random

import pygame

SR = 44100          # mixer rate
GEN = 22050         # synthesis rate (upsampled x2 -> cheaper startup)


def midi(n: int) -> float:
    return 440.0 * (2.0 ** ((n - 69) / 12.0))


def _square(phase: float) -> float:
    return 1.0 if (phase % 1.0) < 0.5 else -1.0


def _triangle(phase: float) -> float:
    p = phase % 1.0
    return 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p


def _saw(phase: float) -> float:
    return 2.0 * (phase % 1.0) - 1.0


_WAVE_TABLE_N = 512
_wave_tables: dict = {}
_env_cache: dict = {}


def _wave_table(wave):
    table = _wave_tables.get(wave)
    if table is None:
        table = tuple(wave(k / _WAVE_TABLE_N) for k in range(_WAVE_TABLE_N))
        _wave_tables[wave] = table
    return table


def _envelope(n, attack, decay):
    key = (n, attack, decay)
    env = _env_cache.get(key)
    if env is None:
        atk = max(1.0, attack * GEN)
        inv_n = 1.0 / n
        env = [min(1.0, i / atk) * ((1.0 - i * inv_n) ** decay) for i in range(n)]
        if len(_env_cache) > 64:
            _env_cache.clear()
        _env_cache[key] = env
    return env


def _tone(freq, dur, wave=_square, gain=0.25, freq_end=None, attack=0.006, decay=1.6):
    n = max(1, int(GEN * dur))
    out = [0.0] * n
    table = _wave_table(wave)
    mask = _WAVE_TABLE_N - 1
    env = _envelope(n, attack, decay)
    phase = 0.0
    inv_n = 1.0 / n
    if freq_end is None:
        inc = freq / GEN
        for i in range(n):
            phase += inc
            out[i] = table[int(phase * _WAVE_TABLE_N) & mask] * gain * env[i]
    else:
        delta = freq_end - freq
        for i in range(n):
            phase += (freq + delta * i * inv_n) / GEN
            out[i] = table[int(phase * _WAVE_TABLE_N) & mask] * gain * env[i]
    return out


def _mix_seq(notes, wave=_square, gain=0.25):
    out = []
    for freq, dur in notes:
        out.extend(_tone(freq, dur, wave, gain))
    return out


def _music(patterns, bpm, steps=32):
    step = 60.0 / bpm / 2.0
    total = int(GEN * step * steps) + int(GEN * 0.2)
    out = [0.0] * total
    for entry in patterns:
        pattern, wave, gain = entry[:3]
        hold = entry[3] if len(entry) > 3 else 0.92
        for i, note in enumerate(pattern):
            if note is None:
                continue
            start = int(i * step * GEN)
            seg = _tone(midi(note), step * hold, wave, gain, attack=0.01, decay=1.1)
            for j, v in enumerate(seg):
                if start + j < total:
                    out[start + j] += v
    return out


def _sound(mono) -> pygame.mixer.Sound:
    buf = array.array("h")
    peak = max(1.0, max(abs(v) for v in mono) if mono else 1.0)
    scale = 29000.0 / peak
    for v in mono:
        s = int(max(-1.0, min(1.0, v)) * scale)
        buf.append(s)
        buf.append(s)
        buf.append(s)
        buf.append(s)
    return pygame.mixer.Sound(buffer=buf.tobytes())


def _build_sfx() -> dict:
    sfx = {}
    sfx["waka1"] = _sound(_mix_seq([(520, 0.045), (380, 0.045)], _square, 0.30))
    sfx["waka2"] = _sound(_mix_seq([(380, 0.045), (520, 0.045)], _square, 0.30))
    sfx["power"] = _sound(_tone(180, 0.35, _triangle, 0.35, freq_end=760))
    sfx["eat_ghost"] = _sound(_mix_seq(
        [(523, 0.06), (659, 0.06), (784, 0.06), (1047, 0.09)], _square, 0.30))
    sfx["fruit"] = _sound(_mix_seq([(880, 0.06), (1108, 0.09)], _triangle, 0.34))
    sfx["death"] = _sound(_tone(700, 1.05, _square, 0.32, freq_end=55, decay=1.0))
    sfx["menu_move"] = _sound(_tone(880, 0.035, _square, 0.20))
    sfx["menu_select"] = _sound(_mix_seq([(660, 0.05), (990, 0.07)], _square, 0.22))
    sfx["menu_back"] = _sound(_mix_seq([(440, 0.05), (330, 0.06)], _square, 0.20))
    sfx["buy"] = _sound(_mix_seq(
        [(523, 0.08), (659, 0.08), (784, 0.08), (1047, 0.14)], _triangle, 0.30))
    sfx["ready"] = _sound(_mix_seq([(392, 0.10), (523, 0.10), (659, 0.14)], _square, 0.24))
    sfx["level_clear"] = _sound(_mix_seq(
        [(523, 0.10), (659, 0.10), (784, 0.10), (1047, 0.16), (784, 0.08), (1047, 0.22)],
        _square, 0.28))
    sfx["game_over"] = _sound(_mix_seq(
        [(392, 0.14), (330, 0.14), (262, 0.16), (196, 0.30)], _triangle, 0.30))
    sfx["extra_life"] = _sound(_mix_seq([(784, 0.07), (988, 0.07), (1175, 0.12)], _square, 0.26))
    sfx["achievement"] = _sound(_mix_seq(
        [(659, 0.08), (784, 0.08), (988, 0.08), (1319, 0.22)], _square, 0.26))
    sfx["error"] = _sound(_mix_seq([(180, 0.08), (140, 0.12)], _square, 0.24))
    return sfx


def _menu_patterns():
    """Menu theme: 128 steps (8 chords x 16), ~42 s loop at 92 BPM.

    A dreamy A-minor progression with a flowing lead, a walking bass and a
    quiet arpeggio bed - long enough that the loop does not get annoying.
    """
    chords = (
        (45, (57, 60, 64)),  # Am
        (41, (53, 57, 60)),  # F
        (48, (60, 64, 67)),  # C
        (43, (59, 62, 67)),  # G
        (45, (57, 60, 64)),  # Am
        (41, (53, 57, 60)),  # F
        (38, (57, 62, 65)),  # Dm
        (40, (56, 59, 64)),  # E
    )
    lead = [
        # Am
        69, None, 72, None, 76, 79, 76, None, 74, None, 72, 74, 76, None, None, None,
        # F
        77, None, 76, 74, 72, None, 74, None, 76, None, 72, None, 69, None, None, None,
        # C
        72, None, 76, None, 79, 76, 72, None, 74, 76, 79, None, 84, None, 79, None,
        # G
        74, None, 71, None, 74, 79, 81, None, 79, None, 74, 71, 74, None, None, None,
        # Am
        81, None, 84, None, 81, 79, 76, None, 72, None, 76, 79, 81, None, 84, None,
        # F
        84, None, 81, None, 79, 77, 76, None, 74, None, 72, 74, 76, None, None, None,
        # Dm
        77, None, 74, None, 72, 74, 77, None, 81, None, 79, 77, 74, None, 72, None,
        # E
        71, None, 74, None, 76, 80, 83, None, 80, None, 76, 71, 68, None, 71, None,
    ]
    bass = []
    arp = []
    for root, tones in chords:
        bass += [root, None, None, None, root + 7, None, root + 12, None,
                 root, None, None, None, root + 7, None, root + 12, None]
        arp += [None, None, tones[0], None, None, None, tones[1], None,
                None, None, tones[2], None, None, None, tones[1], None]
    return [
        (lead, _triangle, 0.15, 1.25),
        (bass, _square, 0.085, 0.90),
        (arp, _triangle, 0.05, 0.55),
    ]


def _build_music() -> dict:
    game_lead = [
        69, 72, 76, 72, 69, 72, 76, 79,
        67, 71, 74, 71, 67, 71, 74, 77,
        65, 69, 72, 69, 65, 69, 72, 76,
        67, 71, 74, 79, 71, 74, 79, 83,
    ]
    game_bass = [
        33, None, 33, None, 33, None, 36, None,
        31, None, 31, None, 31, None, 34, None,
        29, None, 29, None, 29, None, 32, None,
        31, None, 31, None, 34, None, 36, None,
    ]
    return {
        "menu": _sound(_music(_menu_patterns(), bpm=92, steps=128)),
        "game": _sound(_music(
            [(game_lead, _square, 0.10), (game_bass, _triangle, 0.16)], bpm=138)),
    }


class Audio:
    """Music + SFX manager with independent volumes."""

    def __init__(self, sfx_volume=80, music_volume=60):
        init = pygame.mixer.get_init()
        if init and (init[0] != SR or init[2] != 2):
            pygame.mixer.quit()
            try:
                pygame.mixer.init(SR, -16, 2, 512)
            except pygame.error:
                pass
        self.ok = pygame.mixer.get_init() is not None
        self.sfx_volume = sfx_volume / 100.0
        self.music_volume = music_volume / 100.0
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.music: dict[str, pygame.mixer.Sound] = {}
        self.music_channel = None
        self.current_music = None
        self._waka_flip = False
        if not self.ok:
            return
        pygame.mixer.set_num_channels(16)
        pygame.mixer.set_reserved(1)
        self.music_channel = pygame.mixer.Channel(0)
        self.sounds = _build_sfx()
        self.music = _build_music()
        self.music_channel.set_volume(self.music_volume)

    # -- SFX ---------------------------------------------------------------
    def play(self, name: str) -> None:
        if not self.ok or self.sfx_volume <= 0:
            return
        snd = self.sounds.get(name)
        if snd:
            ch = snd.play()
            if ch:
                ch.set_volume(self.sfx_volume)

    def waka(self) -> None:
        self._waka_flip = not self._waka_flip
        self.play("waka1" if self._waka_flip else "waka2")

    # -- Music -------------------------------------------------------------
    def play_music(self, name: str) -> None:
        if not self.ok or self.music_channel is None:
            return
        if self.current_music == name and self.music_channel.get_busy():
            return
        self.current_music = name
        self.music_channel.stop()
        snd = self.music.get(name)
        if snd:
            self.music_channel.play(snd, loops=-1)
            self.music_channel.set_volume(self.music_volume)

    def stop_music(self) -> None:
        if self.ok and self.music_channel:
            self.music_channel.stop()
        self.current_music = None

    # -- Volumes -----------------------------------------------------------
    def set_sfx_volume(self, value: int) -> None:
        self.sfx_volume = max(0, min(100, value)) / 100.0

    def set_music_volume(self, value: int) -> None:
        self.music_volume = max(0, min(100, value)) / 100.0
        if self.ok and self.music_channel:
            self.music_channel.set_volume(self.music_volume)
