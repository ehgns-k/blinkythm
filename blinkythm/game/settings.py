"""Settings, in five tabs: Calibration, Reminders, Camera, Game, System.

Tab and Shift+Tab (or a click) change the tab; Up and Down pick a row; Left and Right change a value.
The mouse wheel only scrolls."""
import datetime

import pygame

from .. import __version__, winenv
from . import gfx as G
from . import theme as T
from .screen import Screen, FOOTER_Y
from .widgets import Button, ListView, Row

SENS_NAMES = ["Low", "Normal", "High"]
TABS = [("calibration", "Calibration"), ("reminders", "Reminders"), ("camera", "Camera"),
        ("game", "Game"), ("system", "System")]
TAB_Y, TAB_H = 23, 15
CONTENT_TOP = TAB_Y + TAB_H + 7
QUIT_TOAST = "Press Enter again to quit Blinkythm"
HINTS = {
    "calibration": "Both are saved on this computer and kept until you run them again.",
    "reminders": "When Blinkythm suggests an eye break. Time counts only while your face is in view.",
    "camera": "Raise the sensitivity if blinks are missed. Lower it if blinks are counted that you did not make.",
    "game": "Calibration > Rhythm timing sets the input delay. Fine-tune it here if hits feel early or late.",
    "system": "Closing the window keeps Blinkythm in the tray. Quit stops it until you start it again.",
}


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


def eyes_detail(ctx):
    """When the eyes were calibrated, from the calibration file."""
    from .. import eyecal
    entry = eyecal.load().get(ctx.tracker.source) if ctx.tracker.source else None
    if not entry:
        entries = list(eyecal.load().values())
        entry = entries[0] if entries else None
    try:
        day = datetime.datetime.fromisoformat(entry["created"]).strftime("%b %d").replace(" 0", " ")
        return "Measured %s" % day
    except (TypeError, KeyError, ValueError):
        return ""


class CalibrationCards:
    """The Calibration tab: one card per calibration with its state and a button."""

    def __init__(self, ctx, rect):
        self.ctx = ctx
        self.rect = pygame.Rect(rect)
        self.sel = 0
        self.cards = []

    def items(self):
        c = self.ctx
        eyes, timing = c.eyes_calibrated(), c.timing_calibrated()
        off = round(c.settings.latency_offset * 1000)
        return [
            dict(title="Your eyes", done=eyes, state="Calibrated" if eyes else "Not calibrated",
                 detail=eyes_detail(c) if eyes else "Needed so your blinks are read correctly.",
                 what="Keep your eyes open, then closed, then blink 5 times.",
                 button="Calibrate eyes" if not eyes else "Calibrate again", action=c.calibrate_eyes),
            dict(title="Rhythm timing", done=timing, state=("%+d ms" % off) if timing else "Not measured",
                 detail="Input delay used in the games" if timing else "Needed so the games judge you fairly.",
                 what="Blink on the beat of a short loop until the number settles.",
                 button="Calibrate timing" if not timing else "Calibrate again", action=c.calibrate_timing),
        ]

    def key(self, k):
        if k in (pygame.K_LEFT, pygame.K_UP, pygame.K_RIGHT, pygame.K_DOWN):
            self.sel = 1 - self.sel
            self.ctx.sound("ui_move")
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.ctx.sound("ui_ok")
            self.items()[self.sel]["action"]()
            return True
        return False

    def hover(self, pos):
        for i, r in enumerate(self.cards):
            if r.collidepoint(pos):
                self.sel = i

    def click(self, pos, right=False):
        for i, r in enumerate(self.cards):
            if r.collidepoint(pos):
                self.sel = i
                return self.key(pygame.K_RETURN)
        return False

    def wheel(self, dy):
        pass

    def draw(self, gfx, s):
        gap = 8
        w = (self.rect.width - gap) // 2
        self.cards = []
        for i, it in enumerate(self.items()):
            r = pygame.Rect(self.rect.left + i * (w + gap), self.rect.top, w, self.rect.height)
            self.cards.append(r)
            focused = i == self.sel
            G.card(s, r, T.CARD, T.ACCENT if focused else T.LINE)
            x = r.left + 10
            gfx.text(s, it["title"], (x, r.top + 8), T.TEXT, "bold")
            col = T.ACCENT_DARK if it["done"] else T.WARN
            dot = (x + 3, r.top + 32)
            if it["done"]:
                pygame.draw.lines(s, col, False, [(dot[0] - 3, dot[1]), (dot[0] - 1, dot[1] + 2), (dot[0] + 3, dot[1] - 2)])
            else:
                pygame.draw.circle(s, col, dot, 3)
            gfx.text(s, it["state"], (x + 11, r.top + 26), col, "bold")
            y = gfx.paragraph(s, it["detail"], (x, r.top + 46), r.width - 20, T.MUTED)
            gfx.paragraph(s, it["what"], (x, y + 4), r.width - 20, T.FAINT)
            b = Button(it["button"], "Enter" if focused else "", it["action"], "primary" if focused else "secondary")
            b.draw(gfx, s, pygame.Rect(x, r.bottom - 26, r.width - 20, 18), focused)


class SettingsScreen(Screen):
    music = "settings"

    def __init__(self, ctx, tab=None):
        super().__init__(ctx)
        c, s = ctx, ctx.settings

        def volume():
            c.audio.set_volume(s.volume)
            c.audio.prepare(["ui_move", "ui_ok", "stamp"])

        def offset(d):
            s.latency_offset = round(s.latency_offset + d * 0.005, 3)

        def quit_app():
            if c.confirm_twice(QUIT_TOAST):
                c.quit_app()

        area = (T.MARGIN, CONTENT_TOP, G.BASE_W - 2 * T.MARGIN - 6, FOOTER_Y - CONTENT_TOP - 8)
        lists = {
            "reminders": [
                num_row(s, "Screen time before checking", "screen_minutes", 1, 180, 1, "%d min"),
                num_row(s, "Remind me below", "blink_threshold", 1, 30, 1, "%d blinks/min"),
                num_row(s, "Away after no face for", "away_seconds", 10, 600, 10, "%d s"),
                num_row(s, "\"Later\" waits", "snooze_minutes", 1, 60, 1, "%d min"),
                num_row(s, "Quiet after a game", "cooldown_minutes", 1, 240, 5, "%d min"),
                bool_row(s, "Quiet during fullscreen apps", "respect_dnd"),
                bool_row(s, "Monitor blinking", "monitoring"),
            ],
            "camera": [
                device_row(c),
                Row("Check the camera", "action", change=lambda: c.go(_setup().SetupCameraScreen(c, standalone=True))),
                sensitivity_row(c),
            ],
            "game": [
                num_row(s, "Volume", "volume", 0, 100, 10, "%d%%", scale=100.0, after=volume),
                bool_row(s, "Show where to blink", "show_guide"),
                Row("Input delay (fine-tune)", "num", change=offset,
                    show=lambda: "%+d ms" % round(s.latency_offset * 1000)),
            ],
            "system": [
                Row("Start with Windows", "bool", get=winenv.is_autostart,
                    change=lambda: winenv.set_autostart(not winenv.is_autostart()),
                    enabled=winenv.IS_WIN, note="" if winenv.IS_WIN else "Windows only"),
                Row("Hide to the tray", "action", change=c.close),
                Row("Quit Blinkythm", "action", change=quit_app),
            ],
        }
        self.pages = {k: ListView(ctx, rows, area) for k, rows in lists.items()}
        self.pages["calibration"] = CalibrationCards(ctx, (T.MARGIN, CONTENT_TOP, G.BASE_W - 2 * T.MARGIN, 124))
        keys = [k for k, _ in TABS]
        self.tab = tab if tab in keys else ("calibration" if ctx.missing_calibration() else "reminders")
        self.tab_rects = []
        self.buttons = [Button("Back", "Esc", ctx.go_home, "ghost")]

    @property
    def page(self):
        return self.pages[self.tab]

    # the rows of the current list (tests and keyboard)
    @property
    def rows(self):
        return getattr(self.page, "rows", [])

    @property
    def sel(self):
        return self.page.sel

    def set_tab(self, key):
        if key != self.tab:
            self.tab = key
            self.ctx.sound("ui_move")

    def key(self, k):
        keys = [t for t, _ in TABS]
        if k == pygame.K_ESCAPE:
            self.press(0)
            return True
        if k == pygame.K_TAB:
            d = -1 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 1
            self.set_tab(keys[(keys.index(self.tab) + d) % len(keys)])
            return True
        if pygame.K_1 <= k <= pygame.K_5:
            self.set_tab(keys[k - pygame.K_1])
            return True
        return self.page.key(k)

    def hover(self, pos):
        self.page.hover(pos)
        super().hover(pos)

    def click(self, pos, right=False):
        for key, r in self.tab_rects:
            if r.collidepoint(pos):
                self.set_tab(key)
                return True
        return self.page.click(pos, right) or super().click(pos, right)

    def wheel(self, dy):
        self.page.wheel(dy)

    def draw_tabs(self, s):
        self.tab_rects = []
        x = T.MARGIN
        pygame.draw.line(s, T.LINE, (0, TAB_Y + TAB_H), (G.BASE_W, TAB_Y + TAB_H))
        missing = self.ctx.missing_calibration()
        for i, (key, label) in enumerate(TABS):
            w = self.g.width(label, "small") + 14
            r = pygame.Rect(x, TAB_Y, w, TAB_H)
            self.tab_rects.append((key, r))
            on = key == self.tab
            if on:
                pygame.draw.rect(s, T.CARD, r)
                pygame.draw.line(s, T.LINE, r.topleft, r.bottomleft)
                pygame.draw.line(s, T.LINE, r.topright, r.bottomright)
                pygame.draw.line(s, T.LINE, r.topleft, r.topright)
                pygame.draw.line(s, T.ACCENT, (r.left + 1, r.top + 1), (r.right - 1, r.top + 1))
                pygame.draw.line(s, T.CARD, (r.left + 1, r.bottom), (r.right - 1, r.bottom))
            self.g.text(s, label, (r.centerx, r.top + 2), T.TEXT if on else T.MUTED, "small", "midtop")
            if key == "calibration" and missing:
                pygame.draw.circle(s, T.WARN, (r.right - 4, r.top + 4), 2)
            x += w + 2

    def draw(self, s, now):
        s.fill(T.BG)
        self.topbar(s, "Settings")
        self.draw_tabs(s)
        if isinstance(self.page, ListView):
            r = self.page.rect
            h = min(r.height, len(self.page.rows) * ListView.ROW_H)
            bottom = G.card(s, pygame.Rect(r.left, r.top, r.width, h).inflate(8, 8)).bottom
        else:
            bottom = self.page.rect.bottom
        self.page.draw(self.g, s)
        self.g.paragraph(s, HINTS[self.tab], (T.MARGIN, bottom + 8), G.BASE_W - 2 * T.MARGIN, T.FAINT)
        msg, col = camera_text(self.ctx.tracker, self.ctx.sim)
        self.g.text(s, "%s  ·  v%s  ·  Tab: next page" % (msg[:40], __version__), (T.MARGIN, FOOTER_Y + 4), col, "small")
        self.footer(s)


def _setup():
    from . import setup
    return setup
