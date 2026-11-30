"""Settings: one scrolling list."""
import pygame

from .. import __version__, winenv
from . import gfx as G
from . import theme as T
from .screen import Screen, FOOTER_Y
from .widgets import Button, ListView, Row

SENS_NAMES = ["Low", "Normal", "High"]


def camera_text(tracker, sim):
    """(text, colour) describing the camera state."""
    if tracker.error:
        return tracker.error, T.WARN
    if sim:
        return "Test mode, no camera", T.MUTED
    return "Camera %d connected" % tracker.camera_index, T.MUTED


def num_row(settings, label, key, lo, hi, step, fmt, scale=1.0, after=None):
    def change(d):
        v = max(lo, min(hi, round(getattr(settings, key) * scale + d * step)))
        setattr(settings, key, v / scale if scale != 1.0 else v)
        if after:
            after()
    return Row(label, "num", change=change, show=lambda: fmt % round(getattr(settings, key) * scale))


def bool_row(settings, label, key, after=None):
    def flip():
        setattr(settings, key, not getattr(settings, key))
        if after:
            after()
    return Row(label, "bool", get=lambda: getattr(settings, key), change=flip)


def sensitivity_row(ctx):
    s = ctx.settings

    def change(d):
        s.blink_sensitivity = max(0, min(2, s.blink_sensitivity + d))
        ctx.tracker.set_sensitivity(s.blink_sensitivity)
    return Row("Blink sensitivity", "num", change=change, show=lambda: SENS_NAMES[s.blink_sensitivity])


def device_row(ctx):
    def restart():
        ctx.tracker.restart(ctx.settings.camera_index)
        ctx.tracker.set_game_mode(True)
    return num_row(ctx.settings, "Camera device", "camera_index", 0, 9, 1, "%d", after=restart)


class SettingsScreen(Screen):
    music = "settings"

    def __init__(self, ctx):
        super().__init__(ctx)
        c, s = ctx, ctx.settings
        from .setup import SetupCalibScreen, SetupCameraScreen, SetupEyesScreen

        def volume():
            c.audio.set_volume(s.volume)
            c.audio.prepare(["ui_move", "ui_ok", "stamp"])

        def offset(d):
            s.latency_offset = round(s.latency_offset + d * 0.005, 3)

        rows = [
            Row("Reminder", "head"),
            num_row(s, "Screen time before checking", "screen_minutes", 1, 180, 1, "%d min"),
            num_row(s, "Remind below", "blink_threshold", 1, 30, 1, "%d blinks/min"),
            num_row(s, "Away after no face for", "away_seconds", 10, 600, 10, "%d s"),
            num_row(s, "Later means", "snooze_minutes", 1, 60, 1, "%d min"),
            num_row(s, "Quiet after a game", "cooldown_minutes", 1, 240, 5, "%d min"),
            bool_row(s, "Quiet during fullscreen apps", "respect_dnd"),
            bool_row(s, "Monitor blinking", "monitoring"),
            Row("Camera", "head"),
            device_row(c),
            sensitivity_row(c),
            Row("Calibrate my eyes", "action", change=lambda: c.go(SetupEyesScreen(c, standalone=True)),
                show=lambda: "done" if c.tracker.detector.calibrated else "not done"),
            Row("Check the camera", "action", change=lambda: c.go(SetupCameraScreen(c, standalone=True))),
            Row("Game", "head"),
            num_row(s, "Volume", "volume", 0, 100, 10, "%d%%", scale=100.0, after=volume),
            bool_row(s, "Show where to blink", "show_guide"),
            Row("Input delay", "num", change=offset, show=lambda: "%+d ms" % round(s.latency_offset * 1000)),
            Row("Measure input delay", "action", change=lambda: c.go(SetupCalibScreen(c, standalone=True))),
            Row("System", "head"),
            Row("Start with Windows", "bool", get=winenv.is_autostart,
                change=lambda: winenv.set_autostart(not winenv.is_autostart()),
                enabled=winenv.IS_WIN, note="" if winenv.IS_WIN else "Windows only"),
            Row("Hide to tray", "action", change=c.close),
            Row("Exit Blinkythm", "action", change=c.app.quit),
        ]
        self.list = ListView(ctx, rows, (T.MARGIN, T.TOPBAR_H + 6, G.BASE_W - 2 * T.MARGIN - 6, 9 * ListView.ROW_H))
        self.buttons = [Button("Back", "Esc", ctx.go_home, "ghost")]

    @property
    def rows(self):
        return self.list.rows

    @property
    def sel(self):
        return self.list.sel

    def key(self, k):
        if k == pygame.K_ESCAPE:
            self.press(0)
            return True
        return self.list.key(k)

    def hover(self, pos):
        self.list.hover(pos)

    def click(self, pos, right=False):
        return self.list.click(pos, right) or super().click(pos, right)

    def wheel(self, dy):
        self.list.wheel(dy)

    def draw(self, s, now):
        s.fill(T.BG)
        self.topbar(s, "Settings")
        r = self.list.rect.inflate(8, 8)
        G.card(s, r)
        self.list.draw(self.g, s)
        msg, col = camera_text(self.ctx.tracker, self.ctx.sim)
        self.g.text(s, "%s  ·  Blinkythm %s" % (msg[:44], __version__), (T.MARGIN, FOOTER_Y + 4), col, "small")
        self.footer(s)
