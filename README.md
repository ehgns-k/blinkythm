# Blinkythm

Blinkythm watches how often you blink through your webcam. When you have been at the screen for a long time and your blink rate drops, it offers a short rhythm game that you play by blinking. Windows only.

There are three call-and-response minigames (40 to 47 seconds each) and a medley that plays all three. In a game, blinking is the only input; menus use the keyboard or mouse only.

License: [MIT](LICENSE). The exe is not code-signed, so Windows SmartScreen may warn on first run; choose "More info" and "Run anyway".

## Install and run

**Release build:** download `Blinkythm-*-win64.zip` from Releases, unzip it and run `Blinkythm.exe`.

**From source:** Python 3.10 to 3.12 on Windows, with a webcam.

    pip install -r requirements.txt
    python tools/get_model.py
    python main.py

`tools/get_model.py` downloads MediaPipe's Face Landmarker model (about 3.7 MB) into `assets/models/`. Blinks are detected much more reliably with it. Without it the app falls back to eye landmarks. The release build includes the model.

On first run, four setup steps check the camera, calibrate your eyes, measure your rhythm timing and set a few options. If a calibration is missing on a later start (for example after an update), Blinkythm runs just that step. After that the app lives in the tray. Only one copy runs at a time: starting it again brings the open window to the front and exits. The lock is a named mutex held while the app runs, so it does not depend on any network port being free. `Blinkythm.bat` starts it without a console window.

Test options:

- `--sim`: no camera. Space stands in for a blink.
- `--demo`: the prompt appears after 12 seconds of screen time. Settings are not saved.
- `--background`: start hidden (used by autostart).

## Design goals

| Goal | Meaning | Where it shows |
|---|---|---|
| Health | The point is resting your eyes, not the score | The home screen is an eye dashboard: blinks per minute in a ring, green when fine and amber when a break is due; a 20-second look-far-away break after each game |
| Casual | Nothing to learn first | One button to play; you cannot fail out; a miss never stops the song |
| Short | Under 40 seconds a game | Play starts after a 4-beat count-in; the medley is opt-in |
| Gentle | No scolding | Stamps read Superb, Nice, Good and Rested; blinks off the beat cost nothing |
| Clear | Never a guess about what to do | Every game states its rule on a card before it starts; the guide strip marks when to listen and when it is your turn; calibrations have their own Settings tab and a home screen button |
| Safe input | A stray blink never presses anything | Blinks count only inside a game; menus use keys and the mouse; quitting and leaving a game need Esc twice |

## Minigames

Every game is call and response. A call is two or more sounds with a rhythm; you answer after it has ended. Each game has one rule that tells you where the answer goes.

| Game | Rule | Call | Your answer | Length |
|---|---|---|---|---|
| Lighthouse | Echo the call | One bar of foghorns: low horns, then a high horn to end the call ("dun dun dan") | The same rhythm in the next bar. Your lamp answers with a bell of the matching pitch. 4 rhythms, each played twice. | 35 s |
| Owl Choir | Next in line | Two owls hoot a rising pair (C, E) | The third note (G) after the same gap. Gaps are 1, 1 1/2 and 2 beats. Every phrase starts on a bar line and repeats at least once. 13 phrases. | 37 s |
| Blink Studio | Fill the gaps | One bar of drums with a bell wherever the model poses | The next bar plays the drums again without the bells. Take a photo in each gap. 4 patterns, each played twice. | 32 s |
| Medley | All three | | The three games in a row, with the next game's rule shown for 5 s in between. | 2 min |

- A card with the game's rule appears before it starts. It starts by itself after 5 seconds; Enter starts it at once.
- Each game opens with a 4-beat count-in on the song's first downbeat, with the rule shown under the count. The song, the count-in and all cues are mixed into one buffer before playback, so a slow frame cannot shift the beat. Each game's tempo is the measured tempo of its song: Lighthouse 120, Owl Choir 115, Blink Studio 130 BPM.
- Every rhythm is played twice in a row before the next one. The first time you learn it, the second time you play along with it, so the game follows a groove instead of a string of single beats.
- The top bar says "Listen" or "Your turn". The guide strip at the bottom shows 8 beats at a time (one call and its answer in Lighthouse and Blink Studio) with your turns shaded. The top row shows the cues you have heard: small dots for low horns and owls, larger dots for the high horn, ticks for drums. The bottom row shows where to blink, but only after the matching cue has played. The guide can be turned off in Settings > Game.
- No call ever sounds during your answer (covered by the tests).
- The result screen shows accuracy in a ring, a stamp, grade counts, accuracy per section (per game in the medley) and a line on your strongest and weakest section. If your timing leans to one side it offers to adjust the input delay. Best scores are saved per game.
- Every detected blink makes a small ripple on your character, on the beat or not, so you can see the camera caught it. The eye icon in the top bar also turns green for a moment on every blink, on every screen.

## Windows

Everything is drawn with pygame-ce in one style: the main window, the setup screens, settings and the reminder popup. Only the tray menu is a standard Windows menu.

The look is calm and light. Green is the only accent and means "fine" or "go"; amber appears only when your eyes need a break. Each screen has one main action (a filled green button) and at most a few quiet text buttons. The colours are in `blinkythm/game/theme.py`.

The main window draws on a 384x216 pixel screen and scales it by the largest whole number that fits. The first size is the largest multiple that fits in 80% of the monitor: 4x (1536x864) on 1920x1080 and 8x (3072x1728) on 3840x2160. Resizing rescales it, with the background colour filling the rest. F11 toggles fullscreen. Text uses the Galmuri bitmap font, so letters sit on the same pixel grid as the art. Closing the window hides it to the tray. To quit, press Esc twice on the home screen, use Settings > System > Quit, or Exit in the tray menu.

Flow: reminder, home, (game select), play, result, 20 s rest, then home. When the game was opened from the reminder, the window goes back to the tray after the rest.

| Screen | Keys |
|---|---|
| Home | Enter play today's game, G games, C calibrate, S settings, Esc twice quit |
| Game select | Left/Right choose, Enter play, M medley, Esc back |
| Rule card | Enter start now, Esc back |
| Play | Esc twice leave the game |
| Result | Enter rest your eyes, R again, G games, A apply the suggested offset |
| Rest | Esc skip (not counted as a rest) |
| Settings | Tab / Shift+Tab or 1 to 5 change the tab, Up/Down choose, Left/Right change (hold to repeat), Enter toggle or open, Esc back |
| Setup | Enter next or start, Esc back, R redo |

Buttons, tabs, game cards and settings rows also work with the mouse; right-click or the left half of a value lowers it. The mouse wheel scrolls a list and never moves its selection. When a key has to be pressed twice, a short message at the top says so; it goes away after 2 seconds. The reminder is a small borderless window in the corner of the screen. It does not take keyboard focus and only reacts to the mouse.

Settings has five tabs: Calibration, Reminders, Camera, Game and System. The Calibration tab shows both calibrations as cards with their state (the date of the eye calibration, the measured input delay) and a button to run each one. Settings opens on this tab while a calibration is missing, and the home screen shows what is missing with a "Press C to calibrate" note.

The app runs a single loop: 60 fps while a window is visible, 15 fps while it waits in the tray.

## Rhythm timing calibration

The timing screen follows the calibration in A Dance of Fire and Ice. A short groove loops (100 BPM, made by `tools/make_assets.py`) with a kick and a bright hit sound on every beat, and you blink on every beat for as long as you like. It is exactly four bars long and looped by the mixer, so it never stops or drifts.

Nothing on the screen moves with the beat, so you follow the music with your ears, which is what the games need. The large number in the middle is the input delay that Save would store right now; it eases to each new value. Each detected blink sends a ripple out from the number, so you always see that a blink was caught. Below it, eight dots fill as steady blinks come in, and a line shows your recent blinks spread around your own average (earlier to the left, later to the right). There is no "correct" mark.

The value is the median of the last 16 blinks, ignoring blinks more than 150 ms from that median. It can be saved once 8 blinks agree within a spread of 75 ms and at least three quarters of the recent blinks are among them. R starts over. You can measure again at any time from Settings > Calibration.

## When the prompt appears

All of these must hold. The values are on the Settings tab.

1. Your face has been visible (screen time) for at least the set time, 20 minutes by default.
2. Blinks in the last minute are below the threshold, 12 per minute by default. No decision is made if your face was visible for less than 40 of the last 60 seconds.
3. No fullscreen game or video and no presentation is running (checked with the Windows notification state API).
4. Any snooze or post-game quiet time has passed.

If your face is gone for 90 seconds, you are treated as away and screen time resets to zero. Finishing a game resets it too. The prompt has no default button, so typing cannot trigger it, and its buttons do nothing for the first 1.2 seconds. With no answer after 90 seconds it counts as a snooze.

## Blink detection

Eye openness comes from MediaPipe Face Landmarker's eyeBlinkLeft and eyeBlinkRight scores, from a model trained to recognise blinks. If the model file is missing, the eye aspect ratio (EAR) of FaceMesh landmarks is used instead.

### Eye calibration

Eyes differ, so Blinkythm measures yours once instead of guessing. Each change in the steps below is announced by a sound, because your eyes are closed for part of it.

1. **Open (4 s):** you look at a dot near the bottom of the screen, eyes open and relaxed. A ring around the dot fills up, and soft ticks count down the last three seconds. The clock pauses while your face is out of view. The dot is low on purpose: eyes look narrowest when you look down, so an open level measured there holds for the whole screen.
2. **Closed (3 s):** a falling tone tells you to close your eyes and the screen turns dark. The 3 seconds start only once the camera sees your eyes closing, so there is no rush; if it never does, they start after 2.5 s. The first 0.6 seconds after that are skipped. A rising chime tells you to open them.
3. The open and closed levels are the medians of the two recordings. If closed is not at least 30% below open, or your face was not visible long enough, the screen says why and offers to try again.
4. **Check:** blink 5 times at your usual pace. Each detected blink fills a circle and plays a soft blip, and a bar shows your eye openness live against the point where a blink starts. After 5 blinks the calibration is saved. If blinks are missed for 10 seconds, the sensitivity appears on the same screen, and Enter saves anyway.

The levels are saved in `eye_calibration.json` next to the settings (`%APPDATA%\Blinkythm` on Windows) and used on every start until you calibrate again from Settings > Calibration. They are stored per signal source, because blink scores and landmarks use different scales.

### Detection

- With a calibration, a frame counts as closing once openness falls below a point between your closed and open levels: 35% of the way up (Low), 50% (Normal) or 62% (High) sensitivity. Opening again needs a point halfway between that and open. Nothing is learned or adjusted on its own.
- One frame below the threshold is enough, because a quick blink often lasts a single frame at 30 fps.
- Without a calibration, the detector falls back to estimating your usual open level from recent frames. This only covers the time before the first calibration.
- During games and setup every camera frame is processed; in the background 15 per second. The camera is asked for MJPG at 640x480 and 30 fps with a one-frame buffer.

## Judging

The input time is the moment your eyes start to close. The detector interpolates where eye openness crosses the threshold between two frames, so the time is finer than the 33 ms frame interval of a 30 fps camera. A blink is judged on the first frame that crosses the threshold. Events that arrive late keep their original time, so the delay does not affect the result.

| Grade | Distance from the beat | Points |
|---|---|---|
| Perfect | within 90 ms | 100 |
| Good | within 170 ms | 75 |
| Close | within 260 ms | 40 |
| Miss | further | 0 |

- The windows are wider than in keyboard rhythm games because of the webcam frame interval and because people vary more when timing a blink. Cameras slower than 30 fps get wider windows automatically.
- Webcam and audio delay differ between devices. The timing screen measures the delay (see Timing calibration) and saves it as the offset.
- Normal blinks off the beat are not penalised. A blink that is not within 260 ms of any note is ignored and only counted on the result screen.
- One blink matches at most one note: the nearest one not yet judged. Notes are at least 0.45 s apart in every game (covered by the tests). Where two windows overlap, the blink goes to the nearer note.
- A hit plays the game's own sound (ship bell, your owl's hoot, the shutter) exactly on the beat, even when the blink itself was a little early or late. A blink is known only a few camera frames after the eye starts to close, so the sound cannot wait for it. Instead it is written into the playing song at the sample of the beat, about 0.1 s before the beat:
  - a note you already hit (an early blink) gets its sound on the beat;
  - while you are hitting notes, the next note's sound is written on the beat before your blink arrives, so a good run sounds perfectly in time with the song;
  - if that note then turns out a miss, a fail sound plays, the scene shakes and its edges flash red;
  - the first note, and the first after a miss, sound when the blink is judged.
- Every hit shows a burst on your character with a short white flash; the grade appears in large letters, and from 3 hits in a row a combo counter appears in the top left.
- A miss is final only once the note time, the window and 0.18 s have passed, since blink events can arrive late.
- Closures longer than 0.8 s are left out of the blink statistics (dozing or resting).
- If the average error leans more than 30 ms to one side, the result screen offers to apply it to the offset.
- Stamps: 85% or more Superb, 65% Nice, 40% Good, below that Rested.

## Privacy

Video is used in memory to find eye landmarks and is never saved or sent. The app has no network features.

## Layout

    main.py                    entry point
    blinkythm/detector.py      EAR series -> blinks (adaptive threshold, interpolation)
    blinkythm/monitor.py       screen time, blink rate, prompt conditions
    blinkythm/stages.py        charts for the three games (cues, notes, sections) and instructions
    blinkythm/rhythm.py        judging, section scores, calibration
    blinkythm/audio.py         WAV loading, rendering a game's audio, playback (pygame-ce)
    blinkythm/tracker.py       webcam and MediaPipe, fake tracker for tests
    blinkythm/eyecal.py        eye calibration file (open and closed levels)
    blinkythm/app.py           main loop, tray icon, reminder scheduling, which setup steps to run
    blinkythm/single.py        one copy at a time (named mutex on Windows): a second start shows the running window
    blinkythm/game/window.py   main window: scaling, input, screen changes, messages, show and hide
    blinkythm/game/theme.py    colours and spacing
    blinkythm/game/gfx.py      pixel screen, fonts, sprites, cards, rings, bars, switches
    blinkythm/game/widgets.py  buttons and the list view used by Settings and setup
    blinkythm/game/screen.py   base class: top bar with the blink indicator, footer buttons, input
    blinkythm/game/home.py     eye dashboard
    blinkythm/game/select.py   game select
    blinkythm/game/play.py     playing a game, medley break
    blinkythm/game/result.py   result
    blinkythm/game/rest.py     20-second eye break
    blinkythm/game/settings.py settings, in five tabs
    blinkythm/game/setup.py    camera check, eye and timing calibration, finish
    blinkythm/game/scenes.py   the three game scenes
    blinkythm/game/prompt.py   reminder popup
    blinkythm/winenv.py        work area, fullscreen detection, autostart
    assets/sprites/*.png       pixel art at 1x (drawn at 2x to 4x in the game)
    assets/sounds/*.wav        effects and cues (44.1 kHz, 16-bit, mono)
    assets/music/              songs and jingles (OGG) and music.json, which says what plays where
    assets/fonts/              Galmuri bitmap fonts and their license (OFL.txt)
    tools/make_assets.py       generates the PNG and WAV files and the calibration loop: python tools/make_assets.py
    tools/import_music.py      measures, trims, levels and encodes the music: python tools/import_music.py SOURCE_DIR
    tools/make_icon.py         builds the exe icon
    tools/get_model.py         downloads the Face Landmarker model into assets/models/ (not committed)
    tests/test_core.py         logic tests and headless game-flow tests: python tests/test_core.py
    docs/releases/             release notes, one file per version
    LICENSE                    MIT license

## Assets

Sprites, sound effects and the timing calibration loop were made for this project by `tools/make_assets.py`. Sprites are drawn as character maps; effects are built from sine waves, noise and decay curves. The random seed is fixed, so running the script again gives the same files. To change an asset, edit the script, run it and commit the output.

The fonts are the bitmap versions of Galmuri 2.40.3 by Lee Minseo (quiple): Galmuri9, 11, 11 Bold and 14. They are under the SIL Open Font License 1.1, taken from the npm package `galmuri`. The full license is in `assets/fonts/OFL.txt`.

## Music

All music is public domain (CC0). `assets/music/music.json` lists which piece plays where, and `assets/music/SOURCES.md` records where each one came from.

| Where | Role | Piece |
|---|---|---|
| Lighthouse | `stage_lighthouse` | Groovin (120 BPM) |
| Owl Choir | `stage_owls` | Night in Venice (115 BPM) |
| Blink Studio | `stage_photo` | Backbeat (130 BPM) |
| Home | `home` | Study and Relax |
| Game select | `select` | Hippety Hop |
| Settings and setup | `settings` | Infinite Peace |
| Eye break | `rest` | River Meditation |
| Result music by rank | `result_great`, `result_good`, `result_try` | Celebration, Ukulele Song, Slice of Life |
| Result jingles by rank | `jingle_great`, `jingle_good`, `jingle_try` | victory, happy_ending, distant_flute |
| Between medley games | `jingle_medley` | level_start |
| Timing calibration | `calibration` | a 4-bar groove made by `tools/make_assets.py` (100 BPM) |

The eye calibration plays only its cues. The result screen plays the rank's jingle when the stamp lands, then loops the rank's music.

The source files are not in the repository. To change a piece, edit its `source` in `music.json` and run `python tools/import_music.py SOURCE_DIR`, optionally followed by role names to import only those roles. This needs ffmpeg with libvorbis. For game songs the tool:

- finds the tempo and beat grid from note onsets, and the first downbeat from the kick drum;
- checks that the tempo does not drift between the two halves of the song;
- trims the song to 80 beats after the downbeat.

For every piece it evens out loudness and writes OGG (quality 5). Background tracks are cut to 90 seconds and faded out.

A game song needs a steady tempo and no silent stretch inside the part the game uses. All three game songs drift less than 2 ms and line up within 8 ms of their charts.

## Releases

Pushing a `v*` tag builds the exe and publishes a release. The workflow can also be started by hand with a `tag` input, which creates that tag on the chosen commit. Release notes come from `docs/releases/<tag>.md`. To change the notes of an existing release, edit that file and run the workflow by hand with that `tag` and `notes_only` checked. To remove releases and their tags, run it with `delete_tags` set, for example `v1.3.0 v1.4.0`.

## Third-party software

The Windows build bundles these packages. Their licenses as listed on PyPI:

| Package | License |
|---|---|
| mediapipe | Apache 2.0 |
| numpy | BSD-3-Clause (with 0BSD, MIT, Zlib and CC0-1.0 parts) |
| pygame-ce | LGPL 2.1 |
| pystray | LGPL 3.0 |
| Pillow | MIT-CMU |
| Galmuri fonts | SIL Open Font License 1.1 |
| Music (assets/music) | Public domain (CC0), see assets/music/SOURCES.md |
| MediaPipe Face Landmarker model (downloaded at build time) | not confirmed, see Known limitations |

The exe is built with PyInstaller (GPL 2.0 or later with an exception that allows distributing the built program under any license).

## Known limitations

- The development machine has no webcam and no Windows. Detection was tested with synthetic EAR series (30 and 15 fps, device delay, noise), and the screens and flow on a Linux virtual display with keyboard input. On Windows, only the window size calculation for high-DPI monitors was tested.
- Glasses glare, a tilted or turned head and dim light make the eye signal noisy and lower detection.
- Detection was tuned on synthetic signals: short, shallow and smoothed blinks at 30 and 15 fps. The eye and timing calibrations have been tested with the test tracker only; they still have to be tried with a real webcam.
- In 1.5.0, blinks were reported not to register on the timing calibration screen. The cause could not be reproduced here: blinks reach the calibrator in the headless tests. The new screen shows every detected blink, so a real failure will be visible.
- The Face Landmarker model is downloaded from Google's MediaPipe model storage. Its license could not be confirmed from an official page during development. Check it before relying on it for distribution.
- Bluetooth headphones add large, unstable delay. The timing screen will not accept a measurement until the spread is small.
- The reminder uses an SDL setting so that showing it does not take keyboard focus. This could not be checked on Windows here.
- With no audio device on the development machine, music and effects were checked only by measurement: tempo, beat alignment (within 6 ms of the chart), loudness and silent stretches. The mix and the choice of songs still need a listen on real speakers.
