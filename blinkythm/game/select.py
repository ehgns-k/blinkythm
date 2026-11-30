"""Game select: three cards, one line of how-to, start."""
import math

import pygame

from .. import stages as S
from . import gfx as G
from . import theme as T
from .screen import Screen
from .widgets import Button

HERO = {"lighthouse": "lighthouse_on", "owls": "owl_me_open", "photo": "camera_open"}
GOAL = {"lighthouse": 1, "owls": 1, "photo": 0}        # the how-to line that says what to do
CARD_W, CARD_H, CARD_Y = 112, 118, 30


class SelectScreen(Screen):
    accepts_double_blink = True
    music = "select"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.stages = [S.make_stage(k) for k in S.ORDER]
        pick = ctx.recommended()
        self.sel = S.ORDER.index(pick) if pick in S.ORDER else 0
        self.cards = []
        self.buttons = [
            Button("Start", "Enter", self._start, "primary"),
            Button("Medley", "M", lambda: ctx.start(list(S.ORDER)), "secondary"),
            Button("Back", "Esc", ctx.go_home, "ghost"),
        ]

    def _start(self):
        self.ctx.start([S.ORDER[self.sel]])

    def key(self, k):
        if k in (pygame.K_LEFT, pygame.K_RIGHT):
            self.sel = (self.sel + (1 if k == pygame.K_RIGHT else -1)) % len(self.stages)
            self.ctx.sound("ui_move")
        elif k == pygame.K_m:
            self.press(1)
        elif k == pygame.K_ESCAPE:
            self.press(2)
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.press(self.focus)
        elif k in (pygame.K_TAB, pygame.K_UP, pygame.K_DOWN):
            self._move(1 if k != pygame.K_UP else -1)
        else:
            return False
        return True

    def hover(self, pos):
        for i, r in enumerate(self.cards):
            if r.collidepoint(pos):
                self.sel = i
        super().hover(pos)

    def click(self, pos, right=False):
        for i, r in enumerate(self.cards):
            if r.collidepoint(pos):
                self.sel = i
                self.focus = 0
                self.press(0)
                return True
        return super().click(pos, right)

    def draw(self, s, now):
        s.fill(T.BG)
        self.topbar(s, "Choose a game")
        rec = self.ctx.settings.records or {}
        gap = (G.BASE_W - 2 * T.MARGIN - 3 * CARD_W) // 2
        self.cards = []
        for i, st in enumerate(self.stages):
            focused = i == self.sel
            r = pygame.Rect(T.MARGIN + i * (CARD_W + gap), CARD_Y - (2 if focused else 0), CARD_W, CARD_H)
            self.cards.append(r)
            G.card(s, r, T.CARD, T.ACCENT if focused else T.LINE)
            if focused:
                pygame.draw.rect(s, T.ACCENT, r.inflate(-2, -2), 1)
            # picture on a soft round backdrop
            c = (r.centerx, r.top + 34)
            pygame.draw.circle(s, T.ACCENT_SOFT if focused else T.BG, c, 26)
            hop = round(abs(math.sin(now * 3)) * 2) if focused else 0
            self.g.blit_sprite(s, HERO[st.key], (c[0], c[1] + 22 - hop), 2)
            self.g.text(s, st.title, (r.centerx, r.top + 68), T.TEXT, "bold", "midtop")
            self.g.text(s, "%s · %ds" % (st.style, round(st.seconds)), (r.centerx, r.top + 86), T.MUTED, "small", "midtop")
            best = rec.get(st.key)
            self.g.text(s, "Best %d%%" % round(best) if best is not None else "New",
                        (r.centerx, r.top + 100), T.ACCENT_DARK if best is not None else T.FAINT, "small", "midtop")
        st = self.stages[self.sel]
        self.g.paragraph(s, st.howto[GOAL[st.key]], (T.MARGIN, CARD_Y + CARD_H + 8), G.BASE_W - 2 * T.MARGIN, T.MUTED)
        self.footer(s)
