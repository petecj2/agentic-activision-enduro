# Step 0 spike — results

MAME 0.289, `a2600` driver, cartridge `roms/enduro.bin`
(MD5 `94b92a882f6dbaa6993a46e2dcc58402`, the standard AX-026 dump). Measured 2026-10-07.

Tooling: `runner.lua` plays a schedule of inputs and logs `$80`–`$FF` every frame
(optionally TIA audio writes and snapshots); `run.py` drives it from Python. Each
`exp_*.py` is one experiment and re-runs on its own.

## Done-criteria

| Criterion | Result | Experiment |
|---|---|---|
| `a2600` boots Enduro | **Yes.** `mame a2600 -cart roms/enduro.bin` | `discover.lua` |
| Start a race | **Corrected in step 2:** Reset arms the race and **the button starts it** one frame later, once Reset is released. FIRE alone does nothing from power-on; Reset alone waits forever. (The original run here held the button from frame 120, which is what started it.) | `exp_start.py` |
| Lua reads `$80`–`$FF` | **Yes**, `maincpu` `program` space, `read_u8` | all |
| `$AD` day | **Confirmed**: 0 in attract, 1 from race start | `exp_start.py` |
| `$AB`/`$AC` quota | **Confirmed, with the byte order fixed:** quota = BCD(`$AC`)×100 + BCD(`$AB`). Starts at 200 | `exp_fullday.py` |
| `$AF` game over | **Partly.** `$FF` at game over, but **also `$FF` in attract mode**; `$01` briefly after Reset, `$00` while racing. "Game over" = `$FF` after a race has started | `exp_fullday.py` |
| Inputs from Lua | **Yes.** Port `:joyport1:joy:JOY` fields `P1 Left/Right/Up/Down/Button 1`, `:SWB` `Reset Game`; `set_value(1)` = pressed, re-applied every frame | `exp_controls.py` |
| Unthrottled speed | **~1,400 fps** headless, single instance (~800 fps for short runs, dominated by startup) | `exp_fullday.py` |
| One full day | **13,312 frames = 3 min 42 s** game time; **~10 s wall-clock** unthrottled | `exp_fullday.py` |
| Determinism | **Identical inputs → byte-identical RAM** (5 runs × 900 frames; seed 0 repeated) | `exp_controls.py`, `exp_perturb.py` |
| Perturbation | **30 seeds → 30 distinct games** (seeded idle 0–119 frames before Reset + seeded 0–29-frame opening steer), hashed over `$9B`–`$A1` for the first minute. Idle alone: 29/30 | `exp_perturb.py` |
| ALE cross-check (optional) | **Not done**: `ale-py` isn't installed | — |

## Things found along the way (step 3 should verify them)

- **Being passed adds a car back to the quota**: under full throttle it went 180 → 181.
- **Speed candidate `$96`**: the button raises it, back lowers it, and releasing holds it
  (sticky speed). `$98`/`$99` move with it (probably a sub-speed accumulator or distance).
- **Steering**: left raises `$AE`, right lowers it, from the first frame of input. `$B6`
  moves with it.
- **`$B1`** falls from `$FF` across the day, not perfectly evenly. Candidate for the clock.
- **`full-throttle` loses on day 1** with 158 cars still to pass: holding the button and
  never steering passes very few cars.
- **No torn reads**: across a whole day the BCD quota bytes were always valid and never
  changed by more than 1 between frames.
- **TIA write tap works.** `install_write_tap` on `$0000`–`$0FFF`, filtered to the
  `$15`–`$1A` mirrors, logs about one write per audio register per frame. The tune
  signature in §2.2 is feasible without `-wavwrite`.
- **Snapshots** work through `m.video:snapshot()` when the window is up
  (`snap/a2600/*.png`). Headless `-video none` runs don't produce them.
- **Save/load** exist (`machine:save`, `machine:load`), but neither has been exercised yet.
