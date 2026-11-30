"""Eye calibration file: your measured open and closed eye levels.

Measured once in setup ("keep your eyes open", then "close your eyes") and kept in
eye_calibration.json next to the settings. It is used until you calibrate again. Levels are stored
per signal source ("blink scores" from the face model, or "landmarks" without it), because the
two measure openness on different scales.
"""
import datetime
import json
import os

from .config import config_dir

FILE = "eye_calibration.json"
MIN_GAP_SHARE = 0.30          # closed must be at least 30% below open, or the two can't be told apart


def path():
    return os.path.join(config_dir(), FILE)


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        return data.get("sources", {}) if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def get(source):
    """(open, closed) for a signal source, or None if not calibrated."""
    entry = load().get(source)
    try:
        return float(entry["open"]), float(entry["closed"])
    except (TypeError, KeyError, ValueError):
        return None


def save(source, open_level, closed_level, camera_index=0):
    sources = load()
    sources[source] = {"open": round(float(open_level), 4), "closed": round(float(closed_level), 4),
                       "camera": camera_index,
                       "created": datetime.datetime.now().isoformat(timespec="seconds")}
    try:
        with open(path(), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "sources": sources}, f, indent=2)
    except OSError:
        pass


def check(open_samples, closed_samples):
    """Levels from the two recordings: (open, closed, None) or (None, None, reason it failed)."""
    if len(open_samples) < 20 or len(closed_samples) < 10:
        return None, None, "Your face was not visible long enough."
    o = sorted(open_samples)[len(open_samples) // 2]
    c = sorted(closed_samples)[len(closed_samples) // 2]
    if o <= 0 or c > o * (1 - MIN_GAP_SHARE):
        return None, None, "Open and closed eyes looked too similar. Try again in better light."
    return o, c, None
