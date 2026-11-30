"""Drawing base: everything is drawn on a 384x216 pixel screen, then scaled by a whole number to fit the window.

Text uses a bitmap font (Galmuri) on the same pixel screen, so art and text share one grid.
On high-DPI monitors only the scale changes; the picture stays the same.
UI colours live in theme.py; the few art colours below are used by the game scenes only.
"""
import math
import os
import random

import pygame

from ..audio import assets_dir
from . import theme as T

BASE_W, BASE_H = 384, 216

# art colours for the game scenes (not for UI)
INK = (27, 24, 43)
CREAM = (246, 236, 210)
LAMP = (255, 205, 96)
FOG = (168, 166, 206)
HAZE = (107, 104, 164)
WOOD = (122, 80, 48)

FONT_FILES = {
    "small": ("Galmuri9.ttf", 12),       # (file, line height)
    "body": ("Galmuri11.ttf", 16),
    "bold": ("Galmuri11-Bold.ttf", 16),
    "title": ("Galmuri14.ttf", 21),
}


def fit_scale(w, h):
    return max(1, min(w // BASE_W, h // BASE_H))


def initial_window_size(desktop_w, desktop_h, share=0.8):
    s = max(1, min(int(desktop_w * share) // BASE_W, int(desktop_h * share) // BASE_H))
    return BASE_W * s, BASE_H * s


class Presenter:
    """Scales the base screen into the window, centred, and maps window <-> base coordinates."""

    def __init__(self):
        self.scale = 1
        self.offset = (0, 0)

    def present(self, window, base):
        w, h = window.get_size()
        s = fit_scale(w, h)
        self.scale = s
        ox, oy = (w - BASE_W * s) // 2, (h - BASE_H * s) // 2
        self.offset = (ox, oy)
        window.fill(T.BG)
        window.blit(pygame.transform.scale(base, (BASE_W * s, BASE_H * s)), (ox, oy))

    def to_base(self, pos):
        x, y = pos
        return (x - self.offset[0]) // self.scale, (y - self.offset[1]) // self.scale


class Gfx:
    def __init__(self):
        root = assets_dir()
        self._font_dir = os.path.join(root, "fonts")
        self._sprite_dir = os.path.join(root, "sprites")
        self._fonts = {}
        self._sprites = {}

    # ------------------------------------------------------------------ text
    def font(self, name):
        if name not in self._fonts:
            fn, height = FONT_FILES[name]
            try:
                self._fonts[name] = pygame.font.Font(os.path.join(self._font_dir, fn), 12)
            except (OSError, pygame.error):
                self._fonts[name] = pygame.font.Font(None, height)
        return self._fonts[name]

    def render(self, text, color, font="body", scale=1):
        img = self.font(font).render(text, False, color)
        return pygame.transform.scale_by(img, scale) if scale > 1 else img

    def text(self, surf, text, pos, color=T.TEXT, font="body", anchor="topleft", shadow=None, scale=1):
        img = self.render(text, color, font, scale)
        r = img.get_rect(**{anchor: (round(pos[0]), round(pos[1]))})
        if shadow is not None:
            surf.blit(self.render(text, shadow, font, scale), r.move(0, scale))
        surf.blit(img, r)
        return r

    def width(self, text, font="body"):
        return self.font(font).size(text)[0]

    def wrap(self, text, width, font="small"):
        """Break at spaces; break inside a word only when the word alone is too long."""
        lines, cur = [], ""
        for word in text.split(" "):
            cand = word if not cur else cur + " " + word
            if self.width(cand, font) <= width:
                cur = cand
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:
                if self.width(cur + ch, font) > width and cur:
                    lines.append(cur)
                    cur = ""
                cur += ch
        if cur:
            lines.append(cur)
        return lines

    def paragraph(self, surf, text, pos, width, color=T.MUTED, font="small", line=12):
        x, y = pos
        for part in self.wrap(text, width, font):
            self.text(surf, part, (x, y), color, font)
            y += line
        return y

    # ------------------------------------------------------------------ sprites
    def sprite(self, name, scale=2):
        key = (name, scale)
        if key not in self._sprites:
            try:
                img = pygame.image.load(os.path.join(self._sprite_dir, name + ".png"))
                try:
                    img = img.convert_alpha()
                except pygame.error:            # no window yet; the plain image works too
                    pass
                self._sprites[key] = pygame.transform.scale_by(img, scale) if scale > 1 else img
            except (OSError, pygame.error, FileNotFoundError):
                img = pygame.Surface((8 * scale, 8 * scale), pygame.SRCALPHA)
                img.fill(T.WARN)
                self._sprites[key] = img
        return self._sprites[key]

    def blit_sprite(self, surf, name, midbottom, scale=2):
        img = self.sprite(name, scale)
        surf.blit(img, img.get_rect(midbottom=(round(midbottom[0]), round(midbottom[1]))))


# ---------------------------------------------------------------------- shapes
def card(surf, rect, fill=T.CARD, line=T.LINE, shadow=True):
    """Flat card: 1 px border with the corner pixels left out, and a 1 px shadow line below."""
    r = pygame.Rect(rect)
    if shadow:
        pygame.draw.line(surf, T.LINE, (r.left + 2, r.bottom), (r.right - 3, r.bottom))
    pygame.draw.rect(surf, line, r.inflate(0, -2))
    pygame.draw.rect(surf, line, r.inflate(-2, 0))
    pygame.draw.rect(surf, fill, r.inflate(-2, -2))
    return r


def pill(surf, rect, color):
    """Filled bar with rounded (pixel-cut) ends."""
    r = pygame.Rect(rect)
    if r.width <= 0 or r.height <= 0:
        return
    pygame.draw.rect(surf, color, r.inflate(0, -2) if r.height > 2 else r)
    if r.height > 2 and r.width > 2:
        pygame.draw.rect(surf, color, r.inflate(-2, 0))


def bar(surf, rect, frac, color=T.ACCENT, track=T.LINE):
    r = pygame.Rect(rect)
    pill(surf, r, track)
    w = round(r.width * max(0.0, min(1.0, frac)))
    if w:
        pill(surf, (r.left, r.top, w, r.height), color)


_ring_cache = {}


def ring(surf, center, radius, frac, color=T.ACCENT, track=T.LINE, width=4, start=-90.0):
    """Progress ring, drawn pixel by pixel so it stays crisp when scaled. frac 0..1, clockwise from the top.
    Rings are cached by size, colour and progress (1/240 steps)."""
    frac = max(0.0, min(1.0, frac))
    key = (radius, width, color, track, round(frac * 240), start)
    img = _ring_cache.get(key)
    if img is None:
        n = 2 * radius + 3
        img = pygame.Surface((n, n), pygame.SRCALPHA)
        c = radius + 1
        limit = key[4] / 240 * 360.0
        for y in range(-radius - 1, radius + 2):
            for x in range(-radius - 1, radius + 2):
                d = math.hypot(x, y)
                if radius - width < d <= radius:
                    a = (math.degrees(math.atan2(y, x)) - start) % 360.0
                    img.set_at((c + x, c + y), color if a < limit else track)
        if len(_ring_cache) > 600:
            _ring_cache.clear()
        _ring_cache[key] = img
    surf.blit(img, (center[0] - radius - 1, center[1] - radius - 1))


def toggle(surf, pos, on, focused=False):
    """On/off switch, 17x9, anchored at its right edge."""
    x, y = pos
    r = pygame.Rect(x - 17, y, 17, 9)
    pill(surf, r, T.ACCENT if on else T.LINE)
    knob = pygame.Rect(0, 0, 7, 7)
    knob.midleft = (r.left + 1, r.centery) if not on else (r.right - 8, r.centery)
    pill(surf, knob, T.WHITE)
    if focused:
        pygame.draw.rect(surf, T.ACCENT_DARK if on else T.MUTED, r, 1)
    return r


def arrow(surf, center, direction, color):
    """Small 3x5 arrow pointing left (-1) or right (1)."""
    x, y = center
    for i in range(3):
        xx = x + i * direction
        pygame.draw.line(surf, color, (xx, y - (2 - i)), (xx, y + (2 - i)))


def eye_icon(surf, center, closed, color=T.TEXT, pupil=T.WHITE):
    """11x7 eye. Closed is a line curving down."""
    x, y = center
    if closed:
        pygame.draw.lines(surf, color, False, [(x - 5, y), (x - 3, y + 2), (x + 3, y + 2), (x + 5, y)])
        return
    pygame.draw.polygon(surf, color, [(x - 5, y), (x - 2, y - 3), (x + 2, y - 3), (x + 5, y),
                                      (x + 2, y + 3), (x - 2, y + 3)])
    pygame.draw.rect(surf, pupil, (x - 1, y - 1, 3, 3))


def music_note(surf, pos, color):
    x, y = pos
    pygame.draw.rect(surf, color, (x, y + 4, 3, 2))
    pygame.draw.line(surf, color, (x + 2, y), (x + 2, y + 4))
    pygame.draw.line(surf, color, (x + 3, y), (x + 4, y + 1))


def alpha_fill(surf, rect, color, alpha):
    s = pygame.Surface(pygame.Rect(rect).size, pygame.SRCALPHA)
    s.fill((*color, alpha))
    surf.blit(s, pygame.Rect(rect).topleft)


def ripple(surf, center, age, color=T.WHITE, life=0.35, size=14):
    """Expanding ring that fades: shown when a blink is detected."""
    if not 0 <= age < life:
        return
    k = age / life
    r = max(2, round(4 + size * ease_out(k)))
    s = pygame.Surface((2 * r + 2, 2 * r + 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*color, round(220 * (1 - k))), (r + 1, r + 1), r, 1)
    surf.blit(s, (center[0] - r - 1, center[1] - r - 1))


# ---------------------------------------------------------------------- motion
def ease_out_back(t):
    t = max(0.0, min(1.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def beat_pulse(beat):
    """Drops quickly from 1 to 0 after each beat. Used for small hops on the beat."""
    if beat < 0:
        return 0.0
    return math.exp(-(beat % 1.0) * 6)


def stars(seed, area, n):
    """Fixed star positions. The same seed gives the same sky."""
    rnd = random.Random(seed)
    x0, y0, w, h = area
    return [(x0 + rnd.randrange(w), y0 + rnd.randrange(h), rnd.random()) for _ in range(n)]


def draw_stars(surf, pts, t, color=FOG, dim=HAZE):
    for x, y, ph in pts:
        on = math.sin(t * 1.3 + ph * 6.28) > -0.3
        surf.set_at((x, y), color if on else dim)
