# Agentic Enduro

An agent that plays Activision's *Enduro* (Atari 2600, 1983) in MAME and earns the
**Roadbuster badge**: the trophy the game puts on screen when you reach day 5, which
players once photographed and mailed to Activision for a patch.

## The result

**`paced-dodger` reaches day 5 in 94% of games (95% CI 88–97%)**, over 100 seeds it was
never tuned on. It does it in the player's-eye view, where fog hides what it would hide
from a person, with no help and about 1.5 crashes a day. Its best game completed seven
days. **There is no language model in it.**

| Agent | What it does | Badge rate, 100 matched seeds | Crashes a day |
|---|---|---|---|
| `margin-dodger` | steers to the lane whose nearest car is furthest away | 1% (0–5%) | 12.8 |
| `dodger` | rolls nine plans forward 1.5 s, thirty times a second, keeps the best | 86% (78–91%) | 2.5 |
| **`paced-dodger`** | `dodger`, at a speed set by the quota schedule; cruises once the quota is met | **94% (88–97%)** | **1.5** |

The finding: **when a game puts a premium on reaction time and little on strategy, a
deterministic agent is the right tool.** In fog a car reaches you 19–24 frames after it
appears, and a lane change takes 26; the language models measured in the
[Pac-Man project](https://github.com/petecj2/agentic-pac-man) answer in 11–33 frames. What the badge needs is near-perfect eyesight,
fast reactions, and exact command of steering, acceleration and braking, all of which
code provides. Because code alone reached the goal, no model was put in the loop. See
[white-paper-draft.md](white-paper-draft.md).

## How it works

- **MAME + Lua bridge.** A Lua script inside MAME sends all 128 bytes of the 2600's RAM
  to Python every frame and holds whatever steer and pedal Python sends back. Python does
  all the interpretation.
- **A decoded RAM map**, every address found by probing and checked against the screen:
  the day clock and its fixed phase schedule (day, snow, dusk, night, fog, dawn), the
  quota, speed, position, collisions, and seven traffic slots with depth and lane.
- **Measured physics.** Closing rate against relative speed, each lane's collision band,
  and steering, acceleration and braking rates, frozen as tables (`game/driving.py`).
- **A lookahead driver** (`game/lookahead.py`, `agents/dodger.py`) that simulates every
  lane-and-pedal plan 1.5 s ahead with those tables and picks the best.
- **A pacing layer** (`agents/paced.py`): fast while behind schedule, steadier when ahead,
  and traffic speed once the quota is met, since nothing more can be lost that day.

## Running it

You need MAME (0.289 was used: `brew install mame`), [uv](https://docs.astral.sh/uv/),
and your own Enduro cartridge image at `roms/enduro.bin`. The ROM is copyrighted and not
included. The verified dump has MD5 `94b92a882f6dbaa6993a46e2dcc58402`.

```bash
uv sync
uv run enduro-agent doctor                     # MAME, the cartridge, and the bridge
uv run enduro-agent mock-handshake             # the Python side, with no emulator
uv run enduro-agent handshake --headless --speed 0

# Watch a game at normal speed (Esc in the MAME window quits)
uv run enduro-agent play --agent paced-dodger --seed 1001 --speed 1 --sound

# The eval: matched seeds, badge rate with intervals; resumable with --out
uv run enduro-agent eval --agent dodger --agent paced-dodger --games 100 --seed 1000

# Record a full game to video, then compress it. MAME captures the 2600's raw 176x220
# picture, whose pixels aren't square: scale to 4:3 as a TV showed it (crisp integer
# upscale first, then resample to 960x720).
uv run enduro-agent play --agent paced-dodger --seed 1001 --headless --speed 0 --sound --avi game.avi
ffmpeg -i runs/<run>/seed-1001/snap/game.avi \
       -vf "scale=1056:1320:flags=neighbor,scale=960:720:flags=lanczos,setsar=1" \
       -c:v libx264 -crf 20 -pix_fmt yuv420p -c:a aac -movflags +faststart game.mp4

uv run pytest                                  # 108 tests, no emulator needed
```

`enduro-agent agents` lists every policy. Agent parameters are set with
`--param key=value` on `play` and `agent:key=value` on `eval`. Games run in lockstep by
default and are deterministic per seed: seed 1001 replays the same seven-day game every
time.

## Documents

- [PLAN.md](PLAN.md): the plan, the research behind it, and the build steps as they were
  completed, with every fact tagged by where it came from.
- [AGENT-LADDER.md](AGENT-LADDER.md): each agent, what it established, and the measured
  results.
- [white-paper-draft.md](white-paper-draft.md): the short write-up.
- [spike/RESULTS.md](spike/RESULTS.md): the first emulator spike.

A companion to [agentic-pac-man](https://github.com/petecj2/agentic-pac-man), whose
harness this reuses.

## Part of the Agentic Arcade white paper

This is the paper's pure reaction-time task: *Research code where it's fast. Models
where it's uncertain. Memory where it's repeatable.* The other two projects are
[agentic-pac-man](https://github.com/petecj2/agentic-pac-man) (is a task strategic or
tactical?) and
[agentic-intellivision-utopia](https://github.com/petecj2/agentic-intellivision-utopia)
(a strategy game, with agent memory).
