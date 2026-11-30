"""First-run setup (camera, timing, finish). The camera and timing screens also open from Settings."""
import math
import time

import pygame

from .. import rhythm as R
from .. import winenv
from . import gfx as G
from . import theme as T
from .screen import Screen, FOOTER_Y
from .settings import camera_text, device_row, sensitivity_row
from .widgets import Button, ListView, Row


class SetupState:
    def __init__(self):
        self.offset = None


class SetupScreen(Screen):
    music = "settings"
    step = 0
    heading = ""

    def __init__(self, ctx, state=None, standalone=False):
        super().__init__(ctx)
        self.state = state or SetupState()
        self.standalone = standalone            # opened from Settings instead of first-run setup

    def back_to_settings(self):
        self.ctx.open_settings()

    def frame(self, s, intro):
        s.fill(T.BG)
        if self.standalone:
            self.topbar(s, self.heading)
        else:
            self.topbar(s, "Setup", "%d of 3  ·  %s" % (self.step, self.heading))
        return self.g.paragraph(s, intro, (T.MARGIN, T.TOPBAR_H + 6), G.BASE_W - 2 * T.MARGIN, T.MUTED) + 4

    def sim_note(self, s):
        if self.ctx.sim:
            self.g.text(s, "Test mode: Space = blink", (T.MARGIN, FOOTER_Y + 4), T.WARN, "small")


# ====================================================================== camera
class SetupCameraScreen(SetupScreen):
    """Shows live what the detector sees, so missed blinks are obvious and can be fixed on the spot."""
    step = 1
    heading = "Camera"
    GRAPH = pygame.Rect(118, 52, G.BASE_W - T.MARGIN - 118, 56)
    COUNTER = (62, 86, 32)

    def __init__(self, ctx, state=None, standalone=False):
        super().__init__(ctx, state, standalone)
        self.face_since = None
        self.start_count = ctx.tracker.detector.count
        self.last_count = self.start_count
        self.flash = -10.0
        rows = [device_row(ctx), sensitivity_row(ctx),
                Row("Re-learn my eyes", "action", change=self._relearn, note="keep your eyes relaxed")]
        self.list = ListView(ctx, rows, (self.GRAPH.left, self.GRAPH.bottom + 8, self.GRAPH.width, 3 * ListView.ROW_H))
        self.list.sel = 1
        if standalone:
            self.buttons = [Button("Done", "Enter", self.back_to_settings, "primary")]
        else:
            self.buttons = [Button("Next", "Enter", self._next, "primary", enabled=False),
                            Button("Later", "Esc", ctx.close, "ghost")]

    def _relearn(self):
        self.ctx.tracker.detector.reset_baseline()

    def _next(self):
        self.ctx.go(SetupCalibScreen(self.ctx, self.state))

    def key(self, k):
        if k == pygame.K_ESCAPE:
            self.press(len(self.buttons) - 1)
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.press(0)
            return True
        return self.list.key(k)

    def hover(self, pos):
        self.list.hover(pos)
        super().hover(pos)

    def click(self, pos, right=False):
        return self.list.click(pos, right) or super().click(pos, right)

    def update(self, now):
        tr = self.ctx.tracker
        if tr.face_visible and not tr.error:
            if self.face_since is None:
                self.face_since = now
        else:
            self.face_since = None
        c = tr.detector.count
        if c != self.last_count:
            self.last_count = c
            self.flash = now
        if not self.standalone:
            self.buttons[0].enabled = self.face_since is not None and now - self.face_since > 1.0

    def _graph(self, s, now):
        g = self.GRAPH
        det = self.ctx.tracker.detector
        G.card(s, g)

        def gy(ratio):
            return g.bottom - 4 - round(max(0.0, min(1.3, ratio)) / 1.3 * (g.height - 8))

        def gx(t):
            return g.right - 3 - round((now - t) / 5.0 * (g.width - 6))

        for t in list(det.marks):                       # detected blinks
            x = gx(t)
            if g.left + 2 < x < g.right - 2:
                pygame.draw.rect(s, T.ACCENT_SOFT, (x - 1, g.top + 2, 3, g.height - 4))
        ty = gy(det.close_ratio)                        # below this line counts as closed
        for x in range(g.left + 3, g.right - 3, 4):
            pygame.draw.line(s, T.FAINT, (x, ty), (x + 1, ty))
        oy = gy(1.0)                                    # your usual open level
        pygame.draw.line(s, T.LINE, (g.left + 3, oy), (g.right - 4, oy))
        pts = [(gx(t), gy(r)) for t, r in list(det.history) if r is not None and gx(t) > g.left + 2]
        if len(pts) > 1:
            pygame.draw.lines(s, T.ACCENT, False, pts)
        self.g.text(s, "closed below this line", (g.left + 5, ty + 1), T.FAINT, "small")
        if det.learning:
            self.g.text(s, "Learning your eyes...", (g.left + 5, g.top + 3), T.MUTED, "small")

    def draw(self, s, now):
        self.frame(s, "Blink a few times at your normal pace. Each blink should add one to the counter. "
                      "If some are missed, raise the sensitivity.")
        tr = self.ctx.tracker
        cx, cy, r = self.COUNTER
        hot = now - self.flash < 0.3
        G.ring(s, (cx, cy), r, 1.0, T.ACCENT if hot else T.LINE, T.LINE, width=3)
        self.g.text(s, str(tr.detector.count - self.start_count), (cx, cy - 4), T.ACCENT_DARK if hot else T.TEXT,
                    "bold", "center", scale=2)
        self.g.text(s, "blinks", (cx, cy + 12), T.MUTED, "small", "midtop")
        self._graph(s, now)
        self.list.draw(self.g, s)
        msg, col = camera_text(tr, self.ctx.sim)
        if not tr.error and not self.ctx.sim:
            msg = "%s  ·  %s  ·  %d fps" % (msg, tr.source or "starting", round(tr.fps))
        if not tr.face_visible and not tr.error:
            msg, col = "Face not visible: sit facing the camera in good light.", T.WARN
        self.g.text(s, msg[:60], (T.MARGIN, self.list.rect.bottom + 4), col, "small")
        self.sim_note(s)
        self.footer(s)


# ====================================================================== timing
class SetupCalibScreen(SetupScreen):
    """Blink along to a steady beat for as long as you like; the offset settles as blinks come in."""
    music = None                       # only the metronome
    step = 2
    heading = "Timing"
    RING = (150, 112, 38)              # centre x, centre y, radius

    def __init__(self, ctx, state=None, standalone=False):
        super().__init__(ctx, state, standalone)
        self.cal = None
        self.t0 = None
        self.last = None               # (time, error) of the latest blink
        self._shown = None
        self._last_draw = None
        reset = Button("Reset", "R", self._reset, "secondary")
        if standalone:
            self.buttons = [Button("Save", "Enter", self._save, "primary", enabled=False),
                            reset, Button("Back", "Esc", self.back_to_settings, "ghost")]
        else:
            self.buttons = [Button("Next", "Enter", self._next, "primary", enabled=not ctx.audio.ok),
                            reset, Button("Back", "Esc", lambda: ctx.go(SetupCameraScreen(ctx, self.state)), "ghost")]

    def enter(self):
        super().enter()
        from ..audio import render_clicks, SR
        # one bar (4 beats) looped by the mixer: sample-exact and it never runs out
        ticks = [(k * R.CAL_BEAT, k == 0) for k in range(4)]
        buf = render_clicks(ticks, 4 * R.CAL_BEAT, self.ctx.audio.bank)[: int(round(4 * R.CAL_BEAT * SR))]
        t0 = self.ctx.audio.play_loop(buf)
        if t0 is not None:
            self.t0 = t0
            self.cal = R.Calibrator(t0)

    def leave(self):
        self.ctx.audio.stop()

    def _reset(self):
        if self.cal is not None:
            self.cal.reset()
        self.last = None

    def _ready_offset(self):
        off, sd, n, ready = self.cal.state() if self.cal else (None, None, 0, False)
        return off if ready else None

    def _next(self):
        off = self._ready_offset()
        if off is not None:
            self.state.offset = off
        self.ctx.go(SetupFinishScreen(self.ctx, self.state))

    def _save(self):
        off = self._ready_offset()
        if off is not None:
            self.ctx.settings.latency_offset = round(off, 3)
            self.ctx.settings.save()
        self.back_to_settings()

    def key(self, k):
        if k == pygame.K_r:
            self.press(1)
            return True
        if k == pygame.K_ESCAPE:
            self.press(2)
            return True
        return super().key(k)

    def blink(self, onset):
        if self.cal is not None:
            e = self.cal.add(onset)
            if e is not None:
                self.last = (time.perf_counter(), e)

    def update(self, now):
        if self.ctx.audio.ok:
            self.buttons[0].enabled = self.cal is not None and self.cal.state()[3]

    def _point(self, angle, rad):
        cx, cy, _ = self.RING
        return round(cx + rad * math.sin(angle)), round(cy - rad * math.cos(angle))

    def draw(self, s, now):
        self.frame(s, "Blink on every tick. Keep going until the offset stops moving, then press Enter.")
        cx, cy, r = self.RING
        beat = (now - self.t0) / R.CAL_BEAT if self.t0 is not None else 0.0
        pulse = G.beat_pulse(beat) if self.t0 is not None else 0.0
        G.ring(s, (cx, cy), r, 0.0, T.ACCENT, T.LINE, width=2)
        # the tick sounds when the dot passes the notch at the top (0 ms)
        pygame.draw.line(s, T.MUTED, (cx, cy - r - 3), (cx, cy - r + 3))
        if pulse > 0.3:
            pygame.draw.circle(s, T.FAINT, (cx, cy - r), round(2 + 3 * pulse), 1)
        if self.t0 is not None:
            pygame.draw.circle(s, T.TEXT, self._point(2 * math.pi * (beat % 1.0), r - 1), 3)
        # where recent blinks landed (angle = error as a share of the beat); older marks fade
        recent = self.cal.errors[-R.CAL_RECENT:] if self.cal else []
        good = self.cal.used() if self.cal else []
        for k, e in enumerate(recent):
            col = T.TEXT if k == len(recent) - 1 else (T.ACCENT if e in good else T.FAINT)
            px, py = self._point(2 * math.pi * e / R.CAL_BEAT, r + 6)
            pygame.draw.rect(s, col, (px - 1, py - 1, 3, 3))
        # the arrow is the offset that would be applied right now; the faint notch is the saved one
        off, sd, n, ready = self.cal.state() if self.cal else (None, None, 0, False)
        saved = self.ctx.settings.latency_offset
        target = off if off is not None else saved
        if self._shown is None:
            self._shown = target
        dt = now - (self._last_draw or now)
        self._shown += (target - self._shown) * min(1.0, dt * 10)
        self._last_draw = now
        a = 2 * math.pi * saved / R.CAL_BEAT
        pygame.draw.line(s, T.FAINT, self._point(a, r + 11), self._point(a, r + 15))
        a = 2 * math.pi * self._shown / R.CAL_BEAT
        col = T.ACCENT if (ready or off is None) else T.WARN
        tip, base = self._point(a, r + 10), self._point(a, r + 18)
        side = (round(4 * math.cos(a)), round(4 * math.sin(a)))
        pygame.draw.polygon(s, col, [tip, (base[0] + side[0], base[1] + side[1]), (base[0] - side[0], base[1] - side[1])])
        sa = math.sin(a)
        self.g.text(s, "%+d ms" % round(self._shown * 1000), self._point(a, r + 28), col, "small",
                    "midleft" if sa > 0.2 else ("midright" if sa < -0.2 else "midbottom"))
        closed = self.ctx.tracker.eye_closed
        G.eye_icon(s, (cx, cy - 4), closed, T.ACCENT if closed else T.FAINT, T.BG)
        if self.last and now - self.last[0] < 0.6:
            self.g.text(s, "%+d ms" % round(self.last[1] * 1000), (cx, cy + 6), T.TEXT, "small", "midtop")
        # numbers
        box = G.card(s, (250, 60, G.BASE_W - T.MARGIN - 250, 92))
        bx, by = box.left + 8, box.top + 8
        self.g.text(s, "Offset", (bx, by), T.MUTED, "small")
        self.g.text(s, "-" if off is None else "%+d ms" % round(off * 1000), (box.right - 8, by - 2),
                    T.ACCENT_DARK if ready else T.TEXT, "bold", "topright")
        self.g.text(s, "Spread", (bx, by + 20), T.MUTED, "small")
        self.g.text(s, "-" if sd is None else "%d ms" % round(sd * 1000), (box.right - 8, by + 20), T.TEXT, "small", "topright")
        self.g.text(s, "Blinks", (bx, by + 34), T.MUTED, "small")
        self.g.text(s, "%d / %d" % (n, R.CAL_MIN_HITS) if n < R.CAL_MIN_HITS else "%d" % n,
                    (box.right - 8, by + 34), T.TEXT, "small", "topright")
        if not self.ctx.audio.ok:
            status, col = "No audio device. You can skip this.", T.WARN
        elif ready:
            status, col = "Steady. Press Enter.", T.ACCENT_DARK
        elif n >= R.CAL_MIN_HITS:
            status, col = "Still uneven. Keep going.", T.WARN
        else:
            status, col = "Blink on each tick.", T.MUTED
        self.g.paragraph(s, status, (bx, by + 54), box.width - 16, col)
        self.g.text(s, "Saved: %+d ms" % round(saved * 1000), (box.left, box.bottom + 5), T.FAINT, "small")
        self.sim_note(s)
        self.footer(s)


# ====================================================================== finish
class SetupFinishScreen(SetupScreen):
    step = 3
    heading = "Done"

    def __init__(self, ctx, state=None, standalone=False):
        super().__init__(ctx, state, standalone)
        self.monitor_on = True
        self.autostart = winenv.is_autostart()
        st = ctx.settings

        def flip_monitor():
            self.monitor_on = not self.monitor_on

        def flip_autostart():
            self.autostart = not self.autostart

        offset = self.state.offset if self.state.offset is not None else st.latency_offset
        rows = [Row("Monitor blinking", "bool", get=lambda: self.monitor_on, change=flip_monitor),
                Row("Start Blinkythm with Windows", "bool", get=lambda: self.autostart and winenv.IS_WIN,
                    change=flip_autostart, enabled=winenv.IS_WIN, note="" if winenv.IS_WIN else "Windows only"),
                Row("Input delay offset", "info", show=lambda: "%+d ms" % round(offset * 1000))]
        self.list = ListView(ctx, rows, (T.MARGIN, 80, G.BASE_W - 2 * T.MARGIN, 3 * ListView.ROW_H))
        self.buttons = [Button("Finish", "Enter", self._finish, "primary"),
                        Button("Back", "Esc", lambda: ctx.go(SetupCalibScreen(ctx, self.state)), "ghost")]

    def _finish(self):
        s = self.ctx.settings
        if self.state.offset is not None:
            s.latency_offset = self.state.offset
        s.monitoring = self.monitor_on
        s.first_run_done = True
        s.save()
        if winenv.IS_WIN:
            winenv.set_autostart(self.autostart)
        self.ctx.go_home()

    def key(self, k):
        if k == pygame.K_ESCAPE:
            self.press(1)
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.press(0)
            return True
        return self.list.key(k)

    def hover(self, pos):
        self.list.hover(pos)
        super().hover(pos)

    def click(self, pos, right=False):
        return self.list.click(pos, right) or super().click(pos, right)

    def draw(self, s, now):
        st = self.ctx.settings
        self.frame(s, "After %d minutes at the screen with fewer than %d blinks a minute, Blinkythm will suggest "
                      "a short eye break. It waits in the tray until then. You can change all of this in Settings."
                   % (st.screen_minutes, st.blink_threshold))
        G.card(s, self.list.rect.inflate(8, 8))
        self.list.draw(self.g, s)
        self.g.text(s, "Space toggles", (T.MARGIN, self.list.rect.bottom + 10), T.FAINT, "small")
        self.footer(s)
