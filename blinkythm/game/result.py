"""Result of a game or medley: accuracy ring, stamp, sections, one line of advice."""
import pygame

from .. import rhythm as R
from .. import stages as S
from . import gfx as G
from . import theme as T
from .screen import Screen
from .widgets import Button

JINGLES = ["jingle_great", "jingle_good", "jingle_try", "jingle_try"]          # music roles, by rank level
RESULT_MUSIC = ["result_great", "result_good", "result_try", "result_try"]
RING = (96, 88, 44)
STAMP_AT = 0.45


class ResultScreen(Screen):
    accepts_double_blink = True

    def __init__(self, ctx, played):
        super().__init__(ctx)
        self.played = played
        self.medley = len(played) > 1
        if self.medley:
            self.sm = R.combine([x[1] for x in played])
            key, self.names, self.name = S.MEDLEY, [x[0].title for x in played], "Medley"
        else:
            st, self.sm = played[0]
            key, self.names, self.name = st.key, st.sections, st.title
        self.new_best = ctx.save_record(key, self.sm["accuracy"], None if self.medley else played[0][0].key)
        self.feedback = R.feedback(self.sm, self.names)
        self.shift = R.suggest_offset_shift(self.sm)
        self.shift_msg = None
        self.stamped = False
        self.music_at = None
        replay = [x[0].key for x in played]
        self.buttons = [
            Button("Rest your eyes", "Enter", ctx.go_rest, "primary"),
            Button("Again", "R", lambda: ctx.start(list(replay)), "secondary"),
            Button("Games", "G", ctx.go_select, "ghost"),
        ]

    def key(self, k):
        if k == pygame.K_r:
            self.press(1)
        elif k == pygame.K_g:
            self.press(2)
        elif k == pygame.K_a and self.shift is not None:
            self.shift_msg = self.ctx.apply_offset(self.shift)
            self.shift = None
        elif k == pygame.K_ESCAPE:
            self.ctx.go_home()
        else:
            return super().key(k)
        return True

    def update(self, now):
        level = R.rank_level(self.sm["accuracy"])
        if not self.stamped and now - self.t_enter > STAMP_AT:
            self.stamped = True
            self.ctx.sound("stamp")
            # the rank jingle first, then that rank's music in the background
            self.music_at = now + self.ctx.audio.play_jingle(JINGLES[level]) - 0.3
        if self.music_at is not None and now >= self.music_at:
            self.music_at = None
            self.ctx.audio.music(RESULT_MUSIC[level], fade_ms=1200)

    def draw(self, s, now):
        sm = self.sm
        s.fill(T.BG)
        self.topbar(s, self.name, "results")
        t = now - self.t_enter
        cx, cy, r = RING
        G.ring(s, (cx, cy), r, sm["accuracy"] / 100 * G.ease_out(t / 0.8), T.ACCENT, T.LINE, width=5)
        self.g.text(s, "%d%%" % round(sm["accuracy"] * G.ease_out(t / 0.8)), (cx, cy - 2), T.TEXT, "bold", "center", scale=2)
        if t > STAMP_AT:
            k = G.ease_out_back((t - STAMP_AT) / 0.25)
            img = self.g.render(sm["rank"], T.ACCENT_DARK, "bold", 1)
            if k < 1:
                img = pygame.transform.scale_by(img, 1 + (1 - k))
            s.blit(img, img.get_rect(midtop=(cx, cy + r + 8)))
        if self.new_best and t > 0.9:
            self.g.text(s, "New best", (cx, cy + r + 24), T.ACCENT, "small", "midtop")
        counts = "  ".join("%s %d" % (R.LABEL[g], sm["counts"][g]) for g in R.GRADES)
        self.g.text(s, counts, (cx, 172), T.MUTED, "small", "midtop")

        # sections and advice
        x0, x1 = 196, G.BASE_W - T.MARGIN
        self.g.text(s, "BY GAME" if self.medley else "BY SECTION", (x0, 30), T.MUTED, "small")
        y = 44
        for name, acc in zip(self.names, sm["sections"]):
            self.g.text(s, name, (x0, y), T.TEXT, "small")
            frac = 0 if acc is None else acc / 100
            G.bar(s, (x0 + 86, y + 4, 56, 4), frac * G.ease_out((t - 0.2) / 0.6))
            self.g.text(s, "-" if acc is None else "%d%%" % round(acc), (x1, y), T.MUTED, "small", "topright")
            y += 15
        y += 6
        for line in self.feedback[:2]:
            y = self.g.paragraph(s, line, (x0, y), x1 - x0, T.TEXT)
        y += 4
        if self.shift is not None:
            ms = round(self.shift * 1000)
            self.g.paragraph(s, "Your blinks lean %d ms %s. Press A to adjust the offset." % (abs(ms), "late" if ms > 0 else "early"),
                             (x0, y), x1 - x0, T.ACCENT_DARK)
        elif self.shift_msg:
            self.g.text(s, self.shift_msg, (x0, y), T.ACCENT_DARK, "small")
        self.footer(s)
