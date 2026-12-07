"""Setup: camera, your eyes, rhythm timing, done.

The first start runs every step. A later start runs only the calibrations that are still missing.
The eye and timing calibrations also open on their own from Settings > Calibration (standalone).
"""
import math
import time

import pygame

from .. import rhythm as R
from .. import winenv
from . import gfx as G
from . import theme as T
from .screen import Screen, FOOTER_Y
from .settings import camera_text, device_row, SENS_NAMES
from .widgets import Button, ListView

STEP_NAMES = {"camera": "Camera", "eyes": "Your eyes", "timing": "Rhythm timing", "finish": "Done"}


class SetupState:
    def __init__(self, steps=("camera", "eyes", "timing", "finish")):
        self.steps = list(steps)
        self.offset = None


def screen_for(step, ctx, state):
    return {"camera": SetupCameraScreen, "eyes": SetupEyesScreen,
            "timing": SetupCalibScreen, "finish": SetupFinishScreen}[step](ctx, state)


class SetupScreen(Screen):
    music = "settings"
    key_name = ""

    def __init__(self, ctx, state=None, standalone=False, back=None):
        super().__init__(ctx)
        self.state = state or SetupState()
        self.standalone = standalone            # opened from Settings instead of the setup flow
        self._back_to = back

    @property
    def heading(self):
        return STEP_NAMES[self.key_name]

    # where the buttons lead -------------------------------------------------------------
    def leave_standalone(self):
        (self._back_to or self.ctx.open_calibration)()

    def next_step(self):
        steps = self.state.steps
        i = steps.index(self.key_name) if self.key_name in steps else len(steps) - 1
        if i + 1 < len(steps):
            self.ctx.go(screen_for(steps[i + 1], self.ctx, self.state))
        else:                                   # a later start that only had calibrations to do
            self.ctx.settings.first_run_done = True
            self.ctx.settings.save()
            self.ctx.go_home()
            self.ctx.toast("Calibration complete")

    def prev_step(self):
        steps = self.state.steps
        i = steps.index(self.key_name) if self.key_name in steps else 0
        if i > 0:
            self.ctx.go(screen_for(steps[i - 1], self.ctx, self.state))
        else:
            self.ctx.close()                    # back from the first step: setup waits for the next start

    # drawing -----------------------------------------------------------------------------
    def frame(self, s, intro=None, dark=False):
        s.fill(G.INK if dark else T.BG)
        if dark:
            return T.TOPBAR_H
        if self.standalone:
            self.topbar(s, self.heading)
        else:
            n = len(self.state.steps)
            i = self.state.steps.index(self.key_name) + 1 if self.key_name in self.state.steps else n
            self.topbar(s, "Setup", "Step %d of %d  ·  %s" % (i, n, self.heading))
        if not intro:
            return T.TOPBAR_H + 6
        return self.g.paragraph(s, intro, (T.MARGIN, T.TOPBAR_H + 6), G.BASE_W - 2 * T.MARGIN, T.MUTED) + 4

    def sim_note(self, s, text="Test mode: Space = blink"):
        if self.ctx.sim:
            self.g.text(s, text, (T.MARGIN, FOOTER_Y + 4), T.WARN, "small")


# ====================================================================== camera
class SetupCameraScreen(SetupScreen):
    """Pick the camera and make sure your face is found."""
    key_name = "camera"
    RING = (96, 104, 40)

    def __init__(self, ctx, state=None, standalone=False, back=None):
        super().__init__(ctx, state, standalone, back or (lambda: ctx.open_settings("camera")))
        self.face_since = None
        self.list = ListView(ctx, [device_row(ctx)], (178, 96, G.BASE_W - T.MARGIN - 178, ListView.ROW_H))
        if standalone:
            self.buttons = [Button("Done", "Enter", self.leave_standalone, "primary")]
        else:
            self.buttons = [Button("Next", "Enter", self.next_step, "primary", enabled=False),
                            Button("Later", "Esc", ctx.close, "ghost")]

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
        if not self.standalone:
            self.buttons[0].enabled = self.face_since is not None and now - self.face_since > 1.0

    def draw(self, s, now):
        self.frame(s, "Blinkythm watches your eyes through the webcam. Video stays on this computer and is "
                      "never saved or sent. Sit facing the screen in good light.")
        tr = self.ctx.tracker
        face = tr.face_visible and not tr.error
        cx, cy, r = self.RING
        G.ring(s, (cx, cy), r, 1.0 if face else 0.0, T.ACCENT, T.LINE, width=4)
        G.eye_icon(s, (cx, cy - 6), tr.eye_closed, T.ACCENT if face else T.FAINT, T.BG)
        self.g.text(s, "Face found" if face else "Looking...", (cx, cy + 6), T.ACCENT_DARK if face else T.MUTED,
                    "small", "midtop")
        self.list.draw(self.g, s)
        msg, col = camera_text(tr, self.ctx.sim)
        if not tr.error and not self.ctx.sim:
            msg = "%s  ·  %d fps" % (msg, round(tr.fps))
        self.g.paragraph(s, msg, (182, 118), G.BASE_W - T.MARGIN - 182, col)
        if not face and not tr.error:
            self.g.paragraph(s, "If your face is not found, check the lighting or pick another camera.",
                             (182, 140), G.BASE_W - T.MARGIN - 182, T.MUTED)
        self.sim_note(s)
        self.footer(s)


# ====================================================================== your eyes
def big_eye(s, center, closed, color, size=3):
    """The eye icon drawn larger (pixel-doubled) for the calibration screens."""
    img = pygame.Surface((13, 9), pygame.SRCALPHA)
    G.eye_icon(img, (6, 4), closed, color, (0, 0, 0, 0))
    img = pygame.transform.scale_by(img, size)
    s.blit(img, img.get_rect(center=center))


class SetupEyesScreen(SetupScreen):
    """Guided eye calibration. Every change is announced by a sound, because the eyes are closed for part of it:
    1. open: look at the dot near the bottom of the screen for 4 s (ticks count down the last 3 s);
    2. close: a falling tone, then time to close the eyes. The 3 s measurement starts only once the eyes
       are seen closing (or after 2.5 s if they never are), then a rising chime says to open again;
    3. check: blink 5 times; each detected blink fills a circle and plays a soft blip;
    4. done: saved to eye_calibration.json and used from now on.
    The dot sits low on the screen on purpose: eyes look narrowest when looking down, so the open level
    measured there is safe for the whole screen."""
    key_name = "eyes"
    OPEN_S, CLOSE_S, CLOSE_SETTLE = 4.0, 3.0, 0.6
    CLOSE_WAIT = 2.5             # longest wait for the eyes to close before measuring anyway
    CLOSING = 0.7                # eyes count as closing below this share of the open level
    CHECK_BLINKS = 5
    HELP_AFTER = 10.0            # seconds in the check before the sensitivity help appears
    DOT = (G.BASE_W // 2, 176)   # where to look while the eyes are open: low on the screen

    def __init__(self, ctx, state=None, standalone=False, back=None):
        super().__init__(ctx, state, standalone, back)
        self.phase = "intro"
        self.t_phase = time.perf_counter()
        self.open_time = 0.0                    # seconds of the open phase with the face in view
        self.open_samples, self.closed_samples = [], []
        self.levels = None
        self.reason = None
        self.blinks = []                        # times of the blinks counted in the check
        self.sens = ListView(ctx, [_sens_row(ctx)], (T.MARGIN + 130, 150, 150, ListView.ROW_H))
        self._last_tick = None
        self._last_frame = None
        self.closed_at = None                   # when the eyes were seen closed in the close phase
        self._below = 0.0
        self._set_buttons()

    def enter(self):
        super().enter()
        self.ctx.audio.prepare(["cue_close", "cue_open", "tick", "blip"])

    # buttons --------------------------------------------------------------------------
    def _set_buttons(self):
        back = Button("Back", "Esc", self._back, "ghost")
        if self.phase == "intro":
            self.buttons = [Button("Start", "Enter", self._start, "primary"), back]
        elif self.phase in ("open", "close"):
            self.buttons = [Button("Cancel", "Esc", self._cancel, "ghost")]
        elif self.phase == "failed":
            self.buttons = [Button("Try again", "Enter", self._start, "primary"), back]
        elif self.phase == "check":
            self.buttons = [Button("Redo", "R", self._start, "secondary"), back]
        else:                                   # done
            label = "Done" if self.standalone else "Next"
            self.buttons = [Button(label, "Enter", self._finish, "primary"),
                            Button("Redo", "R", self._start, "secondary")]
        self.focus = 0

    def _go(self, phase):
        self.phase = phase
        self.t_phase = time.perf_counter()
        self.closed_at = None
        self._below = 0.0
        self._last_tick = None
        self._set_buttons()

    def _start(self):
        self.open_samples, self.closed_samples = [], []
        self.blinks = []
        self.open_time = 0.0
        self.levels = None
        self._go("open")

    def _cancel(self):
        self._restore()
        self._go("intro")

    def _restore(self):
        """Back to the saved calibration (or none) if this one is not kept."""
        from .. import eyecal
        tr = self.ctx.tracker
        levels = eyecal.get(tr.source) if tr.source else None
        if levels:
            tr.detector.set_levels(*levels)
        elif tr.detector.calibrated:
            tr.detector.clear_levels()

    def _back(self):
        if self.phase != "done":
            self._restore()
        if self.standalone:
            self.leave_standalone()
        else:
            self.prev_step()

    def _save(self):
        from .. import eyecal
        tr = self.ctx.tracker
        eyecal.save(tr.source or "unknown", *self.levels, camera_index=self.ctx.settings.camera_index)
        self.ctx.audio.play_sfx("cue_open")
        self._go("done")

    def _finish(self):
        if self.standalone:
            self.leave_standalone()
            self.ctx.toast("Eye calibration saved")
        else:
            self.next_step()

    # input ----------------------------------------------------------------------------
    def key(self, k):
        if k == pygame.K_ESCAPE:
            self.press(len(self.buttons) - 1)
            return True
        if k == pygame.K_r and self.phase in ("check", "done"):
            self._start()
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.phase in ("intro", "failed", "done"):
            self.press(0)
            return True
        if self.phase == "check" and self.show_help:
            if k == pygame.K_RETURN:
                self._save()
                return True
            return self.sens.key(k)
        return False

    def hover(self, pos):
        if self.phase == "check":
            self.sens.hover(pos)
        super().hover(pos)

    def click(self, pos, right=False):
        if self.phase == "check" and self.show_help and self.sens.click(pos, right):
            return True
        return super().click(pos, right)

    def blink(self, onset):
        if self.phase == "check":
            self.blinks.append(time.perf_counter())
            self.ctx.audio.play_sfx("blip")
            if len(self.blinks) >= self.CHECK_BLINKS:
                self._save()

    @property
    def show_help(self):
        return self.phase == "check" and time.perf_counter() - self.t_phase > self.HELP_AFTER

    # timing ---------------------------------------------------------------------------
    def _tick_each_second(self, left):
        """A soft tick on every whole second left (3, 2, 1), so the countdown can be heard."""
        sec = math.ceil(left)
        if 1 <= sec <= 3 and sec != self._last_tick:
            self._last_tick = sec
            self.ctx.audio.play_sfx("tick")

    def update(self, now):
        tr = self.ctx.tracker
        dt = now - (self._last_frame or now)
        self._last_frame = now
        visible = tr.face_visible and not tr.error
        ear = tr.detector.ear if visible else None
        el = now - self.t_phase
        if self.phase == "open":
            if visible:                         # the clock only runs while the face is in view
                self.open_time += dt
                if self.open_time > 0.6:
                    self.open_samples.append(ear)
            self._tick_each_second(self.OPEN_S - self.open_time)
            if self.open_time >= self.OPEN_S:
                self.ctx.audio.play_sfx("cue_close")
                self._go("close")
        elif self.phase == "close":
            if self.closed_at is None:          # wait until the eyes are actually closing
                level = sorted(self.open_samples)[len(self.open_samples) // 2] if self.open_samples else None
                if ear is not None and level and ear < level * self.CLOSING:
                    self._below += dt
                else:
                    self._below = 0.0
                if self._below >= 0.2 or el >= self.CLOSE_WAIT:
                    self.closed_at = now
                return
            m = now - self.closed_at
            if ear is not None and m > self.CLOSE_SETTLE:
                self.closed_samples.append(ear)
            self._tick_each_second(self.CLOSE_S - m)
            if m >= self.CLOSE_S:
                self.ctx.audio.play_sfx("cue_open")
                from .. import eyecal
                o, c, reason = eyecal.check(self.open_samples, self.closed_samples)
                if reason:
                    self.reason = reason
                    self._go("failed")
                else:
                    self.levels = (o, c)
                    tr.detector.set_levels(o, c)
                    self._go("check")
                    self.t_phase += 0.4          # the chime is still ringing; blinks start after it

    # drawing --------------------------------------------------------------------------
    def draw(self, s, now):
        getattr(self, "draw_" + self.phase)(s, now)
        if self.phase == "close":               # dark screen: a light hint instead of the button row
            self.g.text(s, "Esc: cancel", (G.BASE_W - T.MARGIN, FOOTER_Y + 4), G.HAZE, "small", "topright")
        else:
            self.footer(s)

    def _steps_strip(self, s, y, active=None):
        """Three small pictures: eyes open, eyes closed, five blinks."""
        items = [("open", "Eyes open", "4 s"), ("close", "Eyes closed", "about 4 s"), ("check", "Blink 5 times", "")]
        w = 100
        x0 = G.BASE_W // 2 - (3 * w) // 2
        for i, (key, label, dur) in enumerate(items):
            cx = x0 + i * w + w // 2
            on = key == active
            col = T.ACCENT if (on or active is None) else T.FAINT
            if key == "check":
                for k in range(5):
                    pygame.draw.circle(s, col, (cx - 16 + 8 * k, y + 8), 3, 0 if k < 2 else 1)
            else:
                big_eye(s, (cx, y + 8), key == "close", col, 2)
            self.g.text(s, label, (cx, y + 20), T.TEXT if (on or active is None) else T.FAINT, "small", "midtop")
            if dur:
                self.g.text(s, dur, (cx, y + 32), T.FAINT, "small", "midtop")
            if i < 2:
                G.arrow(s, (x0 + (i + 1) * w, y + 8), 1, T.FAINT)

    def draw_intro(self, s, now):
        y = self.frame(s)
        self.g.text(s, "Let Blinkythm learn your eyes", (G.BASE_W // 2, y + 4), T.TEXT, "bold", "midtop")
        self.g.paragraph(s, "Sit the way you usually do. You will look at a dot near the bottom of the screen. "
                            "Sounds tell you when to close your eyes and when to open them.",
                         (T.MARGIN + 18, y + 24), G.BASE_W - 2 * T.MARGIN - 36, T.MUTED)
        self._steps_strip(s, y + 62)
        if self.ctx.eyes_calibrated():
            self.g.text(s, "Your eyes are already calibrated. Start to measure them again.",
                        (G.BASE_W // 2, y + 112), T.FAINT, "small", "midtop")
        self.sim_note(s, "Test mode: hold Space = eyes closed")

    def draw_open(self, s, now):
        self.frame(s)
        tr = self.ctx.tracker
        visible = tr.face_visible and not tr.error
        self.g.text(s, "Keep your eyes open", (G.BASE_W // 2, 46), T.TEXT, "bold", "midtop", scale=2)
        if visible:
            self.g.text(s, "Look at the dot below and relax.", (G.BASE_W // 2, 80), T.MUTED, "body", "midtop")
        else:
            self.g.text(s, "Your face is not visible. Move into view.", (G.BASE_W // 2, 80), T.WARN, "body", "midtop")
        left = max(0.0, self.OPEN_S - self.open_time)
        if left <= 3:
            self.g.text(s, "%d" % max(1, math.ceil(left)), (G.BASE_W // 2, 116), T.FAINT, "bold", "midtop", scale=2)
        x, y = self.DOT
        G.ring(s, (x, y), 12, self.open_time / self.OPEN_S, T.ACCENT, T.LINE, width=2)
        pulse = 1 + 0.5 * (1 + math.sin(now * 4)) / 2
        pygame.draw.circle(s, T.ACCENT_DARK, (x, y), round(3 * pulse))
        self.g.text(s, "Next: close your eyes at the low tone", (T.MARGIN, FOOTER_Y + 4), T.FAINT, "small")

    def draw_close(self, s, now):
        self.frame(s, dark=True)
        big_eye(s, (G.BASE_W // 2, 70), True, G.CREAM, 4)
        self.g.text(s, "Close your eyes", (G.BASE_W // 2, 96), G.CREAM, "bold", "midtop", scale=2)
        if self.closed_at is None:
            self.g.text(s, "Take your time. Measuring starts when they are closed.", (G.BASE_W // 2, 130), G.FOG, "body", "midtop")
            G.bar(s, (G.BASE_W // 2 - 60, 156, 120, 3), 0.0, G.FOG, (60, 56, 84))
        else:
            self.g.text(s, "Keep them closed. Open them at the chime.", (G.BASE_W // 2, 130), G.FOG, "body", "midtop")
            G.bar(s, (G.BASE_W // 2 - 60, 156, 120, 3), (now - self.closed_at) / self.CLOSE_S, G.FOG, (60, 56, 84))

    def draw_check(self, s, now):
        self.frame(s)
        tr = self.ctx.tracker
        self.g.text(s, "Now blink 5 times", (G.BASE_W // 2, 30), T.TEXT, "bold", "midtop", scale=2)
        self.g.text(s, "at your usual pace", (G.BASE_W // 2, 62), T.MUTED, "body", "midtop")
        closed = tr.eye_closed
        recent = bool(self.blinks) and time.perf_counter() - self.blinks[-1] < 0.3
        big_eye(s, (G.BASE_W // 2, 96), closed, T.ACCENT if (closed or recent) else T.MUTED, 3)
        n = len(self.blinks)
        for k in range(self.CHECK_BLINKS):
            x = G.BASE_W // 2 - 40 + 20 * k
            if k < n:
                age = time.perf_counter() - self.blinks[k]
                pygame.draw.circle(s, T.ACCENT, (x, 124), 5 + (1 if age < 0.15 else 0))
            else:
                pygame.draw.circle(s, T.LINE, (x, 124), 5, 1)
        self._meter(s, (G.BASE_W // 2 - 70, 140, 140, 4))
        if self.show_help:
            self.g.text(s, "Blinks missed? Raise:", (T.MARGIN + 124, 152), T.WARN, "small", "topright")
            self.sens.draw(self.g, s)
            self.g.text(s, "Enter: save anyway", (T.MARGIN, FOOTER_Y + 4), T.FAINT, "small")
        else:
            self.sim_note(s)

    def _meter(self, s, rect):
        """Live eye openness from closed (left) to open (right), with the point where a blink starts."""
        det = self.ctx.tracker.detector
        r = pygame.Rect(rect)
        G.pill(s, r, T.LINE)
        if det.ear is not None:
            v = max(0.0, min(1.0, det.norm(det.ear)))
            G.pill(s, (r.left, r.top, max(2, round(r.width * v)), r.height), T.MUTED if v > det.threshold_share else T.ACCENT)
        tx = r.left + round(r.width * det.threshold_share)
        pygame.draw.line(s, T.TEXT, (tx, r.top - 2), (tx, r.bottom + 1))
        self.g.text(s, "closed", (r.left - 5, r.centery), T.FAINT, "small", "midright")
        self.g.text(s, "open", (r.right + 5, r.centery), T.FAINT, "small", "midleft")

    def draw_done(self, s, now):
        self.frame(s)
        cx = G.BASE_W // 2
        G.ring(s, (cx, 76), 26, 1.0, T.ACCENT, T.LINE, width=3)
        pygame.draw.lines(s, T.ACCENT_DARK, False, [(cx - 9, 76), (cx - 3, 82), (cx + 10, 69)], 3)
        self.g.text(s, "Your eyes are calibrated", (cx, 112), T.TEXT, "bold", "midtop")
        self.g.paragraph(s, "Saved on this computer and used every time Blinkythm starts. You can measure again "
                            "from Settings > Calibration.", (cx - 130, 130), 260, T.MUTED)

    def draw_failed(self, s, now):
        y = self.frame(s)
        big_eye(s, (G.BASE_W // 2, 70), False, T.WARN, 3)
        self.g.text(s, "That did not work", (G.BASE_W // 2, 92), T.TEXT, "bold", "midtop")
        self.g.paragraph(s, self.reason or "", (G.BASE_W // 2 - 130, 110), 260, T.MUTED)


def _sens_row(ctx):
    from .widgets import Row
    s = ctx.settings

    def change(d):
        s.blink_sensitivity = max(0, min(2, s.blink_sensitivity + d))
        ctx.tracker.set_sensitivity(s.blink_sensitivity)
    return Row("Sensitivity", "num", change=change, show=lambda: SENS_NAMES[s.blink_sensitivity])


# ====================================================================== timing
class SetupCalibScreen(SetupScreen):
    """Rhythm timing, after A Dance of Fire and Ice's calibration: a groove loops, you blink on every beat
    for as long as you like, and the number in the middle is the input delay that would be saved now.
    Nothing on screen moves with the beat, so the measurement follows your ears."""
    music = None                       # the groove plays on its own channel
    key_name = "timing"

    def __init__(self, ctx, state=None, standalone=False, back=None):
        super().__init__(ctx, state, standalone, back)
        self.cal = None
        self.t0 = None
        self.beat = 60.0 / R.CAL_BPM
        self.last_blink = -10.0
        self._shown = None
        self._last_draw = None
        reset = Button("Reset", "R", self._reset, "secondary")
        if standalone:
            self.buttons = [Button("Save", "Enter", self._save, "primary", enabled=False),
                            reset, Button("Back", "Esc", self.leave_standalone, "ghost")]
        else:
            self.buttons = [Button("Next", "Enter", self._next, "primary", enabled=not ctx.audio.ok),
                            reset, Button("Back", "Esc", self.prev_step, "ghost")]

    def enter(self):
        super().enter()
        t0, beat = self.ctx.audio.play_music_loop(R.CAL_ROLE)
        self.beat = beat
        if t0 is not None:
            self.t0 = t0
            self.cal = R.Calibrator(t0, beat)

    def leave(self):
        self.ctx.audio.stop()

    def _reset(self):
        if self.cal is not None:
            self.cal.reset()

    def _ready_offset(self):
        off, sd, n, ready = self.cal.state() if self.cal else (None, None, 0, False)
        return off if ready else None

    def _store(self):
        off = self._ready_offset()
        if off is not None:
            s = self.ctx.settings
            s.latency_offset = round(off, 3)
            s.timing_calibrated = True
            s.save()
        elif not self.ctx.audio.ok:            # no sound device: nothing to measure, do not ask again
            self.ctx.settings.timing_calibrated = True
            self.ctx.settings.save()

    def _next(self):
        self._store()
        self.state.offset = self.ctx.settings.latency_offset
        self.next_step()

    def _save(self):
        self._store()
        self.leave_standalone()
        self.ctx.toast("Input delay saved: %+d ms" % round(self.ctx.settings.latency_offset * 1000))

    def key(self, k):
        if k == pygame.K_r:
            self.press(1)
            return True
        if k == pygame.K_ESCAPE:
            self.press(2)
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.press(0)
            return True
        return False

    def blink(self, onset):
        self.last_blink = time.perf_counter()
        if self.cal is not None:
            self.cal.add(onset)

    def update(self, now):
        if self.ctx.audio.ok:
            self.buttons[0].enabled = self.cal is not None and self.cal.state()[3]

    def draw(self, s, now):
        self.frame(s)
        cx = G.BASE_W // 2
        off, sd, n, ready = self.cal.state() if self.cal else (None, None, 0, False)
        if not self.ctx.audio.ok:
            self.g.text(s, "No sound device", (cx, 60), T.WARN, "bold", "midtop")
            self.g.paragraph(s, "Timing is measured against music. Connect speakers or headphones, or skip "
                                "this step for now.", (cx - 130, 80), 260, T.MUTED)
            self.footer(s)
            return
        self.g.text(s, "Blink on every beat of the music", (cx, 26), T.TEXT, "bold", "midtop")
        self.g.text(s, "Blink on the clack you hear on every beat. Keep going until the number settles.", (cx, 42), T.MUTED, "small", "midtop")

        # the number: the input delay that Save would store right now, easing towards new values
        saved = self.ctx.settings.latency_offset
        target = off if off is not None else None
        if target is not None:
            if self._shown is None:
                self._shown = target
            dt = now - (self._last_draw or now)
            self._shown += (target - self._shown) * min(1.0, dt * 8)
        self._last_draw = now
        age = now - self.last_blink
        G.ripple(s, (cx, 84), age, T.ACCENT, life=0.4, size=26)
        self.g.text(s, "INPUT DELAY", (cx, 60), T.FAINT, "small", "midtop")
        if self._shown is None:
            col = T.ACCENT if age < 0.25 else T.FAINT
            self.g.text(s, "- - -", (cx, 76), col, "bold", "midtop", scale=2)
        else:
            col = T.ACCENT_DARK if ready else T.TEXT
            self.g.text(s, "%+d ms" % round(self._shown * 1000), (cx, 72), col, "bold", "midtop", scale=2)

        # how many steady blinks so far
        y = 112
        need = R.CAL_MIN_HITS
        for k in range(need):
            x = cx - (need - 1) * 6 + 12 * k
            if k < min(n, need):
                pygame.draw.circle(s, T.ACCENT, (x, y), 3)
            else:
                pygame.draw.circle(s, T.LINE, (x, y), 3, 1)
        if ready:
            status, col = "Steady. Press Enter to save.", T.ACCENT_DARK
        elif n >= need:
            status, col = "Still uneven. Keep blinking with the beat.", T.WARN
        elif not (self.cal and self.cal.errors):
            status, col = "Start whenever you are ready.", T.MUTED
        else:
            status, col = "%d more steady blinks" % (need - n), T.MUTED
        self.g.text(s, status, (cx, y + 8), col, "small", "midtop")

        # spread: recent blinks around your own average (not around a "right" answer)
        if off is not None and self.cal:
            used = self.cal.used()
            r = pygame.Rect(cx - 80, 142, 160, 9)
            pygame.draw.line(s, T.LINE, (r.left, r.centery), (r.right, r.centery))
            recent = self.cal.errors[-R.CAL_RECENT:]
            for k, e in enumerate(recent):
                x = r.centerx + round((e - off) / 0.15 * (r.width // 2))
                if r.left <= x <= r.right:
                    c = T.TEXT if k == len(recent) - 1 else (T.ACCENT if e in used else T.FAINT)
                    pygame.draw.rect(s, c, (x - 1, r.top + 2, 3, 5))
            self.g.text(s, "earlier", (r.left - 4, r.centery), T.FAINT, "small", "midright")
            self.g.text(s, "later", (r.right + 4, r.centery), T.FAINT, "small", "midleft")
            self.g.text(s, "your blinks, around your average", (cx, r.bottom + 3), T.FAINT, "small", "midtop")
        if self.ctx.timing_calibrated():
            self.g.text(s, "Saved now: %+d ms" % round(saved * 1000), (T.MARGIN, FOOTER_Y + 4), T.FAINT, "small")
        self.sim_note(s)
        self.footer(s)


# ====================================================================== finish
class SetupFinishScreen(SetupScreen):
    key_name = "finish"

    def __init__(self, ctx, state=None, standalone=False, back=None):
        super().__init__(ctx, state, standalone, back)
        self.monitor_on = True
        self.autostart = winenv.is_autostart()
        from .widgets import Row

        def flip_monitor():
            self.monitor_on = not self.monitor_on

        def flip_autostart():
            self.autostart = not self.autostart

        rows = [Row("Monitor blinking", "bool", get=lambda: self.monitor_on, change=flip_monitor),
                Row("Start Blinkythm with Windows", "bool", get=lambda: self.autostart and winenv.IS_WIN,
                    change=flip_autostart, enabled=winenv.IS_WIN, note="" if winenv.IS_WIN else "Windows only")]
        self.list = ListView(ctx, rows, (T.MARGIN, 84, G.BASE_W - 2 * T.MARGIN, 2 * ListView.ROW_H))
        self.buttons = [Button("Finish", "Enter", self._finish, "primary"),
                        Button("Back", "Esc", self.prev_step, "ghost")]

    def _finish(self):
        s = self.ctx.settings
        s.monitoring = self.monitor_on
        s.first_run_done = True
        s.save()
        if winenv.IS_WIN:
            winenv.set_autostart(self.autostart)
        self.ctx.go_home()
        self.ctx.toast("You're all set")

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
                      "a short eye break. Until then it waits in the tray. You can change this in Settings."
                   % (st.screen_minutes, st.blink_threshold))
        G.card(s, self.list.rect.inflate(8, 8))
        self.list.draw(self.g, s)
        self.g.text(s, "Space toggles  ·  closing the window keeps Blinkythm in the tray",
                    (T.MARGIN, self.list.rect.bottom + 12), T.FAINT, "small")
        self.footer(s)
