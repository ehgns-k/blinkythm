"""Playing a game, and the short break between medley games."""
import time

import pygame

from .. import rhythm as R
from .. import stages as S
from . import gfx as G
from . import theme as T
from .scenes import SCENE_BOT, View, make_scene
from .screen import Screen

LANE = pygame.Rect(T.MARGIN + 30, SCENE_BOT + 10, G.BASE_W - 2 * T.MARGIN - 30, 30)
INTERLUDE = 5.0
INTRO = 5.0                 # seconds the rule card shows before a game starts (Enter starts at once)
LEAVE_TOAST = "Press Esc again to leave the game"


class PlayScreen(Screen):
    def __init__(self, ctx, key, queue, played, intro=True):
        super().__init__(ctx)
        self.intro = intro          # show the rule card first (the medley interlude already showed it)
        self.started = False
        self.judge = None
        self.t0 = None
        self.queue = queue
        self.played = played
        self.stage = S.make_stage(key)
        self.scene = make_scene(self.g, self.stage)
        self.hits = []
        self.popup = None
        self.last_blink = -10.0
        self.done = False

    def enter(self):
        super().enter()
        self.ctx.audio.prepare(sorted({n.sound or self.stage.hit_sound for n in self.stage.notes} | {"dull"}))
        if not self.intro:
            self._begin()

    def _begin(self):
        """Start the track: judging, cue times and audio all count from the same t0."""
        self.started = True
        st, c = self.stage, self.ctx
        self.judge = R.Judge(st.notes, 0.0, st.beat_sec, offset=c.settings.latency_offset,
                             slack=R.frame_slack(c.tracker.frame_dt))
        t0 = c.audio.play_stage(st)
        self.t0 = t0 if t0 is not None else time.perf_counter() + 0.3
        for q in st.cues:
            q.time = self.t0 + q.beat * st.beat_sec
        for n in st.notes:
            n.time = self.t0 + n.beat * st.beat_sec

    def leave(self):
        if not self.done:
            self.ctx.audio.stop()

    def key(self, k):
        if k == pygame.K_ESCAPE:
            if not self.started or self.ctx.confirm_twice(LEAVE_TOAST):
                self.ctx.audio.stop()
                self.ctx.go_select()
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE) and not self.started:
            self._begin()
            return True
        return False

    def blink(self, onset):
        if not self.started:
            return
        now = time.perf_counter()
        self.last_blink = now                  # every blink gets a ripple, on the beat or not
        res = self.judge.on_blink(onset)
        if res is not None:
            self._result(res, now, quiet=False)

    def _result(self, res, now, quiet):
        self.hits.append((now, res))
        a = self.ctx.audio
        if not quiet:
            snd = res.note.sound or self.stage.hit_sound
            if res.grade == R.OK:
                a.play_sfx(snd, soft=True)
                a.play_sfx("dull")
            else:
                a.play_sfx(snd)
        sub = ""
        if res.grade != R.MISS:
            ms = int(round(res.dt * 1000))
            sub = "" if abs(ms) <= 25 else ("%d ms late" % ms if ms > 0 else "%d ms early" % -ms)
        self.popup = (res.grade, sub, now)

    def update(self, now):
        if not self.started:
            if now - self.t_enter >= INTRO:
                self._begin()
            return
        if self.done:
            return
        for res in self.judge.poll(now):
            self._result(res, now, quiet=True)
        if now - self.t0 >= self.stage.seconds:
            self.done = True
            self.judge.poll(float("inf"))
            self.played.append((self.stage, self.judge.summary(len(self.stage.sections))))
            self.ctx.record_play()
            if self.queue:
                self.ctx.go(InterludeScreen(self.ctx, self.queue, self.played), fade=False)
            else:
                self.ctx.go_result(self.played)

    # drawing -----------------------------------------------------------------
    def draw(self, s, now):
        st = self.stage
        if not self.started:
            self._intro(s, now)
            return
        beat = (now - self.t0) / st.beat_sec
        self.scene.draw(s, View(now, beat, self.ctx.tracker.eye_closed, self.hits))
        G.ripple(s, self.scene.player_pos, now - self.last_blink)
        if beat < S.COUNT_IN:
            sub = "Get ready"
        elif beat >= st.length:
            sub = "Done"
        else:
            sub = ("Your turn" if st.your_turn(beat) else "Listen") + "  ·  " + st.section_at(beat)
        done = sum(1 for m in self.judge.matched if m is not None)
        self.topbar(s, st.title, sub, "%d / %d" % (done, len(st.notes)), solid=True)
        if 0 <= beat < S.COUNT_IN:
            self._count(s, beat)
        self._popup(s, now)
        self._lane(s, now, beat)

    def _intro(self, s, now):
        """The rule card shown before the track starts."""
        st = self.stage
        self.scene.draw(s, View(now, -8.0, self.ctx.tracker.eye_closed, []))
        G.alpha_fill(s, (0, 0, G.BASE_W, G.BASE_H), G.INK, 150)
        r = pygame.Rect(0, 0, 260, 118)
        r.center = (G.BASE_W // 2, G.BASE_H // 2 - 4)
        G.card(s, r)
        self.g.text(s, st.title, (r.centerx, r.top + 10), T.TEXT, "bold", "midtop", scale=2)
        self.g.text(s, st.style, (r.centerx, r.top + 42), T.ACCENT_DARK, "bold", "midtop")
        self.g.paragraph(s, st.rule, (r.left + 16, r.top + 62), r.width - 32, T.TEXT)
        left = max(0.0, INTRO - (now - self.t_enter))
        G.bar(s, (r.left + 16, r.bottom - 12, r.width - 32, 3), 1 - left / INTRO)
        self.g.text(s, "Enter: start now   Esc: back", (G.BASE_W // 2, r.bottom + 8), G.CREAM, "small", "midtop")

    def _count(self, s, beat):
        n = S.COUNT_IN - int(beat)
        k = G.ease_out_back((beat % 1.0) * 3)
        img = self.g.render(str(n), T.WHITE, "bold", 3)
        if k < 1:
            img = pygame.transform.scale_by(img, 0.6 + 0.4 * k)
        s.blit(img, img.get_rect(center=(G.BASE_W // 2, 46)))

    def _popup(self, s, now):
        if not self.popup or now - self.popup[2] >= 0.7:
            return
        grade, sub, t = self.popup
        x, y = self.scene.popup_pos
        y += round(4 * (1 - G.ease_out((now - t) / 0.25)))
        text = R.LABEL[grade]
        w = max(self.g.width(text, "bold"), self.g.width(sub, "small") if sub else 0) + 16
        r = pygame.Rect(0, 0, w, 30 if sub else 19)
        r.center = (x, y)
        G.card(s, r, T.CARD, T.LINE)
        col = T.ACCENT_DARK if grade == R.PERFECT else (T.ACCENT if grade == R.GOOD else T.MUTED)
        self.g.text(s, text, (r.centerx, r.top + 2), col, "bold", "midtop")
        if sub:
            self.g.text(s, sub, (r.centerx, r.top + 16), T.MUTED, "small", "midtop")

    def _lane(self, s, now, beat):
        """The guide strip: 8 beats per page. Your-turn spans are shaded; cues appear once heard,
        and (with the guide on) the beats to blink on appear once their cue has played."""
        st = self.stage
        pygame.draw.rect(s, T.CARD, (0, SCENE_BOT, G.BASE_W, G.BASE_H - SCENE_BOT))
        pygame.draw.line(s, T.LINE, (0, SCENE_BOT), (G.BASE_W, SCENE_BOT))
        if beat < S.COUNT_IN:
            for i in range(S.COUNT_IN):
                x = G.BASE_W // 2 - 27 + i * 18
                pygame.draw.circle(s, T.ACCENT if beat >= i else T.LINE, (x, 178), 4)
            self.g.paragraph(s, st.rule, (T.MARGIN + 10, 188), G.BASE_W - 2 * T.MARGIN - 20, T.TEXT)
            return
        page = max(0, int((beat - S.COUNT_IN) // S.PAGE_BEATS))
        base = S.COUNT_IN + S.PAGE_BEATS * page
        px = LANE.width / S.PAGE_BEATS

        def bx(b):
            return round(LANE.left + (b - base) * px)

        def on_page(b):
            return base - 1e-6 <= b <= base + S.PAGE_BEATS + 1e-6

        for a, b in st.turns:
            if b > base and a < base + S.PAGE_BEATS:
                x0, x1 = max(LANE.left, bx(a)), min(LANE.right, bx(b))
                on = a <= beat < b
                pygame.draw.rect(s, T.ACCENT_SOFT if on else T.BG, (x0, LANE.top, x1 - x0, LANE.height))
        mid = LANE.centery
        for k in range(S.PAGE_BEATS + 1):
            x = round(LANE.left + k * px)
            pygame.draw.line(s, T.LINE if k % 4 else T.FAINT, (x, LANE.top), (x, LANE.bottom))
        pygame.draw.line(s, T.LINE, (LANE.left, mid), (LANE.right, mid))
        turn = st.your_turn(beat)
        self.g.text(s, "Cue", (LANE.left - 6, (LANE.top + mid) // 2), T.MUTED if not turn else T.FAINT, "small", "midright")
        self.g.text(s, "You", (LANE.left - 6, (mid + LANE.bottom) // 2), T.ACCENT_DARK if turn else T.FAINT, "small", "midright")
        cy, ny = (LANE.top + mid) // 2, (mid + LANE.bottom) // 2
        for q in st.cues:
            if on_page(q.beat) and now >= q.time:
                if q.actor == "drum":
                    pygame.draw.line(s, T.FAINT, (bx(q.beat), cy - 2), (bx(q.beat), cy + 2))
                else:
                    pygame.draw.circle(s, T.TEXT if q.pitch == "hi" else T.MUTED, (bx(q.beat), cy), 3 if q.pitch == "hi" else 2)
        guide = self.ctx.settings.show_guide
        for i, n in enumerate(st.notes):
            if not on_page(n.beat):
                continue
            x = bx(n.beat)
            m = self.judge.matched[i]
            if m is not None:
                if m.grade == R.MISS:
                    pygame.draw.line(s, T.MUTED, (x - 3, ny - 3), (x + 3, ny + 3))
                    pygame.draw.line(s, T.MUTED, (x - 3, ny + 3), (x + 3, ny - 3))
                else:
                    pygame.draw.circle(s, T.GRADE[m.grade], (x, ny), 4)
            elif guide and beat >= n.reveal:
                pygame.draw.circle(s, T.ACCENT, (x, ny), 4, 1)
        x = max(LANE.left, min(LANE.right, bx(beat)))
        pygame.draw.line(s, T.TEXT, (x, LANE.top - 2), (x, LANE.bottom + 1))


class InterludeScreen(Screen):
    """Between medley games: the next game's name and its one-line goal."""

    def __init__(self, ctx, queue, played):
        super().__init__(ctx)
        self.queue = queue
        self.played = played
        self.next = S.make_stage(queue[0])

    def enter(self):
        super().enter()
        self.ctx.audio.play_jingle("jingle_medley")

    def key(self, k):
        if k == pygame.K_ESCAPE:
            if self.ctx.confirm_twice(LEAVE_TOAST):
                self.ctx.audio.stop()
                self.ctx.go_select()
            return True
        return False

    def update(self, now):
        if now - self.t_enter >= INTERLUDE:
            self.ctx.go(PlayScreen(self.ctx, self.queue.pop(0), self.queue, self.played, intro=False), fade=False)

    def draw(self, s, now):
        s.fill(T.BG)
        total = len(self.played) + len(self.queue)
        self.topbar(s, "Medley", "%d of %d done" % (len(self.played), total))
        stage, sm = self.played[-1]
        self.g.text(s, "%s  %d%%" % (stage.title, round(sm["accuracy"])), (G.BASE_W // 2, 44), T.MUTED, "body", "midtop")
        self.g.text(s, "Next", (G.BASE_W // 2, 78), T.FAINT, "small", "midtop")
        self.g.text(s, self.next.title, (G.BASE_W // 2, 92), T.TEXT, "bold", "midtop", scale=2)
        self.g.text(s, self.next.style, (G.BASE_W // 2, 122), T.ACCENT_DARK, "bold", "midtop")
        self.g.paragraph(s, self.next.rule, (60, 142), G.BASE_W - 120, T.MUTED)
        left = max(0.0, INTERLUDE - (now - self.t_enter))
        G.bar(s, (120, 184, 144, 4), 1 - left / INTERLUDE)
