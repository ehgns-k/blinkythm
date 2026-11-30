"""Reminder popup: a small borderless window in the corner of the screen.

It never takes keyboard focus and only reacts to the mouse, so typing elsewhere cannot press a button.
Buttons stay inactive for the first moment, and no answer counts as "Later".
"""
import time

import pygame

from .. import winenv
from . import gfx as G
from . import theme as T
from .widgets import Button

W, H = 280, 72
TIMEOUT = 90.0
ARM = 1.2


class PromptWindow:
    def __init__(self, app, minutes, rate, on_play, on_snooze, on_today, gfx):
        self.g = gfx
        self.minutes, self.rate = minutes, rate
        self.on_play, self.on_snooze, self.on_today = on_play, on_snooze, on_today
        desk = pygame.display.get_desktop_sizes()[0]
        main_scale = G.initial_window_size(*desk)[0] // G.BASE_W
        self.scale = max(1, main_scale // 2)
        size = (W * self.scale, H * self.scale)
        left, top, right, bottom = winenv.work_area(desk)
        pos = (right - size[0] - 16, bottom - size[1] - 16)
        self.win = pygame.Window("Blinkythm", size, pos, borderless=True, always_on_top=True, utility=True)
        self.base = pygame.Surface((W, H))
        self.t_open = time.perf_counter()
        self.done = False
        self.hover = None
        snooze = app.settings.snooze_minutes
        self.threshold = app.settings.blink_threshold
        self.buttons = [Button("Take a break", "", self._play, "primary"),
                        Button("In %d min" % snooze, "", self._snooze, "secondary"),
                        Button("Not today", "", self._today, "ghost")]

    @property
    def armed(self):
        return time.perf_counter() - self.t_open >= ARM

    def _finish(self, cb):
        if self.done:
            return
        self.done = True
        self.win.destroy()
        cb()

    def _play(self):
        self._finish(self.on_play)

    def _snooze(self):
        self._finish(self.on_snooze)

    def _today(self):
        self._finish(self.on_today)

    def owns(self, ev):
        return getattr(ev, "window", None) is self.win

    def handle_event(self, ev):
        if ev.type == pygame.WINDOWCLOSE:
            self._snooze()
        elif ev.type == pygame.MOUSEMOTION:
            p = (ev.pos[0] // self.scale, ev.pos[1] // self.scale)
            self.hover = next((i for i, b in enumerate(self.buttons) if b.rect.collidepoint(p)), None)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1 and self.armed:
            p = (ev.pos[0] // self.scale, ev.pos[1] // self.scale)
            for b in self.buttons:
                if b.rect.collidepoint(p):
                    b.press()
                    return

    def frame(self, now=None):
        if self.done:
            return
        now = time.perf_counter() if now is None else now
        if now - self.t_open >= TIMEOUT:
            self._snooze()
            return
        s = self.base
        s.fill(T.BG)
        G.card(s, (0, 0, W, H), T.CARD, T.LINE, shadow=False)
        pygame.draw.rect(s, T.ACCENT, (1, 1, 3, H - 2))
        G.ring(s, (24, 22), 12, min(1.0, self.rate / max(1.0, self.threshold)), T.WARN, T.LINE, width=2)
        G.eye_icon(s, (24, 22), (now - self.t_open) % 3.2 < 0.15, T.WARN, T.CARD)
        self.g.text(s, "Time to rest your eyes", (44, 6), T.TEXT, "bold")
        self.g.text(s, "%d min on screen, %d blinks/min" % (round(self.minutes), round(self.rate)),
                    (44, 23), T.MUTED, "small")
        armed = self.armed
        x = 8
        for i, b in enumerate(self.buttons):
            b.enabled = armed
            w = self.g.width(b.label, "bold") + 16
            b.draw(self.g, s, (x, 46, w, 18), i == self.hover and armed)
            x += w + 4
        left = max(0, TIMEOUT - (now - self.t_open))
        pygame.draw.line(s, T.LINE, (5, H - 3), (W - 3, H - 3))
        pygame.draw.line(s, T.FAINT, (5, H - 3), (5 + round((W - 8) * left / TIMEOUT), H - 3))
        self.win.get_surface().blit(pygame.transform.scale_by(s, self.scale), (0, 0))
        self.win.flip()
