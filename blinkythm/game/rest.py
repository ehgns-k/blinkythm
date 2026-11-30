"""The 20-second eye break after a game: look at something far away while a ring counts down."""
import math
import time

import pygame

from . import gfx as G
from . import theme as T
from .screen import Screen
from .widgets import Button

REST_SECONDS = 20
RING = (192, 98, 50)


class RestScreen(Screen):
    music = "rest"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.finished = False
        self.t_done = None
        self.buttons = [Button("Skip", "Esc", self._skip, "ghost")]

    def _skip(self):
        if self.finished:
            self.ctx.after_rest()
        else:
            self._finish(counted=False)

    def _finish(self, counted):
        self.finished = True
        self.t_done = time.perf_counter()
        if counted:
            self.ctx.record_rest()
            self.ctx.audio.play_jingle("jingle_good")
        label = "Close" if self.ctx.from_prompt else "Home"
        self.buttons = [Button(label, "Enter", self.ctx.after_rest, "primary")]
        self.focus = 0

    def key(self, k):
        if k == pygame.K_ESCAPE:
            self._skip()
            return True
        return super().key(k)

    def update(self, now):
        if not self.finished and now - self.t_enter >= REST_SECONDS:
            self._finish(counted=True)
        if self.finished and self.ctx.from_prompt and now - self.t_done > 4.0:
            self.ctx.after_rest()

    def draw(self, s, now):
        s.fill(T.BG)
        self.topbar(s, "Eye break")
        t = now - self.t_enter
        cx, cy, r = RING
        if self.finished:
            G.ring(s, (cx, cy), r, 1.0, T.ACCENT, T.LINE, width=5)
            G.eye_icon(s, (cx, cy - 12), False, T.ACCENT, T.CARD)
            self.g.text(s, "Well rested", (cx, cy + 2), T.TEXT, "bold", "midtop")
            if self.ctx.from_prompt:
                self.g.text(s, "This window will close shortly", (cx, cy + r + 12), T.MUTED, "small", "midtop")
            else:
                self.g.text(s, "Nice work. Come back when your eyes feel dry.", (cx, cy + r + 12), T.MUTED, "small", "midtop")
        else:
            left = max(0.0, REST_SECONDS - t)
            G.ring(s, (cx, cy), r, 1 - left / REST_SECONDS, T.ACCENT, T.LINE, width=5)
            self.g.text(s, "%d" % math.ceil(left), (cx, cy - 6), T.TEXT, "bold", "center", scale=3)
            self.g.text(s, "seconds", (cx, cy + 16), T.MUTED, "small", "midtop")
            self.g.text(s, "Look at something far away", (cx, cy + r + 10), T.TEXT, "bold", "midtop")
            self.g.text(s, "Blink slowly and let your eyes relax.", (cx, cy + r + 27), T.MUTED, "small", "midtop")
        self.g.blit_sprite(s, "owl_me_closed", (T.MARGIN + 10, G.BASE_H - T.MARGIN), 1)
        self.footer(s)
