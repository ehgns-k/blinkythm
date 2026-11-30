"""Buttons and the list view shared by the screens."""
from dataclasses import dataclass
from typing import Callable, List, Optional

import pygame

from . import gfx as G
from . import theme as T

BUTTON_H = 18


class Button:
    """style: "primary" (green), "secondary" (outlined) or "ghost" (text only)."""

    def __init__(self, label, key_label, action, style="secondary", enabled=True):
        self.label = label
        self.key_label = key_label
        self.action = action
        self.style = style
        self.enabled = enabled
        self.rect = pygame.Rect(0, 0, 0, 0)

    def press(self):
        if self.enabled:
            self.action()
            return True
        return False

    def measure(self, gfx):
        w = gfx.width(self.label, "bold") + 16
        if self.key_label:
            w += gfx.width(self.key_label, "small") + 6
        return w

    def draw(self, gfx, surf, rect, focused):
        self.rect = r = pygame.Rect(rect)
        hint = None
        if not self.enabled:
            G.card(surf, r, T.BG, T.LINE, shadow=False)
            fg, hint = T.FAINT, T.LINE
        elif self.style == "primary":
            G.pill(surf, r, T.ACCENT_DARK if focused else T.ACCENT)
            fg, hint = T.WHITE, (178, 226, 205)
        elif self.style == "secondary":
            G.card(surf, r, T.CARD, T.ACCENT if focused else T.LINE, shadow=False)
            fg, hint = (T.ACCENT_DARK if focused else T.TEXT), T.FAINT
        else:
            fg, hint = (T.TEXT if focused else T.MUTED), T.FAINT
            if focused:
                pygame.draw.line(surf, T.ACCENT, (r.left + 8, r.bottom - 2), (r.left + 7 + gfx.width(self.label, "bold"), r.bottom - 2))
        gfx.text(surf, self.label, (r.left + 8, r.centery - 1), fg, "bold", "midleft")
        if self.key_label:
            gfx.text(surf, self.key_label, (r.right - 7, r.centery), hint, "small", "midright")


def layout_row(gfx, buttons, y, right=G.BASE_W - T.MARGIN, gap=6, h=BUTTON_H):
    """Rectangles for buttons in a row, aligned to the right edge."""
    rects, x = [], right
    for b in reversed(buttons):
        w = b.measure(gfx)
        rects.append(pygame.Rect(x - w, y, w, h))
        x -= w + gap
    return list(reversed(rects))


# ---------------------------------------------------------------------- list view
@dataclass
class Row:
    label: str
    kind: str                                  # "head", "num", "bool", "action", "info"
    get: Optional[Callable] = None             # bool: current state
    change: Optional[Callable] = None          # num: change(+1/-1); bool and action: change()
    show: Optional[Callable] = None            # text for the value
    enabled: bool = True
    note: str = ""                             # shown when focused (or always when disabled)


class ListView:
    ROW_H = 16

    def __init__(self, ctx, rows: List[Row], rect):
        self.ctx = ctx
        self.rows = rows
        self.rect = pygame.Rect(rect)
        self.sel = next((i for i, r in enumerate(rows) if self._focusable(i)), 0)
        self.scroll = 0
        self._follow = True                    # keep the selection in view (off after the mouse wheel)
        self._hits = []

    def _focusable(self, i):
        return self.rows[i].kind not in ("head", "info")

    @property
    def current(self):
        return self.rows[self.sel]

    def step(self, d):
        i = self.sel
        while 0 <= i + d < len(self.rows):
            i += d
            if self._focusable(i):
                self.sel = i
                self._follow = True
                self.ctx.sound("ui_move")
                return True
        return False

    def activate(self, d=0):
        """d = -1/+1 for left/right, 0 for Enter. Returns True when something changed."""
        row = self.current
        if not row.enabled:
            return False
        if row.kind == "num" and d:
            row.change(d)
        elif row.kind == "bool" and not d:
            row.change()
        elif row.kind == "bool" and d:
            if bool(row.get()) != (d > 0):
                row.change()
            else:
                return False
        elif row.kind == "action" and not d:
            row.change()
        else:
            return False
        self.ctx.sound("ui_move" if d else "ui_ok")
        self.ctx.settings.save()
        return True

    def key(self, k):
        if k == pygame.K_UP:
            return self.step(-1) or True
        if k in (pygame.K_DOWN, pygame.K_TAB):
            return self.step(1) or True
        if k == pygame.K_LEFT:
            return self.activate(-1) or True
        if k == pygame.K_RIGHT:
            return self.activate(1) or True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            return self.activate(0) or True
        return False

    def hover(self, pos):
        for i, r in self._hits:
            if r.collidepoint(pos):
                self.sel = i

    def click(self, pos, right=False):
        for i, r in self._hits:
            if r.collidepoint(pos):
                self.sel = i
                row = self.rows[i]
                if row.kind == "num":
                    self.activate(-1 if (right or pos[0] < r.right - 48) else 1)
                else:
                    self.activate(0)
                return True
        return False

    def wheel(self, dy):
        """The wheel only scrolls; it never moves the selection."""
        self.scroll -= dy
        self._follow = False

    def draw(self, gfx, s):
        visible = self.rect.height // self.ROW_H
        if self._follow:
            if self.sel < self.scroll + 1:
                self.scroll = max(0, self.sel - 1)
            elif self.sel >= self.scroll + visible:
                self.scroll = self.sel - visible + 1
        self.scroll = max(0, min(self.scroll, max(0, len(self.rows) - visible)))
        self._hits = []
        y = self.rect.top
        for i in range(self.scroll, min(len(self.rows), self.scroll + visible)):
            row = self.rows[i]
            r = pygame.Rect(self.rect.left, y, self.rect.width, self.ROW_H - 1)
            if row.kind == "head":
                gfx.text(s, row.label.upper(), (r.left + 4, y + 4), T.MUTED, "small")
            elif row.kind == "info":
                gfx.text(s, row.label, (r.left + 4, y + 2), T.MUTED, "small")
                if row.show:
                    gfx.text(s, row.show(), (r.right - 6, y + 2), T.TEXT, "small", "topright")
            else:
                self._hits.append((i, r))
                focused = i == self.sel
                if focused:
                    G.pill(s, r, T.ACCENT_SOFT)
                col = T.TEXT if row.enabled else T.FAINT
                gfx.text(s, row.label, (r.left + 8, y + 2), col, "small")
                right = r.right - 6
                if row.kind == "num":
                    vr = gfx.text(s, row.show(), (right - 7, y + 2), T.ACCENT_DARK if focused else T.TEXT, "small", "topright")
                    ac = T.ACCENT if focused else T.FAINT
                    G.arrow(s, (right - 1, y + 7), 1, ac)
                    G.arrow(s, (vr.left - 6, y + 7), -1, ac)
                elif row.kind == "bool":
                    G.toggle(s, (right, y + 3), bool(row.get()) and row.enabled, focused)
                elif row.kind == "action":
                    if row.show:
                        gfx.text(s, row.show(), (right - 8, y + 2), T.MUTED, "small", "topright")
                    G.arrow(s, (right - 1, y + 7), 1, T.ACCENT if focused else T.FAINT)
                if row.note and (focused or not row.enabled):
                    nx = r.left + 10 + gfx.width(row.label, "small") + 8
                    gfx.text(s, row.note, (nx, y + 2), T.FAINT, "small")
            y += self.ROW_H
        if len(self.rows) > visible:          # scroll position
            h = self.rect.height
            bh = max(10, h * visible // len(self.rows))
            by = self.rect.top + (h - bh) * self.scroll // max(1, len(self.rows) - visible)
            pygame.draw.rect(s, T.LINE, (self.rect.right + 3, self.rect.top, 2, h))
            pygame.draw.rect(s, T.MUTED, (self.rect.right + 3, by, 2, bh))
