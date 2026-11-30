"""Base class for all screens in the main window: top bar, footer buttons, input routing."""
import time

import pygame

from . import gfx as G
from . import theme as T
from .widgets import layout_row, BUTTON_H

DOUBLE_BLINK_GUARD = 0.8      # ignore double blinks right after a screen opens (they belong to the last one)
FOOTER_Y = G.BASE_H - T.MARGIN - BUTTON_H


def fmt_minutes(sec):
    m = int(sec // 60)
    return "%dh %02dm" % (m // 60, m % 60) if m >= 60 else "%d min" % m


class Screen:
    accepts_double_blink = False
    music = None            # background music role while this screen is shown (None = silence)

    def __init__(self, ctx):
        self.ctx = ctx
        self.g = ctx.gfx
        self.buttons = []
        self.focus = 0
        self.t_enter = time.perf_counter()

    # lifecycle
    def enter(self):
        self.t_enter = time.perf_counter()

    def leave(self):
        pass

    def update(self, now):
        pass

    # input
    def key(self, k):
        if not self.buttons:
            return False
        if k in (pygame.K_LEFT, pygame.K_UP):
            self._move(-1)
        elif k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_TAB):
            self._move(1)
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.press(self.focus)
        else:
            return False
        return True

    def press(self, i):
        if 0 <= i < len(self.buttons) and self.buttons[i].press():
            self.ctx.sound("ui_ok")
            return True
        return False

    def _move(self, d):
        n = len(self.buttons)
        for _ in range(n):
            self.focus = (self.focus + d) % n
            if self.buttons[self.focus].enabled:
                break
        self.ctx.sound("ui_move")

    def hover(self, pos):
        for i, b in enumerate(self.buttons):
            if b.rect.collidepoint(pos) and b.enabled:
                self.focus = i

    def click(self, pos, right=False):
        for i, b in enumerate(self.buttons):
            if b.rect.collidepoint(pos):
                self.focus = i
                self.press(i)
                return True
        return False

    def wheel(self, dy):
        pass

    def blink(self, onset):
        pass

    def double_blink(self):
        if (self.accepts_double_blink and self.buttons
                and time.perf_counter() - self.t_enter > DOUBLE_BLINK_GUARD):
            self.press(0)

    # drawing
    def draw(self, s, now):
        raise NotImplementedError

    def topbar(self, s, title, sub=None, right=None, solid=False):
        """Title on the left, the live eye indicator on the right. solid draws a white bar (over game scenes)."""
        if solid:
            pygame.draw.rect(s, T.CARD, (0, 0, G.BASE_W, T.TOPBAR_H))
            pygame.draw.line(s, T.LINE, (0, T.TOPBAR_H), (G.BASE_W, T.TOPBAR_H))
        x = T.MARGIN
        r = self.g.text(s, title, (x, 3), T.TEXT, "bold")
        if sub:
            self.g.text(s, sub, (r.right + 8, 5), T.MUTED, "small")
        rx = self.eye_status(s, (G.BASE_W - T.MARGIN, 10))
        if right:
            self.g.text(s, right, (rx - 10, 5), T.MUTED, "small", "topright")

    def eye_status(self, s, pos):
        """Eye icon that closes with your eyes and flashes green on every detected blink.
        Returns the x where the indicator starts."""
        tr = self.ctx.tracker
        x, y = pos
        if tr.error:
            return self.g.text(s, "Camera error", (x, y - 5), T.WARN, "small", "topright").left
        if not tr.face_visible:
            return self.g.text(s, "Face not visible", (x, y - 5), T.WARN, "small", "topright").left
        age = time.perf_counter() - self.ctx.last_blink_shown
        col = T.ACCENT if age < 0.3 else T.MUTED
        G.eye_icon(s, (x - 6, y), tr.eye_closed, col, T.CARD)
        return x - 12

    def footer(self, s, y=FOOTER_Y, right=G.BASE_W - T.MARGIN):
        for i, (b, r) in enumerate(zip(self.buttons, layout_row(self.g, self.buttons, y, right))):
            b.draw(self.g, s, r, i == self.focus)
