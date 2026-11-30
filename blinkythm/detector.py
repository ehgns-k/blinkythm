"""Finds blinks in an eye-openness (EAR) time series. Pure logic, no camera or UI."""
from collections import deque

import numpy as np

DEFAULT_OPEN_EAR = 0.28
CLOSE_RATIO = 0.72      # below 72% of normal openness = closing (Normal sensitivity)
SENSITIVITY = {0: 0.62, 1: 0.72, 2: 0.78}     # Low, Normal, High: close ratio (no calibration)
# With a calibration (your measured open and closed levels), closing starts this far from closed to open.
CAL_SENSITIVITY = {0: 0.35, 1: 0.50, 2: 0.62}
OPEN_RATIO = 0.85       # above 85% = open again
CONFIRM_FRAMES = 1      # frames below the threshold needed to accept a blink (fast blinks can be a single frame)
MIN_OPEN_GAP = 0.08     # minimum gap after the previous blink (s), filters flutter
MIN_BLINK = 0.04
MAX_BLINK = 0.80        # longer closures count as resting the eyes, not blinks
BASELINE_WINDOW = 20.0  # seconds of signal used to learn the open-eye level
BASELINE_PCT = 60       # percentile of all frames: blinks are under 10% of the time, so this is "open as usual"
LEARN_TIME = 1.5        # seconds of signal before blinks are counted (after start or a reset)
STUCK_CLOSED = 2.0      # "closed" for longer than this means the open level is wrong: learn it again
HISTORY = 5.0           # seconds of signal kept for the camera check screen


class BlinkDetector:
    """Call feed(t, ear) every frame. ear=None means no face.

    on_close(onset_t)           : called as soon as a closing is confirmed (game input).
                                  onset_t is interpolated between frames at the threshold crossing.
    on_blink(onset_t, duration) : called after the eye opens again (statistics). Too short or long is skipped.
    """

    def __init__(self, on_close=None, on_blink=None, open_level=DEFAULT_OPEN_EAR):
        self.on_close = on_close
        self.on_blink = on_blink
        self.closed = False
        self.close_ratio = CLOSE_RATIO
        self.sensitivity = 1
        self.baseline = open_level
        self.levels = None               # (open, closed) from an eye calibration; None = learn on the fly
        self.history = deque()           # (t, openness / baseline) for display
        self.marks = deque()             # onset times of detected closings, for display
        self.count = 0                   # closings detected so far
        self._samples = deque()          # (t, ear) every frame with a face
        self._learn_from = None          # time learning started; None = not learning
        self._since_base = 0
        self._below = 0
        self._cand_onset = None
        self._armed = True
        self._onset = None
        self._last_reopen = -1e9
        self._prev = None
        self.ear = None

    def set_sensitivity(self, level):
        self.sensitivity = level
        self.close_ratio = SENSITIVITY.get(level, CLOSE_RATIO)

    def set_levels(self, open_level, closed_level):
        """Use measured open and closed levels (from the eye calibration). Nothing is learned after this."""
        self.levels = (float(open_level), float(closed_level))
        self.baseline = float(open_level)
        self.closed = False
        self._below = 0

    def clear_levels(self):
        self.levels = None
        self.reset_baseline()

    @property
    def calibrated(self):
        return self.levels is not None

    @property
    def threshold_share(self):
        """Where closing starts, as a share of the way from closed (0) to open (1)."""
        if self.levels:
            return CAL_SENSITIVITY.get(self.sensitivity, 0.5)
        return self.close_ratio

    def norm(self, ear):
        """Eye openness on a 0 (closed) .. 1 (open as usual) scale, for display."""
        if self.levels:
            o, c = self.levels
            return (ear - c) / max(o - c, 1e-6)
        return ear / max(self.baseline, 1e-6)

    def reset_baseline(self, open_level=None):
        """Forget the learned open level and learn it again from the next frames."""
        if open_level is not None:
            self.baseline = open_level
        self._samples.clear()
        self._learn_from = None
        self.closed = False
        self._below = 0

    @property
    def learning(self):
        if self.levels:
            return False
        return self._learn_from is None or (self._samples and self._samples[-1][0] - self._learn_from < LEARN_TIME)

    @property
    def close_thr(self):
        if self.levels:
            o, c = self.levels
            return c + self.threshold_share * (o - c)
        return self.baseline * self.close_ratio

    @property
    def open_thr(self):
        if self.levels:
            o, c = self.levels
            f = self.threshold_share
            return c + (f + 0.5 * (1 - f)) * (o - c)      # halfway between the threshold and open
        return self.baseline * OPEN_RATIO

    def _learn(self, t, ear):
        """Every frame counts: the open level is a percentile of all recent frames, so small or
        narrow eyes are learned as they are instead of being taken for closed."""
        if self._learn_from is None:
            self._learn_from = t
        self._samples.append((t, ear))
        while self._samples and t - self._samples[0][0] > BASELINE_WINDOW:
            self._samples.popleft()
        self._since_base += 1
        if self.learning or self._since_base >= 10:
            self._since_base = 0
            vals = np.fromiter((e for _, e in self._samples), float)
            self.baseline = max(1e-3, float(np.percentile(vals, BASELINE_PCT)))

    def _remember(self, t, ear):
        self.history.append((t, None if ear is None else self.norm(ear)))
        while self.history and t - self.history[0][0] > HISTORY:
            self.history.popleft()
        while self.marks and t - self.marks[0] > HISTORY:
            self.marks.popleft()

    def feed(self, t, ear):
        self.ear = ear
        self._remember(t, ear)
        if ear is None:
            # face lost: drop the blink in progress
            self._below = 0
            self._cand_onset = None
            self._prev = None
            self.closed = False
            self._armed = True
            return
        if not self.levels:
            self._learn(t, ear)
        if self.learning:
            self._prev = (t, ear)
            return
        thr = self.close_thr
        if not self.closed:
            if ear >= thr:
                self._below = 0
                self._cand_onset = None
                self._armed = True
            elif self._armed:
                self._below += 1
                if self._below == 1:
                    if self._prev is not None and self._prev[1] > ear:
                        pt, pe = self._prev
                        frac = (pe - thr) / (pe - ear) if pe > thr else 0.0
                        self._cand_onset = pt + max(0.0, min(1.0, frac)) * (t - pt)
                    else:
                        self._cand_onset = t
                if self._below >= CONFIRM_FRAMES:
                    if self._cand_onset - self._last_reopen < MIN_OPEN_GAP:
                        self._armed = False      # treat as flutter and drop it
                        self._below = 0
                    else:
                        self.closed = True
                        self._onset = self._cand_onset
                        self.count += 1
                        self.marks.append(self._onset)
                        if self.on_close:
                            self.on_close(self._onset)
        else:
            if not self.levels and t - self._onset > STUCK_CLOSED:
                # closed far too long while the face is visible: the open level must be wrong
                vals = np.fromiter((e for _, e in self._samples), float)
                self.baseline = max(1e-3, float(np.percentile(vals, BASELINE_PCT)))
                if ear >= self.close_thr:
                    self.closed = False
                    self._below = 0
                    self._last_reopen = t
            elif ear > self.open_thr:
                dur = t - self._onset
                self.closed = False
                self._below = 0
                self._last_reopen = t
                if MIN_BLINK <= dur <= MAX_BLINK and self.on_blink:
                    self.on_blink(self._onset, dur)
        self._prev = (t, ear)
