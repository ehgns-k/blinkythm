"""Charts and instructions for the three minigames. Drawing is in game/scenes.py, judging in rhythm.py.

All three are call and response: a call of two or more sounds, then your answer after the call ends.
Each game has one rule that tells you where to answer.
- Lighthouse (Echo): the lighthouse plays a rhythm over one bar; blink the same rhythm in the next bar.
- Owl Choir (Next in line): two owls hoot a rising pair; keep the same gap and hoot the third note.
- Blink Studio (Fill the gaps): a bar of drums with bells where the model poses; in the next bar the
  drums play again without the bells, and you take a photo where each bell was.
"""
from dataclasses import dataclass, field
from typing import List

from .rhythm import Cue, Note


def song_bpm(role, default):
    """Measured tempo of the song for a game (assets/music/music.json), so the chart sits on its beat."""
    from .audio import music_manifest
    return float(music_manifest().get(role, {}).get("bpm", default))

COUNT_IN = 4        # beats counted before the first bar
TAIL = 2            # beats after the last bar
PAGE_BEATS = 8      # beats shown on one page of the guide strip


@dataclass
class Stage:
    key: str
    title: str
    style: str                 # the rule in two or three words, for the game list
    bpm: float
    song: str                  # music role in assets/music/music.json
    hit_sound: str             # sound for a good hit
    howto: List[str]
    sections: List[str]
    rule: str = ""             # one sentence shown before the game starts
    cues: List[Cue] = field(default_factory=list)
    notes: List[Note] = field(default_factory=list)
    turns: List[tuple] = field(default_factory=list)   # (start beat, end beat) of each answer
    length: float = 0.0        # beat where the backing stops (first bar line after the last note)

    @property
    def beat_sec(self):
        return 60.0 / self.bpm

    @property
    def total_beats(self):
        return self.length + TAIL

    @property
    def seconds(self):
        return self.total_beats * self.beat_sec

    def section_at(self, beat):
        """Name of the section of the next note from the given beat."""
        for n in self.notes:
            if n.beat >= beat - 0.5:
                return self.sections[n.section]
        return self.sections[-1]

    def your_turn(self, beat):
        """True while the player is answering (between the end of a call and the end of its answer)."""
        return any(a <= beat < b for a, b in self.turns)

    def finish(self):
        self.cues.sort(key=lambda c: c.beat)
        self.notes.sort(key=lambda n: n.beat)
        for i, n in enumerate(self.notes):
            n.idx = i
        last = max([n.beat for n in self.notes] + [c.beat for c in self.cues])
        bars = int((last - COUNT_IN) // 4) + 1
        self.length = COUNT_IN + bars * 4
        return self


# --------------------------------------------------------------------- Lighthouse
# Each pattern is one bar; each note is (beat in bar, "lo" or "hi"). The lighthouse plays it, you
# answer the same rhythm in the next bar, and then the same pattern comes once more before a new one.
# Hearing it twice is what makes it feel like a groove rather than a memory test. The last note of a
# call is the high horn, so you hear where the call ends.
LIGHTHOUSE_PATTERNS = [
    (0, [(0, "lo"), (1, "lo"), (2, "hi")]),
    (1, [(0, "lo"), (1, "lo"), (3, "hi")]),
    (2, [(0, "lo"), (1.5, "lo"), (3, "hi")]),
    (3, [(0, "lo"), (1, "lo"), (2, "lo"), (3, "hi")]),
]
REPEAT = 2          # every pattern is called and answered this many times in a row
LIGHTHOUSE_ROUNDS = [p for p in LIGHTHOUSE_PATTERNS for _ in range(REPEAT)]
HORN = {"lo": "horn", "hi": "horn_hi"}
SHIP = {"lo": "ship_bell", "hi": "ship_bell_hi"}


def build_lighthouse():
    st = Stage(
        key="lighthouse", title="Lighthouse", style="Echo the call", bpm=song_bpm("stage_lighthouse", 120),
        song="stage_lighthouse", hit_sound="ship_bell",
        rule="Listen to the lighthouse for one bar, then blink the same rhythm in the next bar.",
        howto=[
            "The lighthouse sends a rhythm over one bar: low horns, then a high horn to end it.",
            "In the next bar, blink the same rhythm to answer with your ship's lamp.",
            "Each rhythm comes twice in a row, so the second time you already know it.",
        ],
        sections=["On the beat", "With a gap", "Off the beat", "Four in a row"],
    )
    for r, (sec, call) in enumerate(LIGHTHOUSE_ROUNDS):
        start = COUNT_IN + 8 * r
        for p, pitch in call:
            st.cues.append(Cue(start + p, HORN[pitch], "lighthouse", pitch=pitch))
            st.notes.append(Note(0, start + 4 + p, sec, reveal=start + p, actor="ship", sound=SHIP[pitch]))
        st.turns.append((start + 4, start + 8))
    return st.finish()


# --------------------------------------------------------------------- Owl Choir
# (section, bar counted from COUNT_IN, gap). Owls hoot on the bar line and one gap later; you hoot one
# more gap later. Every phrase starts on a bar line and each one comes at least twice in a row, so the
# choir sings a steady line. The three notes rise (C, E, G), so the third one is easy to expect. The
# last phrase lands your note on the final downbeat.
OWL_PHRASES = [
    (0, 0, 1), (0, 1, 1), (0, 2, 1), (0, 3, 1),
    (1, 4, 2), (1, 6, 2),
    (2, 8, 1.5), (2, 9, 1.5), (2, 10, 1.5), (2, 11, 1.5),
    (3, 12, 1), (3, 13, 1), (3, 14, 2),
]


def build_owls():
    st = Stage(
        key="owls", title="Owl Choir", style="Next in line", bpm=song_bpm("stage_owls", 115),
        song="stage_owls", hit_sound="hoot_me",
        rule="Two owls hoot a rising pair. Keep the same gap and blink the third note.",
        howto=[
            "Three owls sing a rising chord, one note each. You are the green owl on the right.",
            "Keep the gap between the first two hoots and blink after the same gap.",
            "The gap is 1, 1 1/2 or 2 beats. Each new pair starts on the first beat of a bar.",
        ],
        sections=["1-beat gap", "2-beat gap", "1 1/2-beat gap", "Mixed"],
    )
    for sec, bar, d in OWL_PHRASES:
        b0 = COUNT_IN + 4 * bar
        st.cues.append(Cue(b0, "hoot_a", "owl_a"))
        st.cues.append(Cue(b0 + d, "hoot_b", "owl_b"))
        st.notes.append(Note(0, b0 + 2 * d, sec, reveal=b0 + d, actor="owl_me", sound="hoot_me"))
        st.turns.append((b0 + d + 0.01, b0 + 2 * d + 0.5))
    return st.finish()


# --------------------------------------------------------------------- Blink Studio
# (section, call). The call is one bar of "d" (drum) and "P" (pose and bell) at beat positions.
# The next bar plays the drums again without the bells; you take a photo at each P. Like the
# lighthouse, every pattern is played twice before the next one.
PHOTO_PATTERNS = [
    (0, [(0, "d"), (1, "d"), (2, "d"), (3, "P")]),
    (1, [(0, "d"), (1, "P"), (2, "d"), (3, "P")]),
    (2, [(0, "d"), (1, "d"), (1.5, "P"), (2, "d"), (3, "d")]),
    (3, [(0, "P"), (1, "d"), (2, "P"), (3, "P")]),
]
PHOTO_ROUNDS = [p for p in PHOTO_PATTERNS for _ in range(REPEAT)]


def build_photo():
    st = Stage(
        key="photo", title="Blink Studio", style="Fill the gaps", bpm=song_bpm("stage_photo", 130),
        song="stage_photo", hit_sound="shutter",
        rule="The model poses on each bell. Next bar the drums repeat without bells: blink where the bells were.",
        howto=[
            "A bar of drums plays, and the model strikes a pose with a bell on some beats.",
            "In the next bar the drums play again, but the bells are missing. Blink to take a photo in each gap.",
            "Some poses land between beats. Fill the gap exactly where you heard the bell.",
        ],
        sections=["One pose", "Two poses", "Between beats", "Three poses"],
    )
    for r, (sec, call) in enumerate(PHOTO_ROUNDS):
        start = COUNT_IN + 8 * r
        actor = "customer_%d" % (r // REPEAT % 3 + 1)      # the same model for both rounds of a pattern
        for p, kind in call:
            if kind == "d":
                st.cues.append(Cue(start + p, "drum", "drum"))
                st.cues.append(Cue(start + 4 + p, "drum", "drum"))
            else:
                st.cues.append(Cue(start + p, "desk_bell", actor))
                st.notes.append(Note(0, start + 4 + p, sec, reveal=start + p, actor=actor, sound="shutter"))
        st.turns.append((start + 4, start + 8))
    return st.finish()


BUILDERS = {"lighthouse": build_lighthouse, "owls": build_owls, "photo": build_photo}
ORDER = ["lighthouse", "owls", "photo"]
MEDLEY = "medley"


def make_stage(key):
    return BUILDERS[key]()


def next_stage(last):
    """Game the home screen suggests: the one after the last game played."""
    if last in ORDER:
        return ORDER[(ORDER.index(last) + 1) % len(ORDER)]
    return ORDER[0]
