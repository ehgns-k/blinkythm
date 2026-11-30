"""Home: an eye-health dashboard. One ring for how often you blink, two numbers, one main action."""
import time

import pygame

from .. import stages as S
from . import gfx as G
from . import theme as T
from .screen import Screen, fmt_minutes, FOOTER_Y
from .widgets import Button, layout_row

RING = (102, 92, 44)             # centre x, centre y, radius


def eye_state(rate, threshold):
    """(ring fill 0..1, colour, headline, detail) for a blink rate (None while measuring)."""
    if rate is None:
        return 0.0, T.FAINT, "Measuring your blinks", "Keep your face in view for a minute."
    frac = min(1.0, rate / (threshold * 1.5))
    if rate >= threshold:
        return frac, T.ACCENT, "Your eyes look fine", "You blink often enough."
    return frac, T.WARN, "Time for an eye break", "You blink less than usual."


class HomeScreen(Screen):
    accepts_double_blink = True
    music = "home"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.pick = ctx.recommended()
        self.pick_title = S.make_stage(self.pick).title
        self.buttons = [
            Button("Take an eye break", "Enter", lambda: ctx.start([self.pick]), "primary"),
            Button("Games", "G", ctx.go_select, "ghost"),
            Button("Settings", "S", ctx.open_settings, "ghost"),
            Button("Hide", "Esc", ctx.close, "ghost"),
        ]

    def key(self, k):
        if k == pygame.K_g:
            self.press(1)
        elif k == pygame.K_s:
            self.press(2)
        elif k == pygame.K_ESCAPE:
            self.press(3)
        elif k == pygame.K_c and self.ctx.tracker.needs_calibration:
            self.ctx.calibrate_eyes()
        else:
            return super().key(k)
        return True

    def draw(self, s, now):
        s.fill(T.BG)
        self.topbar(s, "Blinkythm")
        mon, st = self.ctx.monitor, self.ctx.settings
        t = time.perf_counter()
        rate = mon.blink_rate(t)
        frac, col, head, detail = eye_state(rate, st.blink_threshold)

        # ring: blinks per minute
        cx, cy, r = RING
        G.ring(s, (cx, cy), r, frac, col, T.LINE, width=5)
        if rate is None:
            dots = "." * (1 + int(now * 2) % 3)
            self.g.text(s, dots, (cx, cy - 4), T.FAINT, "bold", "center", scale=2)
        else:
            self.g.text(s, "%d" % round(rate), (cx, cy - 10), T.TEXT, "bold", "center", scale=3)
        self.g.text(s, "blinks / min", (cx, cy + 13), T.MUTED, "small", "midtop")
        if self.ctx.tracker.needs_calibration:
            head, detail, col = "Eyes not calibrated", "Press C to calibrate (10 seconds).", T.WARN
        self.g.text(s, head, (cx, cy + r + 10), col if rate is not None else T.TEXT, "bold", "midtop")
        self.g.text(s, detail, (cx, cy + r + 26), T.MUTED, "small", "midtop")

        # today
        x0, x1 = 204, G.BASE_W - T.MARGIN
        self.g.text(s, "TODAY", (x0, 32), T.MUTED, "small")
        rows = [("Screen time", fmt_minutes(mon.screen_seconds(t))),
                ("Eye breaks", "%d" % self.ctx.daily()["rests"]),
                ("Blink goal", "%d+ / min" % round(st.blink_threshold))]
        y = 48
        for label, value in rows:
            self.g.text(s, label, (x0, y), T.MUTED, "small")
            self.g.text(s, value, (x1, y - 2), T.TEXT, "bold", "topright")
            y += 20
            pygame.draw.line(s, T.LINE, (x0, y - 5), (x1, y - 5))

        # main action
        self.buttons[0].draw(self.g, s, pygame.Rect(x0, 118, x1 - x0, 22), self.focus == 0)
        self.g.text(s, "%s  ·  or blink twice" % self.pick_title, (x0 + (x1 - x0) // 2, 146),
                    T.FAINT, "small", "midtop")

        # small actions
        for i, (b, rr) in enumerate(zip(self.buttons[1:], layout_row(self.g, self.buttons[1:], FOOTER_Y)), start=1):
            b.draw(self.g, s, rr, i == self.focus)
        # mascot, small and quiet
        closed = self.ctx.tracker.eye_closed or (now - self.t_enter) % 4.0 < 0.14
        self.g.blit_sprite(s, "owl_me_closed" if closed else "owl_me_open", (T.MARGIN + 10, G.BASE_H - T.MARGIN), 1)
