"""Home: an eye-health dashboard. One ring for how often you blink, today's numbers, one main action."""
import time

import pygame

from .. import stages as S
from . import gfx as G
from . import theme as T
from .screen import Screen, fmt_minutes, FOOTER_Y
from .widgets import Button, layout_row

RING = (102, 92, 44)             # centre x, centre y, radius
QUIT_TOAST = "Press Esc again to quit Blinkythm"


def eye_state(rate, threshold):
    """(ring fill 0..1, colour, headline, detail) for a blink rate (None while measuring)."""
    if rate is None:
        return 0.0, T.FAINT, "Measuring your blinks", "Keep your face in view for a minute."
    frac = min(1.0, rate / (threshold * 1.5))
    if rate >= threshold:
        return frac, T.ACCENT, "Your eyes look fine", "You blink often enough."
    return frac, T.WARN, "Time for an eye break", "You blink less than usual."


class HomeScreen(Screen):
    music = "home"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.pick = ctx.recommended()
        self.pick_stage = S.make_stage(self.pick)
        self.buttons = [
            Button("Take an eye break", "Enter", lambda: ctx.start([self.pick]), "primary"),
            Button("Games", "G", ctx.go_select, "ghost"),
            Button("Calibrate", "C", ctx.open_calibration, "ghost"),
            Button("Settings", "S", ctx.open_settings, "ghost"),
        ]

    def key(self, k):
        if k == pygame.K_g:
            self.press(1)
        elif k == pygame.K_c:
            self.press(2)
        elif k == pygame.K_s:
            self.press(3)
        elif k == pygame.K_ESCAPE:
            if self.ctx.confirm_twice(QUIT_TOAST):
                self.ctx.quit_app()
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
        missing = self.ctx.missing_calibration()

        # ring: blinks per minute
        cx, cy, r = RING
        G.ring(s, (cx, cy), r, frac, col, T.LINE, width=5)
        if rate is None:
            dots = "." * (1 + int(now * 2) % 3)
            self.g.text(s, dots, (cx, cy - 4), T.FAINT, "bold", "center", scale=2)
        else:
            self.g.text(s, "%d" % round(rate), (cx, cy - 10), T.TEXT, "bold", "center", scale=3)
        self.g.text(s, "blinks / min", (cx, cy + 13), T.MUTED, "small", "midtop")
        self.g.text(s, head, (cx, cy + r + 10), col if rate is not None else T.TEXT, "bold", "midtop")
        self.g.text(s, detail, (cx, cy + r + 26), T.MUTED, "small", "midtop")

        x0, x1 = 204, G.BASE_W - T.MARGIN
        if missing:
            # setup is not finished: say what is missing, where everything else would be
            box = G.card(s, (x0, 30, x1 - x0, 76), T.CARD, T.WARN)
            self.g.text(s, "Calibration needed", (box.left + 8, box.top + 6), T.WARN, "bold")
            what = {"eyes": "Your eyes", "timing": "Rhythm timing"}
            y = box.top + 26
            for m in ("eyes", "timing"):
                done = m not in missing
                pygame.draw.circle(s, T.ACCENT if done else T.WARN, (box.left + 11, y + 5), 2)
                self.g.text(s, what[m], (box.left + 18, y), T.MUTED if done else T.TEXT, "small")
                self.g.text(s, "done" if done else "to do", (box.right - 8, y), T.FAINT if done else T.WARN,
                            "small", "topright")
                y += 14
            self.g.text(s, "Press C to calibrate", (box.left + 8, box.bottom - 17), T.ACCENT_DARK, "small")
        else:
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
        self.g.text(s, "%s  ·  %s  ·  %d s" % (self.pick_stage.title, self.pick_stage.style, round(self.pick_stage.seconds)),
                    (x0 + (x1 - x0) // 2, 146), T.FAINT, "small", "midtop")

        # small actions; Calibrate gets a dot while something is missing
        rects = layout_row(self.g, self.buttons[1:], FOOTER_Y)
        for i, (b, rr) in enumerate(zip(self.buttons[1:], rects), start=1):
            b.draw(self.g, s, rr, i == self.focus)
        if missing:
            rr = rects[1]
            pygame.draw.circle(s, T.WARN, (rr.left + 3, rr.centery - 1), 2)
        # mascot, small and quiet
        closed = self.ctx.tracker.eye_closed or (now - self.t_enter) % 4.0 < 0.14
        self.g.blit_sprite(s, "owl_me_closed" if closed else "owl_me_open", (T.MARGIN + 10, G.BASE_H - T.MARGIN), 1)
