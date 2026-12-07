import os, random, sys, statistics
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blinkythm.detector import BlinkDetector
from blinkythm.monitor import UsageMonitor
from blinkythm.config import Settings
from blinkythm import rhythm as R
from blinkythm import stages as S
from blinkythm import audio as A


def synth_ear(blink_starts, fps, dur, open_ear=0.30, closed=0.10, blink_len=0.15, noise=0.008, seed=1):
    """EAR series for the given true blink starts. Trapezoid: 40 ms closing, 80 ms opening."""
    rnd = random.Random(seed)
    out = []
    n = int(dur * fps)
    for i in range(n):
        t = i / fps
        e = open_ear
        for s in blink_starts:
            x = t - s
            if 0 <= x < 0.04:
                e = open_ear - (open_ear - closed) * x / 0.04
            elif 0.04 <= x < 0.04 + blink_len:
                e = closed
            elif 0.04 + blink_len <= x < 0.04 + blink_len + 0.08:
                e = closed + (open_ear - closed) * (x - 0.04 - blink_len) / 0.08
        out.append((t, e + rnd.gauss(0, noise)))
    return out


def run_detector(series, cam_lag=0.0):
    closes, blinks = [], []
    d = BlinkDetector(lambda o: closes.append(o), lambda o, du: blinks.append((o, du)))
    for t, e in series:
        d.feed(t + cam_lag, e)
    return closes, blinks


def test_detector_accuracy_30fps():
    starts = [2 + 1.7 * k for k in range(15)]
    closes, blinks = run_detector(synth_ear(starts, 30, 32))
    assert len(closes) == 15 and len(blinks) == 15, (len(closes), len(blinks))
    errs = [c - s for c, s in zip(closes, starts)]
    # the 72% threshold is crossed about 40ms*(0.28/0.20), roughly 11 ms after the blink starts
    assert all(-0.01 < e < 0.06 for e in errs), errs
    assert statistics.pstdev(errs) < 0.012


def test_detector_15fps_and_noise_flutter():
    starts = [2 + 2.0 * k for k in range(10)]
    closes, _ = run_detector(synth_ear(starts, 15, 24))
    assert len(closes) == 10
    # small noise dips are ignored
    ser = synth_ear([], 30, 10)
    ser = [(t, 0.24 if i == 100 else e) for i, (t, e) in enumerate(ser)]
    closes, _ = run_detector(ser)
    assert closes == []



def test_detector_learns_small_eyes():
    """Small or narrow eyes must not count as closed: the open level is learned from the person's own eyes."""
    from blinkythm.detector import BlinkDetector as BD
    starts = [3 + 1.7 * k for k in range(30)]
    for open_level, closed in ((0.95, 0.15), (0.55, 0.12), (0.40, 0.10)):
        c = []
        d = BD(lambda o: c.append(o))
        d.reset_baseline(0.95)                          # starts assuming wide-open eyes
        for t, e in synth_ear(starts, 30, 56, open_ear=open_level, closed=closed, noise=0.02, seed=3):
            d.feed(t, e)
        assert len(c) == 30, (open_level, len(c))
        assert abs(d.baseline - open_level) < 0.05 and not d.closed
    # if the open level is ever wrong (eyes stay "closed"), it is learned again within a few seconds
    d = BD()
    for i in range(30 * 20):
        d.feed(i / 30, 0.95)
    for i in range(30 * 20, 30 * 45):                   # eyes now narrower for good, e.g. tired or squinting
        d.feed(i / 30, 0.45)
    assert not d.closed and abs(d.baseline - 0.45) < 0.05

def _smoothed(fps, closed, blink_len, alpha, n=40, noise=0.008, seed=1):
    """Short, shallow blinks passed through exponential smoothing, like landmark trackers produce."""
    starts = [2 + 1.3 * k for k in range(n)]
    out, acc = [], None
    for t, e in synth_ear(starts, fps, 2 + 1.3 * n + 2, closed=closed, blink_len=blink_len, noise=noise, seed=seed):
        acc = e if acc is None else acc + alpha * (e - acc)
        out.append((t, acc))
    return out


def test_detector_fast_shallow_blinks():
    # fast blinks that only dip for one frame below the threshold must still count
    for fps, closed in ((30, 0.16), (15, 0.14)):
        closes, _ = run_detector(_smoothed(fps, closed, 0.02 if fps == 30 else 0.03, 0.5 if fps == 30 else 0.6))
        assert len(closes) >= 38, (fps, len(closes))
    # higher sensitivity catches even shallower ones
    d_closes = []
    from blinkythm.detector import BlinkDetector as BD
    d = BD(lambda o: d_closes.append(o))
    d.set_sensitivity(2)
    for t, e in _smoothed(30, 0.18, 0.02, 0.5):
        d.feed(t, e)
    assert len(d_closes) >= 38
    # an open-eye signal with ordinary noise gives no false blinks at Normal
    closes, _ = run_detector(synth_ear([], 30, 120, noise=0.01, seed=5))
    assert closes == []
    assert d.count == len(d_closes) and len(d.history) > 0


def test_long_close_not_counted_as_blink():
    closes, blinks = run_detector(synth_ear([3.0], 30, 8, blink_len=1.5))
    assert len(closes) == 1 and blinks == []


def test_face_lost_resets():
    d = BlinkDetector()
    for i in range(60):
        d.feed(i / 30, 0.3)
    d.feed(2.0, None)
    assert d.closed is False


def test_monitor_trigger():
    s = Settings(screen_minutes=1, blink_threshold=12, away_seconds=30)
    m = UsageMonitor(s)
    t = 0.0
    # visible for 70 s but only 3 blinks -> about 2.6 per minute
    for i in range(int(70 * 15)):
        t = i / 15
        m.on_frame(t, True)
        if i in (100, 500, 900):
            m.on_blink(t)
    assert m.screen_seconds(t) >= 60
    assert m.blink_rate(t) < 12
    assert m.should_prompt(t)
    assert not m.should_prompt(t, dnd=True)
    m.snooze(t, 5)
    assert not m.should_prompt(t + 100)
    # enough blinks: no prompt
    m2 = UsageMonitor(s)
    for i in range(int(70 * 15)):
        t = i / 15
        m2.on_frame(t, True)
        if i % 60 == 0:
            m2.on_blink(t)
    assert m2.blink_rate(t) > 12 and not m2.should_prompt(t)


def test_monitor_away_reset_and_insufficient_data():
    s = Settings(screen_minutes=1, blink_threshold=12, away_seconds=30)
    m = UsageMonitor(s)
    for i in range(30 * 15):
        m.on_frame(i / 15, True)
    t = 30.0
    for i in range(60 * 15):       # away for 60 s
        t += 1 / 15
        m.on_frame(t, False)
    assert m.screen_seconds(t) == 0
    m.on_frame(t + 1, True)
    assert m.blink_rate(t + 1) is None      # not enough data: no verdict
    assert not m.should_prompt(t + 1)


def make_judge(offset=0.0, slack=0.0, key="lighthouse"):
    st = S.make_stage(key)
    return R.Judge(st.notes, t0=100.0, beat_sec=st.beat_sec, offset=offset, slack=slack), st.notes


def test_judge_grades_and_signs():
    j, resp = make_judge()
    n0 = resp[0].time
    assert j.on_blink(n0 + 0.02).grade == R.PERFECT
    assert j.on_blink(resp[1].time - 0.14).grade == R.GOOD
    r = j.on_blink(resp[2].time + 0.22)
    assert r.grade == R.OK and r.dt > 0
    assert j.on_blink(resp[-1].time + 0.35) is None      # outside the window: ignored as a natural blink
    assert len(j.stray) == 1


def test_judge_offset_and_double_blink():
    j, resp = make_judge(offset=0.09)
    # 90 ms of camera delay still gives a perfect after the offset
    assert j.on_blink(resp[0].time + 0.09).grade == R.PERFECT
    # a second blink on the same note does not reach the next note's window, so it is stray
    assert j.on_blink(resp[0].time + 0.09 + 0.2) is None


def test_judge_miss_waits_for_late_event():
    j, resp = make_judge()
    n = resp[0]
    assert j.poll(n.time + 0.3) == []           # no miss before window + grace
    out = j.poll(n.time + R.WINDOWS[R.OK] + R.MISS_GRACE + 0.01)
    assert [r.grade for r in out] == [R.MISS]
    assert j.combo == 0


def test_judge_assigns_nearest_when_windows_overlap():
    # two notes 0.4 s apart: both windows cover the blink, and it goes to the nearer note
    a, b = R.Note(0, 0.0), R.Note(1, 1.0)
    j = R.Judge([a, b], t0=100.0, beat_sec=0.4)
    assert j.on_blink(b.time - 0.15).note is b
    assert j.on_blink(a.time + 0.05).note is a


def simulate(key, lag=0.130, sigma=0.045, seed=7, fps=30):
    """Simulate one game with webcam frames, device delay and human spread."""
    rnd = random.Random(seed)
    st = S.make_stage(key)
    j = R.Judge(st.notes, 0.0, st.beat_sec, offset=lag)
    human = [n.time + 0.03 + rnd.gauss(0, sigma) for n in st.notes]   # on average 30 ms after the beat
    series = synth_ear(human, fps, st.seconds + 1)
    closes, _ = run_detector(series, cam_lag=lag)
    for o in closes:
        j.on_blink(o)
    j.poll(1e9)
    return st, j.summary(len(st.sections))


def test_full_play_simulation():
    for key in S.ORDER:
        st, s = simulate(key)
        assert s["counts"][R.MISS] <= 2, (key, s)
        assert s["accuracy"] > 70, (key, s)
        assert 0.0 < s["mean_dt"] < 0.08, (key, s)
        assert all(a is not None for a in s["sections"])
        print("sim:", key, {k: s[k] for k in ("counts", "accuracy", "rank")})


def test_stage_charts():
    for key in S.ORDER:
        st = S.make_stage(key)
        assert 25 < st.seconds < 48, (key, st.seconds)
        beats = [n.beat for n in st.notes]
        assert beats == sorted(beats) and [n.idx for n in st.notes] == list(range(len(beats)))
        # two blinks closer than about 0.45 s are hard to make on purpose
        gaps = [(b - a) * st.beat_sec for a, b in zip(beats, beats[1:])]
        assert min(gaps) >= 0.45, (key, min(gaps))
        assert 110 <= st.bpm <= 135, (key, st.bpm)
        assert beats[0] >= S.COUNT_IN and beats[-1] < st.length
        assert all(c.beat < st.length for c in st.cues)
        assert all(n.reveal < n.beat for n in st.notes)
        assert (st.length - S.COUNT_IN) % 4 == 0
        assert {n.section for n in st.notes} == set(range(len(st.sections)))


def test_call_and_response_rules():
    """Every game is call then answer: a call of two or more sounds, answered only after it ends."""
    for key in S.ORDER:
        st = S.make_stage(key)
        calls = [c for c in st.cues if c.actor != "drum"]
        assert len(st.turns) == len(set(st.turns)) and st.turns
        for a, b in st.turns:
            assert not [c for c in calls if a <= c.beat < b], (key, a, b)     # nobody calls during your answer
            assert all(any(a <= n.beat < b for _ in [0]) for n in st.notes if a <= n.beat < b)
        for n in st.notes:
            assert st.your_turn(n.beat), (key, n.beat)                      # every note lies in an answer span
            assert n.sound
    lh = S.make_stage("lighthouse")
    for r, (sec, call) in enumerate(S.LIGHTHOUSE_ROUNDS):
        assert len(call) >= 2 and call[-1][1] == "hi" and all(p == "lo" for _, p in call[:-1])
        start = S.COUNT_IN + 8 * r
        notes = [n for n in lh.notes if start + 4 <= n.beat < start + 8]
        assert [n.beat - 4 - start for n in notes] == [p for p, _ in call]
        assert [n.sound for n in notes] == [S.SHIP[p] for _, p in call]
    ph = S.make_stage("photo")
    for r, (sec, call) in enumerate(S.PHOTO_ROUNDS):
        start = S.COUNT_IN + 8 * r
        assert len(call) >= 2 and any(k == "P" for _, k in call)
        drums = sorted(c.beat - start for c in ph.cues if c.actor == "drum" and start <= c.beat < start + 8)
        call_drums = [p for p, k in call if k == "d"]
        assert drums == sorted(call_drums + [p + 4 for p in call_drums])      # the drums repeat in the answer
        notes = [n.beat - start - 4 for n in ph.notes if start + 4 <= n.beat < start + 8]
        assert notes == [p for p, k in call if k == "P"]                       # photos fill the missing bells
    for rounds in (S.LIGHTHOUSE_ROUNDS, S.PHOTO_ROUNDS):                        # each pattern comes twice
        assert all(rounds[i] == rounds[i + 1] for i in range(0, len(rounds), S.REPEAT))
    owls = S.make_stage("owls")
    assert all((c.beat - S.COUNT_IN) % 4 == 0 for c in owls.cues if c.actor == "owl_a")  # phrases start on a bar
    a = sorted(c.beat for c in owls.cues if c.actor == "owl_a")
    b = sorted(c.beat for c in owls.cues if c.actor == "owl_b")
    for x, y, n in zip(a, b, owls.notes):
        assert abs((n.beat - y) - (y - x)) < 1e-9


SPRITES = ["owl_a_open", "owl_a_closed", "owl_b_open", "owl_b_closed", "owl_me_open", "owl_me_closed",
           "lighthouse_on", "lighthouse_off", "ship_on", "ship_off", "camera_open", "camera_shut",
           "customer_1", "customer_2", "customer_3", "desk_bell",
           "customer_1_pose", "customer_2_pose", "customer_3_pose"]


def test_assets_present():
    base = A.assets_dir()
    for name in SPRITES:
        assert os.path.isfile(os.path.join(base, "sprites", name + ".png")), name
    bank = A.SampleBank()
    names = {"count", "count_accent", "dull", "ui_move", "ui_ok", "stamp", "cue_close", "cue_open", "tick", "blip"}
    for key in S.ORDER:
        st = S.make_stage(key)
        names |= {st.hit_sound} | {c.sound for c in st.cues} | {n.sound for n in st.notes}
    for n in names:
        y = A.load_wav(bank.path(n))
        assert y.shape[1] == 2 and len(y) > 100 and abs(y).max() > 0.05, n
    # every music role used by the code has a file
    roles = A.music_manifest()
    used = {"home", "select", "settings", "rest", "jingle_medley", R.CAL_ROLE}
    from blinkythm.game.result import JINGLES, RESULT_MUSIC
    used |= set(JINGLES) | set(RESULT_MUSIC) | {S.make_stage(k).song for k in S.ORDER}
    for r in used:
        assert r in roles and os.path.isfile(os.path.join(A.music_dir(), roles[r]["file"])), r


def _sdl_audio():
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


def test_stage_tempo_comes_from_its_song():
    roles = A.music_manifest()
    for key in S.ORDER:
        st = S.make_stage(key)
        info = roles[st.song]
        assert st.bpm == info["bpm"]
        # the song is long enough for the whole chart after its first downbeat
        assert info["first_downbeat"] + st.seconds <= info["seconds"] + 0.01, key


def test_render_stage_track():
    _sdl_audio()
    bank = A.SampleBank()
    for key in S.ORDER:
        st = S.make_stage(key)
        buf = A.render_stage(st, bank)
        assert buf.shape[1] == 2 and len(buf) >= st.seconds * A.SR
        assert abs(buf).max() <= 0.951
        # the song is under the whole chart: no silent stretch before the final fade
        hop = A.SR // 4
        first = int(S.COUNT_IN * st.beat_sec * A.SR)       # songs may open with a sparse bar under the count-in
        rms = [float(np.sqrt((buf[i:i + hop] ** 2).mean())) for i in range(first, int(st.length * st.beat_sec * A.SR) - hop, hop)]
        assert min(rms) > 0.01, (key, min(rms))
        # the cue sounds are mixed in where they play
        song_only = A.render_stage(type(st)(**{**st.__dict__, "cues": []}), bank)
        c = st.cues[0]
        i = int(c.beat * st.beat_sec * A.SR)
        assert abs(buf[i:i + 2000] - song_only[i:i + 2000]).max() > 0.1


def test_feedback_and_combine():
    _, a = simulate("lighthouse")
    _, b = simulate("owls", sigma=0.12, seed=3)
    m = R.combine([a, b])
    assert m["total"] == a["total"] + b["total"]
    assert len(m["sections"]) == 2
    lines = R.feedback(m, ["Lighthouse", "Owl Choir"])
    assert 1 <= len(lines) <= 3
    empty = R.make_summary({g: (5 if g == R.MISS else 0) for g in R.GRADES}, 5, [], 0, 0, [0.0, 0.0])
    assert "face" in R.feedback(empty, ["A", "B"])[0]
    assert R.rank_of(90) == "Superb" and R.rank_level(10) == 3


def test_next_stage_rotation():
    assert S.next_stage("") == S.ORDER[0]
    assert S.next_stage(S.ORDER[-1]) == S.ORDER[0]
    assert S.next_stage(S.ORDER[0]) == S.ORDER[1]


def test_calibrator_running_offset():
    rnd = random.Random(3)
    t0 = 50.0
    true_lag = 0.21                    # human reaction + device delay
    c = R.Calibrator(t0)
    for k in range(2, 7):
        c.add(t0 + k * R.CAL_BEAT + true_lag + rnd.gauss(0, 0.04))
    assert not c.state()[3]            # fewer than CAL_MIN_HITS blinks: not ready yet
    for k in range(7, 14):
        c.add(t0 + k * R.CAL_BEAT + true_lag + rnd.gauss(0, 0.04))
    off, sd, n, ready = c.state()
    assert ready and abs(off - true_lag) < 0.03 and n >= R.CAL_MIN_HITS
    # one stray blink half a beat away is ignored
    c.add(t0 + 20 * R.CAL_BEAT + 0.5)
    assert abs(c.state()[0] - true_lag) < 0.03
    # early blinks fold to negative values
    assert R.fold_to_beat(t0 + 3 * R.CAL_BEAT - 0.1, t0) < 0
    # erratic blinking never becomes ready
    bad = R.Calibrator(t0)
    for k in range(20):
        bad.add(t0 + k * R.CAL_BEAT + rnd.uniform(-0.45, 0.45))
    assert not bad.state()[3]
    c.reset()
    assert c.state() == (None, None, 0, False)


def test_suggest_shift():
    j, resp = make_judge()
    for n in resp[:12]:
        j.on_blink(n.time + 0.06)
    s = j.summary(3)
    assert abs(R.suggest_offset_shift(s) - 0.06) < 1e-6
    j2, resp2 = make_judge()
    for n in resp2[:12]:
        j2.on_blink(n.time + 0.005)
    assert R.suggest_offset_shift(j2.summary()) is None


# --------------------------------------------------------------------- app and windows (drawn without a display)
def _ui():
    """All screen classes and constants in one namespace."""
    import types
    from blinkythm.game import home, select, play, result, rest, settings, setup
    return types.SimpleNamespace(
        HomeScreen=home.HomeScreen, SelectScreen=select.SelectScreen, PlayScreen=play.PlayScreen,
        InterludeScreen=play.InterludeScreen, INTERLUDE=play.INTERLUDE, ResultScreen=result.ResultScreen,
        RESULT_MUSIC=result.RESULT_MUSIC, RestScreen=rest.RestScreen, REST_SECONDS=rest.REST_SECONDS,
        SettingsScreen=settings.SettingsScreen, SetupCameraScreen=setup.SetupCameraScreen,
        SetupEyesScreen=setup.SetupEyesScreen, SetupCalibScreen=setup.SetupCalibScreen,
        SetupFinishScreen=setup.SetupFinishScreen)


def _headless_app(keep_config=False):
    import tempfile
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    if not keep_config:
        cfg = tempfile.mkdtemp()
        os.environ["XDG_CONFIG_HOME"] = cfg     # keep test settings away from the real ones
        os.environ["APPDATA"] = cfg
    from blinkythm.app import App
    app = App(sim=True, window_size=(768, 432), tray=False)
    return app


def _frames(app, n=3, dt=0.02):
    import time
    for _ in range(n):
        app.step(time.perf_counter())
        time.sleep(dt)


def _home(app):
    HomeScreen = _ui().HomeScreen
    app.settings.first_run_done = True
    app.window.show(HomeScreen(app.window))
    _frames(app)
    return app.window


def test_window_scale_fits_desktop():
    from blinkythm.game import gfx as G
    assert G.initial_window_size(1920, 1080) == (1536, 864)
    assert G.initial_window_size(3840, 2160) == (3072, 1728)       # 4K: 8x
    assert G.initial_window_size(1366, 768) == (768, 432)
    assert G.fit_scale(1000, 600) == 2 and G.fit_scale(100, 100) == 1


def test_eye_close_waits_for_closed_eyes():
    """The closed-eye measurement does not start while the eyes are still open, but starts anyway after
    CLOSE_WAIT so a weak signal cannot stall the screen."""
    import time
    SC = _ui()
    app = _headless_app()
    try:
        eyes = SC.SetupEyesScreen(app.window, standalone=True)
        app.window.go(eyes, fade=False)
        _frames(app, 2)
        eyes.open_samples = [1.0] * 30
        eyes._go("close")
        _frames(app, 10, 0.01)
        assert eyes.closed_at is None and eyes.closed_samples == []
        eyes.t_phase -= eyes.CLOSE_WAIT
        _frames(app, 1)
        assert eyes.closed_at is not None
    finally:
        app.shutdown()


def _walk_eyes(app, eyes):
    """Run the eye calibration in test mode: open, closed (Space held), five blinks."""
    import pygame
    import time
    assert eyes.phase == "intro" and app.window.busy
    eyes.key(pygame.K_RETURN)
    assert eyes.phase == "open"
    eyes.open_time = 0.7                              # skip the first moment, which is not recorded
    _frames(app, 30, 0.01)
    eyes.open_time = eyes.OPEN_S - 0.01
    _frames(app, 2)
    assert eyes.phase == "close" and len(eyes.open_samples) >= 20
    app.tracker.hold(True)
    time.sleep(0.1)                                   # the test tracker updates the signal at 30 Hz
    _frames(app, 30, 0.01)
    assert eyes.closed_at is not None                 # measuring starts once the eyes are seen closed
    eyes.closed_at = time.perf_counter() - eyes.CLOSE_SETTLE - 0.1
    _frames(app, 20, 0.01)
    app.tracker.hold(False)
    eyes.closed_at -= eyes.CLOSE_S
    _frames(app, 1)
    assert eyes.phase == "check", eyes.reason
    assert eyes.levels == (1.0, 0.2) and app.tracker.detector.calibrated
    for _ in range(eyes.CHECK_BLINKS):                # blinks reach the screen through the tracker
        app.tracker.press()
        _frames(app, 3)
    assert eyes.phase == "done"


def _walk_timing(app, cal, lag=0.15):
    import pygame
    assert cal.cal is not None and app.window.busy    # calibration blinks stay out of the statistics
    # the groove loops on its own channel: exactly 4 bars, so it never runs out or drifts
    assert pygame.mixer.Channel(0).get_busy()
    assert abs(app.audio._loop.get_length() - 16 * 60.0 / R.CAL_BPM) < 1e-3
    for k in range(1, 13):
        cal.blink(cal.t0 + k * cal.beat + lag + (0.01 if k % 2 else -0.01))
    _frames(app, 2)
    assert cal.buttons[0].enabled
    cal.key(pygame.K_RETURN)
    _frames(app, 14)


def test_first_run_setup():
    import pygame
    import time
    from blinkythm import eyecal
    SY = _ui()
    app = _headless_app()
    try:
        w = app.window
        _frames(app)
        # 1. camera
        assert w.visible and isinstance(w.screen, SY.SetupCameraScreen)
        assert not w.screen.buttons[0].enabled            # waits until a face has been seen for a moment
        w.screen.face_since = 0.0
        _frames(app, 2)
        assert w.screen.buttons[0].enabled
        w.screen.key(pygame.K_RETURN)
        _frames(app, 14)
        # 2. your eyes
        assert isinstance(w.screen, SY.SetupEyesScreen) and app.tracker.needs_calibration
        _walk_eyes(app, w.screen)
        assert eyecal.get("test mode") == (1.0, 0.2)     # saved as soon as the check passed
        w.screen.key(pygame.K_RETURN)
        _frames(app, 14)
        # 3. rhythm timing
        assert isinstance(w.screen, SY.SetupCalibScreen)
        _walk_timing(app, w.screen)
        # 4. done
        assert isinstance(w.screen, SY.SetupFinishScreen)
        w.screen.key(pygame.K_RETURN)
        _frames(app, 14)
        assert isinstance(w.screen, SY.HomeScreen)
        st = app.settings
        assert st.first_run_done and st.timing_calibrated and abs(st.latency_offset - 0.15) < 0.02
        assert not w.missing_calibration()
    finally:
        app.shutdown()
    # the next start uses the saved calibrations and goes straight home
    app = _headless_app(keep_config=True)
    try:
        _frames(app, 3)
        time.sleep(0.1)
        assert isinstance(app.window.screen, SY.HomeScreen)
        assert app.tracker.detector.levels == (1.0, 0.2) and not app.tracker.needs_calibration
    finally:
        app.shutdown()


def test_missing_calibration_runs_on_start():
    """A set-up user without a timing calibration (e.g. after an update) is taken to it on start."""
    import pygame
    import tempfile
    from blinkythm import eyecal
    SY = _ui()
    cfg = tempfile.mkdtemp()
    os.environ["XDG_CONFIG_HOME"] = cfg
    os.environ["APPDATA"] = cfg
    st = Settings()
    st.first_run_done = True
    st.save()
    eyecal.save("test mode", 1.0, 0.2)
    app = _headless_app(keep_config=True)
    try:
        w = app.window
        _frames(app, 3)
        assert isinstance(w.screen, SY.SetupCalibScreen) and not w.screen.standalone
        assert "Step 1 of 1" in _topbar_text(w)
        _walk_timing(app, w.screen, lag=0.1)
        assert isinstance(w.screen, SY.HomeScreen) and w.toast_active("Calibration complete")
        assert app.settings.timing_calibrated and abs(app.settings.latency_offset - 0.1) < 0.02
    finally:
        app.shutdown()


def _topbar_text(w):
    """Text the current screen passes to its top bar."""
    seen = []
    orig = w.screen.topbar
    w.screen.topbar = lambda s, title, sub=None, *a, **k: seen.append("%s %s" % (title, sub or ""))
    w.screen.draw(w.base, __import__("time").perf_counter())
    w.screen.topbar = orig
    return " ".join(seen)


def test_eye_calibration_check():
    from blinkythm import eyecal
    o, c, why = eyecal.check([0.55] * 30, [0.12] * 20)
    assert (o, c, why) == (0.55, 0.12, None)
    assert eyecal.check([0.55] * 30, [0.50] * 20)[2]          # open and closed too similar
    assert eyecal.check([0.55] * 5, [0.12] * 20)[2]           # too few frames with a face


def test_calibrated_detector_uses_fixed_levels():
    """With calibrated levels the threshold sits between closed and open and never drifts."""
    from blinkythm.detector import BlinkDetector as BD
    starts = [3 + 1.7 * k for k in range(30)]
    c = []
    d = BD(lambda o: c.append(o))
    d.set_levels(0.55, 0.12)                                  # small eyes, measured in setup
    for t, e in synth_ear(starts, 30, 56, open_ear=0.55, closed=0.12, noise=0.02, seed=3):
        d.feed(t, e)
    assert len(c) == 30 and d.levels == (0.55, 0.12) and abs(d.close_thr - (0.12 + 0.5 * 0.43)) < 1e-9
    assert abs(d.norm(0.55) - 1.0) < 1e-9 and abs(d.norm(0.12)) < 1e-9


def test_settings_screen():
    import pygame
    SY = _ui()
    app = _headless_app()
    try:
        w = _home(app)
        w.screen.key(pygame.K_s)
        _frames(app, 14)
        st = w.screen
        assert isinstance(st, SY.SettingsScreen)
        # calibration is missing, so Settings opens on the Calibration tab with both calibrations in view
        assert st.tab == "calibration"
        st.key(pygame.K_RETURN)
        _frames(app, 14)
        assert isinstance(w.screen, SY.SetupEyesScreen) and w.screen.standalone
        w.screen.key(pygame.K_ESCAPE)                     # back returns to the Calibration tab
        _frames(app, 14)
        st = w.screen
        assert isinstance(st, SY.SettingsScreen) and st.tab == "calibration"
        st.key(pygame.K_RIGHT)
        st.key(pygame.K_RETURN)
        _frames(app, 14)
        assert isinstance(w.screen, SY.SetupCalibScreen) and w.screen.standalone
        w.screen.key(pygame.K_ESCAPE)
        _frames(app, 14)
        st = w.screen
        # Tab moves through the pages; each page is short enough to need no scrolling
        st.key(pygame.K_TAB)
        assert st.tab == "reminders" and st.rows[st.sel].label == "Screen time before checking"
        before = app.settings.screen_minutes
        st.key(pygame.K_RIGHT)
        assert app.settings.screen_minutes == before + 1
        for _ in range(10):
            st.key(pygame.K_DOWN)
        assert st.rows[st.sel].label == "Monitor blinking"
        on = app.settings.monitoring
        st.key(pygame.K_RETURN)
        assert app.settings.monitoring is (not on)
        # the mouse wheel scrolls; it never moves the selection
        sel = st.sel
        st.wheel(1)
        st.wheel(-1)
        assert st.sel == sel
        for page in st.pages.values():
            if hasattr(page, "rows"):
                assert len(page.rows) * page.ROW_H <= page.rect.height
        st.key(pygame.K_5)
        assert st.tab == "system"
        for _ in range(5):
            st.key(pygame.K_DOWN)
        assert st.rows[st.sel].label == "Quit Blinkythm"
        st.key(pygame.K_RETURN)                           # once: only a reminder to press again
        assert app.running
        st.key(pygame.K_RETURN)
        assert not app.running
        app.running = True
        st.key(pygame.K_ESCAPE)
        _frames(app, 14)
        assert isinstance(w.screen, SY.HomeScreen)
    finally:
        app.shutdown()


def test_reminder_popup_opens_game():
    import pygame
    import time
    HomeScreen = _ui().HomeScreen
    app = _headless_app()
    try:
        w = _home(app)
        w.hide()
        assert not w.visible and app.audio._music_role is None
        app._show_prompt(time.perf_counter())
        p = app.prompt
        _frames(app, 2)
        play = p.buttons[0]
        click = pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(play.rect.centerx * p.scale, play.rect.centery * p.scale))
        p.handle_event(click)
        assert not p.done                                 # not armed in the first moment
        p.t_open -= 2
        _frames(app)
        p.handle_event(click)
        _frames(app)
        assert p.done and app.prompt is None
        assert app.audio._music_role == "home"
        assert w.visible and w.from_prompt and isinstance(w.screen, HomeScreen)
    finally:
        app.shutdown()


def test_game_screens_render_and_flow():
    import pygame
    SC = _ui()
    app = _headless_app()
    try:
        g = _home(app)
        assert app.audio._music_role == "home" and pygame.mixer.music.get_busy()
        g.screen.key(pygame.K_g)
        _frames(app, 14)
        assert isinstance(g.screen, SC.SelectScreen)
        assert app.audio._music_role == "select"
        g.screen.key(pygame.K_RIGHT)
        g.screen.key(pygame.K_RETURN)
        _frames(app, 14)
        ps = g.screen
        assert isinstance(ps, SC.PlayScreen) and ps.stage.key == S.ORDER[1]
        assert not ps.started                              # the rule card comes first
        ps.blink(1.0)                                     # blinks before the start do nothing
        ps.key(pygame.K_RETURN)
        _frames(app, 2)
        assert ps.started and g.busy and app.audio._music_role is None   # the game's own mix plays instead
        n = ps.stage.notes[0]
        ps.blink(n.time + 0.01)
        assert ps.judge.matched[0].grade == R.PERFECT
        _frames(app, 2)
        # skip to the end of the track to reach the result
        ps.t0 -= ps.stage.seconds + 1
        _frames(app, 14)
        assert isinstance(g.screen, SC.ResultScreen)
        assert app.settings.stamps == 1 and g.daily()["plays"] == 1
        assert app.settings.last_stage == S.ORDER[1]
        g.screen.t_enter -= 2
        _frames(app, 2)
        g.screen.music_at = 0.0                           # skip waiting for the jingle to end
        _frames(app, 2)
        assert app.audio._music_role in SC.RESULT_MUSIC
        g.screen.key(pygame.K_RETURN)
        _frames(app, 14)
        assert isinstance(g.screen, SC.RestScreen) and app.audio._music_role == "rest"
        g.screen.t_enter -= SC.REST_SECONDS + 0.1
        _frames(app, 2)
        assert g.screen.finished and g.daily()["rests"] == 1
        # the rule card starts the game by itself after a few seconds
        g.start([S.ORDER[0]])
        _frames(app, 14)
        g.screen.t_enter -= 10
        _frames(app, 2)
        assert g.screen.started
    finally:
        app.shutdown()


def test_blinks_never_navigate_and_esc_confirms():
    import pygame
    SC = _ui()
    app = _headless_app()
    try:
        g = _home(app)
        # blinks (single or double, any timing) never press anything in a menu
        g.screen.t_enter -= 5
        for t in (10.0, 10.3, 10.6, 11.0, 11.25):
            g._on_blink(t)
        _frames(app, 14)
        assert isinstance(g.screen, SC.HomeScreen)
        # Esc on the home screen quits only when pressed twice
        g.screen.key(pygame.K_ESCAPE)
        _frames(app, 2)
        assert app.running and g.toast_active()
        g.screen.key(pygame.K_ESCAPE)
        assert not app.running
        app.running = True
        # in a game, Esc once is a reminder; twice leaves the game
        g.start([S.ORDER[0]])
        _frames(app, 14)
        g.screen.key(pygame.K_RETURN)
        _frames(app, 2)
        g.screen.key(pygame.K_ESCAPE)
        _frames(app, 14)
        assert isinstance(g.screen, SC.PlayScreen)
        g.screen.key(pygame.K_ESCAPE)
        _frames(app, 14)
        assert isinstance(g.screen, SC.SelectScreen) and not g.toast_active()
        # medley: the games follow each other with an interlude between them
        g.start(list(S.ORDER))
        _frames(app, 14)
        g.screen.key(pygame.K_RETURN)
        for i in range(len(S.ORDER)):
            ps = g.screen
            assert isinstance(ps, SC.PlayScreen) and ps.stage.key == S.ORDER[i] and ps.started
            ps.t0 -= ps.stage.seconds + 1
            _frames(app, 3)
            if i < len(S.ORDER) - 1:
                assert isinstance(g.screen, SC.InterludeScreen)
                g.screen.t_enter -= SC.INTERLUDE + 0.1
                _frames(app, 3)
        _frames(app, 14)
        assert isinstance(g.screen, SC.ResultScreen) and g.screen.medley
        assert len(g.screen.sm["sections"]) == len(S.ORDER)
    finally:
        app.shutdown()


def test_single_instance():
    """A second start finds the lock taken, asks the first one to show its window and does not start."""
    import tempfile
    import time
    from blinkythm import single
    folder = tempfile.mkdtemp()
    name = "Local\\Blinkythm.Test.%d" % os.getpid()
    first = single.acquire(name, folder)
    assert first is not None
    shown = []
    first.serve(lambda: shown.append(1))
    for _ in range(3):                                    # however often it is started again
        assert single.acquire(name, folder) is None
    for _ in range(150):
        if len(shown) == 3:
            break
        time.sleep(0.02)
    assert shown == [1, 1, 1]
    # even if the "show" signal cannot be reached, a second copy still does not start
    os.remove(os.path.join(folder, "instance.port"))
    assert single.acquire(name, folder) is None
    first.close()
    again = single.acquire(name, folder)                  # free again once the first one has quit
    assert again is not None
    again.close()


def test_face_model_loads():
    """The blink-score model loads when present (the release build downloads it first)."""
    from blinkythm.tracker import CameraTracker, MODEL_FILE
    path = os.path.join(A.assets_dir(), "models", MODEL_FILE)
    try:
        import mediapipe as mp
    except Exception:
        print("skip: mediapipe not installed")
        return
    if not os.path.isfile(path):
        print("skip: model not downloaded (python tools/get_model.py)")
        return
    tr = CameraTracker(UsageMonitor(Settings()))
    lm = tr._landmarker(mp)
    assert lm is not None
    import numpy as np
    res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), np.uint8)), 0)
    assert res.face_blendshapes == []                  # no face in a black frame
    lm.close()

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):          # avoid encoding errors on the Windows console (cp1252)
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    fails = 0
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            try:
                v(); print("PASS", k)
            except AssertionError as e:
                fails += 1; print("FAIL", k, e)
    sys.exit(1 if fails else 0)


def test_hit_sounds_go_on_the_beat_during_a_run():
    """First hit sounds when judged; during a run the next sounds are written on the beat in advance;
    a predicted note that is then missed plays the fail sound."""
    st = S.make_stage("lighthouse")
    j = R.Judge(st.notes, 0.0, st.beat_sec)
    p = R.HitPlanner(j)
    n = st.notes
    written = []

    def step(now):
        for i, t in p.due(now):
            assert abs(t - n[i].time) < 1e-9
            assert R.HIT_SAFE <= t - now <= R.HIT_LEAD + 1e-9      # written ahead of the beat
            p.written(i, True)
            written.append(i)

    t = 0.0
    while t < n[0].time + 0.05:                  # no run yet: nothing is predicted for the first note
        step(t)
        t += 1 / 60
    assert written == [] and p.state[0] == "skip"
    assert p.on_result(j.on_blink(n[0].time + 0.10)) == "now"     # late but a hit: sounds when judged
    while t < n[1].time:
        step(t)
        t += 1 / 60
    assert written == [1] and p.sounded_on_beat(1)                # run going: note 1 on the beat
    assert p.on_result(j.on_blink(n[1].time + 0.12)) == "none"    # already sounding, nothing more
    while t < n[2].time + 0.6:
        step(t)
        for res in j.poll(t):                                     # player stops blinking
            assert res.note.idx == 2 and p.on_result(res) == "fail"
        t += 1 / 60
    assert 2 in written and j.matched[2].grade == R.MISS
    assert 3 not in written                                       # after a miss the run is over


def test_early_hit_is_written_on_the_beat():
    st = S.make_stage("owls")
    j = R.Judge(st.notes, 0.0, st.beat_sec)
    p = R.HitPlanner(j)
    n0 = st.notes[0]
    res = j.on_blink(n0.time - 0.2)                               # well before the beat
    assert p.on_result(res) == "none"
    due = p.due(n0.time - 0.2)
    assert [i for i, _ in due] == [0]


def test_write_into_stage_puts_the_sound_on_the_sample():
    au = A.Audio()
    if not au.ok:
        return
    au.volume = 1.0
    au._stage_arr = np.zeros((A.SR, 2), dtype=np.int16)
    assert au.write_into_stage("ship_bell", 0.5)
    first = int(np.argmax(np.abs(au._stage_arr[:, 0]) > 0))
    assert abs(first - A.SR // 2) < 5
    assert not au.write_into_stage("ship_bell", 2.0)              # past the end
