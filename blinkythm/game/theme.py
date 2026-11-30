"""UI theme: a calm, light look with one accent colour.

Green means "your eyes are fine" and is the only accent. Amber appears only when the eyes need a
break. Everything else is a neutral. The game scenes keep their own art colours (see scenes.py).
"""

BG = (240, 245, 242)            # page background
CARD = (255, 255, 255)          # cards and bars
LINE = (212, 222, 217)          # borders, tracks, separators
TEXT = (36, 52, 47)             # main text
MUTED = (116, 134, 127)         # secondary text
FAINT = (172, 187, 181)         # hints, inactive marks
ACCENT = (44, 158, 116)         # healthy green: primary actions, progress, good timing
ACCENT_DARK = (24, 108, 78)     # pressed / focused primary, text on soft accent
ACCENT_SOFT = (221, 241, 232)   # selected rows, soft fills
WARN = (212, 138, 46)           # eyes need a break
WHITE = (255, 255, 255)

GRADE = {"perfect": ACCENT, "good": (118, 196, 164), "ok": FAINT, "miss": MUTED}

# spacing on the 384x216 pixel screen
MARGIN = 12
GAP = 8
TOPBAR_H = 20
