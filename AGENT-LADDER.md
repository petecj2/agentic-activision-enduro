# The agent ladder

The policies in this project, from an agent that presses nothing to the ones meant to
earn the badge. Each rung is a deliberate comparison with the one below it. The plan
behind them is [PLAN.md](PLAN.md) (§5.4 is the first sketch of this ladder); the facts
they stand on are in `src/agentic_enduro/game/`.

**The badge: reach day 5.** The game puts its trophy up on the first frame of day 5,
after four quotas: **1,100 cars** (200 + 3 × 300) in **53,248 frames** (14 min 47 s)
of racing. Days end on a fixed clock, so the only way to fail is to reach the end of a
day with cars still to pass. See PLAN §2.2 for why it is day 5 begun, not completed.

---

## 1. What an agent is

```python
class Agent(Protocol):
    name: str
    def reset(self, seed: int) -> None: ...         # once per game
    def act(self, view: RaceView) -> Control: ...   # every racing frame, 60 Hz
```

`Control` is a held **steer** (left, right, none) and a held **pedal** (accelerate,
brake, coast). Speed is sticky: coasting holds the current speed, so the pedal is a
rate, not a position. The nine combinations are the ALE's action set.

What an agent does **not** do: start the race. The harness (`play.py`) waits a seeded
number of frames, pulses Game Reset, waits a seeded number more, presses the button
(the button, not Reset, is what starts a race), and overrides the agent's steer for a
seeded opening of 0–29 frames. That perturbation is why 30 seeds give 30 distinct games.

`RaceView` is one decoded frame:

| Field | Meaning | Source |
|---|---|---|
| `mode` | attract, starting, racing, game over | `$AF` plus history |
| `day`, `cars_left` | day number; cars still to pass today | `$AD`; BCD `$AC` `$AB` |
| `speed` | 6 (slowest moving) to about 89 | `$96` |
| `player_x` | signed offset from the road centre, left positive, about −26..+24 | `$AE` |
| `collision` | none, car, roadside | `$A3` |
| `phase`, `frames_left` | day, snow, dusk, night, fog, dawn; frames until daybreak | `$B1` `$B0` |
| `quota_met`, `trophy` | derived | |
| `ram` | all 128 bytes, for what isn't decoded yet | |

Traffic isn't a field yet: an agent calls `traffic.cars(view.ram)` for every car RAM
holds, and `traffic.visible(cars, view.phase)` for the player's-eye view (§5).

---

## 2. What is known, and what isn't

Every agent above `random` depends on facts about the game. Pac-Man refused to launch an
agent whose facts weren't verified; that gating (`AVAILABLE` / `BLOCKED_BY`) hasn't been
ported yet and should come with `dodger`.

| Capability | Status | Where |
|---|---|---|
| `quota` | ✅ cars left, day, game over; quota capped at the day's start and latched at 0 when met | step 2, `race.py` |
| `player` | ✅ speed, signed lateral position, collision state | step 2, `memory_map.py` |
| `clock` | ✅ frames left in the day, exact; the phase schedule, fixed and identical every day | step 3, `phases.py` |
| `traffic` | ✅ seven depth slots to continuous depth and lane (left, centre, right) | step 3, `traffic.py` |
| `visibility` | ✅ fog hides depth ≥ 4.0; nothing else hides a car's position | step 3, `traffic.py` |
| `trophy` | ✅ day ≥ 5 (RAM); the snapshot check is still to build | step 3, `race.py` |
| `contact` | ✅ contact at depth ~1.0; the `player_x` band that hits each lane; lane-only positions | step 4, `driving.py` |
| `closing` | ✅ approach rate from speed minus traffic speed (`$B8`: 24, 31, 38, 41, 44, 45, 46 by day) | step 4, `driving.py` |
| `handling` | ❌ steering response per phase, especially snow | step 5 |

The facts that shape strategy most:

- **A car crash costs about 2.3 s.** Speed drops to 6 and the button does nothing for
  125–150 frames; then speed has to build again. Meanwhile cars you passed come back
  past you. Under `full-throttle`, **26% of the day is spent at speed 6**.
- **The roadside costs about a quarter of your speed and no lockout.** The manual's
  "always steer into the roadside" is right, by a wide margin.
- **Being passed while the quota is at its cap costs nothing.** The counter can't rise
  above the day's starting number. Early in a day, before you have pulled ahead, a
  crash costs only time.
- **Once a quota is met, nothing can be lost that day.** The counter latches at 0 until
  daybreak. Every car passed after that is wasted effort: there is no carry-over.
- **The day is a fixed 13,312 frames**, so pace is arithmetic: day 1 needs a net car every
  67 frames (1.1 s), days 2–4 one every 44 frames (0.74 s), on average, before losses.

The phase schedule, in seconds into each day (steps of 256 frames):

| Day | Snow | Dusk | Night | **Fog** | Night | Dawn |
|---|---|---|---|---|---|---|
| 0–51 | 51–85 | 85–119 | 119–154 | **154–188** | 188–205 | 205–222 |

---

## 3. The ladder

| Rung | Status | Strategy | Driving | Question it answers |
|---|---|---|---|---|
| `idle` | ✅ built | — | nothing | Does the harness end a game cleanly on a missed quota? |
| `full-throttle` | ✅ built | — | button held, no steering | How far does pure speed get? |
| `random` | ✅ built | — | random steer and pedal, held 15 frames | The blind baseline |
| `margin-dodger` | ✅ built | fixed target speed | lane by time margin to the nearest car per lane | Is tactics alone enough for day 1? **Yes: 12/12** |
| `dodger` | ✅ built | fixed target speed | **lookahead:** rolls 9 plans forward 1.5 s, keeps the best | Does seeing traps form avoid them? **Badge rate 86% (78–91%)** |
| `paced-dodger` | ✅ built | quota pace; cruise once met | `dodger` | Does "only as fast as it takes" pay? **Badge rate 94% (88–97%)** |
| **`phase-strategist`** | planned | a posture per phase, plus pacing | `dodger` + handling and visibility | **The control: does it earn the badge?** |
| `phase-strategist-ram` | planned | same | same, seeing through fog | What is seeing through the fog worth? |
| `jev-strategist` | later | Jev picks the posture | same | Does a model beat the code control? |

### Results so far

All in the player's-eye view. Lockstep, unthrottled, zero tracker anomalies in any game.
The blind rungs, 47 games:

| Rung | Games | Net cars on day 1 (mean / best) | Passed | Passed by (≥) | Crashes | Roadside |
|---|---|---|---|---|---|---|
| `idle` | 3 | 0 / 0 | 0 | 0 | 0 | 63 |
| `random` | 39 | 0.9 / 7 | 40 | 39 | 12 | 58 |
| `full-throttle` | 5 | 27.8 / 58 | 113 | 85 | 31 | 25 |

Day 1 needs 200. None of these met a quota. `dodger` is in §4.4.

---

## 4. The built rungs

### 4.1 `idle`

Presses nothing once the race is running. It isn't quite stationary: the button press
that starts the race leaves the car at speed 6, the slowest a moving car goes, and
sticky speed holds it there all day. The road's curves push it into the roadside 54–73
times a day. Its counter never moves: it passes nothing, and anything that passes it
does so while the quota sits at its cap, where it leaves no trace.

**What it established:** the harness starts a race, runs the full 13,312-frame day,
detects game over and shuts MAME down, with no anomalies. That was its only job.

### 4.2 `full-throttle`

Holds the button and never steers. It reaches about 89, and it's the only rung that
passes cars in any number: 113 a day on average. But 85 of them come back past it,
because it drives into the back of the car ahead about 31 times a day, and each crash
leaves it at speed 6 for over two seconds. Its best day netted 58 of the 200.

**What it established:** speed is not the problem. A car that passes 113 cars a day
would meet the day-1 quota if it kept them. The losses are almost all crashes, which is
the case for steering.

### 4.3 `random`

Picks a steer (none 2 : left 1 : right 1) and a pedal (accelerate 6 : brake 1 :
coast 2) and holds each choice for 15 frames, seeded. It finds both roadsides about 58
times a day and crashes 12 times, and it nets about one car.

**What it established:** the blind baseline, and the full collision vocabulary. It
produced the left-roadside (`$4x`) and right-roadside (`$5x`) states that
`full-throttle`, which never steers, mostly can't. Every rung above it must beat a
mean of 0.9 net cars.

### 4.4 `dodger`: tactics alone

A fixed target speed and a driver that reads traffic every frame (`agents/dodger.py`):

- **See** what the player could see: `traffic.visible(traffic.cars(view.ram), view.phase)`.
- **Time each lane:** frames until its nearest car reaches contact, minus the frames to
  steer there. That **margin** is what the lane is worth. Crossing from one side to the
  other passes through the centre's hit zone, so the centre must stay clear for the
  crossing; and no lane can be entered while a car is alongside in it.
- **Pick** the lane with the most margin, with hysteresis; **steer** to its measured
  position (`driving.LANE_X`: left +13, centre −2, right −16) by feedback, which also
  absorbs the road's curves.
- **Pedal:** accelerate to the target and coast; brake when even the best margin is too
  small.

It never uses the roadside: the measured hit zones show a left-lane car still hits you
on the left shoulder, so the shoulder is not the escape the manual's tip suggests for
this driver. (The tip is right about costs; it's the geometry that rules it out.)

**What step 4 measured to build it** (`game/driving.py`, scripts `spike/step4_*.py`):
contact happens with the car ahead at depth ~1.0; each lane's hit band in `player_x`
(left ≥ +1, centre −12..+9, right ≤ −4), measured from car transits; the closing rate
as a function of speed minus traffic speed; and `$B8` *is* the traffic speed, rising
24 → 46 over seven days. Steering moves `player_x` 0.23–0.57 a frame, faster at speed.

**Results**, seeds 100–111, games counted by days completed (4 completed = the badge):

| Version | Target speed | Brake below | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|---|---|
| first (free depth, old zones) | 50 | — | 5 | 7 | | | |
| first | 70 | — | | 4 | 6 | 2 | |
| first | 90 | — | | 2 | 3 | 7 | |
| margins + measured zones | 70 | 12 | | 2 | 6 | 4 | |
| margins + measured zones | **80** (default) | 12 | | | 7 | 5 | |
| margins + measured zones | 90 | 12 | | 1 | 4 | 7 | |
| margins + measured zones | 80 | 36 | 1 | 5 | 2 | 3 | **1** |

**Day 1 is solved by tactics alone: 12/12 from target 70 up.** That was step 4's bar.

**The first trophy:** seed 104 at target 80, brake 36, reached day 5 at frame 53,316,
in the player's-eye view, with zero anomalies and no assist (all four quotas met; day 2
with under 3 s to spare). Lockstep is deterministic, so the windowed replay reproduced it
frame for frame and saved the photograph, `trophy.png`, to its run directory. **It is one
game, not a rate.** The same setting did worse on the other eleven seeds; braking earlier
avoids traps and costs pace. 12 seeds can't separate these settings, which is what the
eval harness (step 6) is for.

**Where days are lost now:** most crashes are traps: the car ahead in your lane, another
alongside, and the free lane on the far side of it. At speed 80 a crossing takes ~37
frames and cars close at 0.13 depth a frame, so once a trap forms there is no way out
but braking, and braking from 80 to traffic speed takes over a second. Avoiding a trap
means seeing it form: that is lookahead over several cars, and pace control, which are
the next rungs' jobs. Day 4 (traffic 41, quota 300) is where games end: ~272 passed, but
at least 135 come back past after ~17 crashes.

---

## 5. The planned rungs, towards the badge

### 4.5 `dodger` (lookahead) and `paced-dodger`: trap avoidance and pace

**`dodger`** now plans instead of reacting (`game/lookahead.py`, `agents/dodger.py`).
Every other frame it tries nine plans, three lanes times three pedal policies (go, hold
speed, drop back below traffic speed), and rolls each forward 90 frames with the
measured models: steering rate, accelerating (+0.25 a frame below speed 40, +0.12 above
50) and braking (−0.8 a frame) rates, and the closing rate for every visible car. A
plan that crashes loses to any that doesn't; among clean plans the score is cars passed,
ground gained on the traffic, **room** (open road ahead in the lane the plan ends in),
and end speed, less a small cost for changing lane. The first version is kept as
`margin-dodger`.

**`paced-dodger`** sets that driver's target speed from the quota and the clock: fast
(90) while behind a straight-line schedule that finishes 1,500 frames before daybreak,
steady (75) while ahead, and **traffic speed once the quota is met**, because nothing
can be lost after that.

**Getting there took three fixes, each found by replaying a stuck game through the
planner and printing every plan's outcome:**

1. **Stuck behind a car.** Scored on passes and end speed alone, a lane change rarely
   paid within 1.5 s, so it sat behind slow traffic. Fix: score ground gained.
2. **Stalemate at traffic speed.** Boxed in (a car ahead, another alongside, all at
   traffic speed), every accelerating plan crashed and holding was clean, so it held,
   for a whole day. All traffic moves at one speed, so the pack never reshuffles on its
   own; the way out is to drop back until the car alongside is ahead, then cross behind
   it. Fix: let the brake plan drop *below* traffic speed (Larry Miller's "let them
   disappear back into the distance"), and score **room**, which is what makes reaching
   the open lane worth it.
3. **A stall rule that caused stalls.** A rule forcing a drop back after a second without
   progress counted the drop back itself as no progress and re-fired forever. Removed:
   room does its job properly.

**Trial, seeds 100–102, player's-eye view, no anomalies in any game:**

| Agent | Seed 100 | Seed 101 | Seed 102 | Trophies | Crashes a day |
|---|---|---|---|---|---|
| `margin-dodger` | day 4 | day 3 | day 4 | 0/3 | 9–18 |
| `dodger` (lookahead, target 80) | day 5 | day 4 (16 short) | **day 7** | 2/3 | 0–6 |
| **`paced-dodger`** | day 5 | **day 7** | day 6 | **3/3** | 0–3 |

Many days were met with *zero* cars passing back. The games now end on days 5–7, where
traffic runs at 44–46 and the quota is still 300.

**Three games each is a trial, not a rate.** The eval below is the rate.

### 4.6 The first eval: 100 matched seeds each

`enduro-agent eval`, seeds **1000–1099** (fresh: the agents were tuned on 100–102),
player's-eye view, lockstep, 300 games in 38 minutes on 12 workers. Zero anomalies and
zero errors in all 300. Report: `runs/2026-10-08-eval-dodgers/report.txt`.

| Agent | Badge rate (95% CI) | Days completed, mean (95% CI) | Crashes a day |
|---|---|---|---|
| `margin-dodger` | 1% (0–5%) | 2.30 (2.16–2.44) | 12.8 |
| `dodger` (lookahead) | **86% (78–91%)** | 5.33 (5.10–5.57) | 2.5 |
| `paced-dodger` | **94% (88–97%)** | 5.47 (5.26–5.68) | 1.5 |

The day each game was lost:

| Agent | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|
| `margin-dodger` | 13 | 45 | 41 | 1 | | | | |
| `dodger` | | 2 | 12 | 9 | 7 | **68** | 2 | |
| `paced-dodger` | | | 6 | 14 | 18 | **53** | 7 | 2 |

Paired on the same seeds:

- **Lookahead vs margin rule:** +85 points of badge rate (+78 to +91). On no seed did
  `margin-dodger` earn the badge and `dodger` not. Trap avoidance is the whole story
  of step 4 to here.
- **Pacing vs fixed speed:** +8 points (−1 to +17), **not yet significant**. Pacing won on
  14 seeds and lost on 6 (an exact sign test gives p ≈ 0.12). Crashes fell from 2.5 to
  1.5 a day. Days completed: +0.14 (−0.17 to +0.47).

**What it says:**

- **The badge is reached by tactics plus a lookahead, with pacing a likely but unproven
  improvement.** The plan expected a phase strategist to be needed; it wasn't, for the
  badge.
- **Day 7 is the wall.** Traffic speed on days 5–7 is 44, 45 and 46, and most games end
  on day 7. That is now where the interesting work is, along with the 6% of games
  `paced-dodger` still loses on days 4–5.
- **To separate pacing from fixed speed** at this effect size needs roughly 300+ seeds a
  side, or a bigger effect.

### 5.1 What `dodger` changes in the plan

The badge is in reach of tactics plus pacing, not only of a full phase strategist. The
next steps, in the order the data suggests:

1. **The eval harness (PLAN step 6) first.** Differences between settings are smaller
   than 12-seed noise. A badge rate with an interval needs ~100+ games per arm.
2. **Trap avoidance in the driver:** plan over the next two or three cars, not the nearest
   per lane, and slow before a diagonal pair closes rather than braking inside it (Larry
   Miller's "go around diagonally paired cars", now with numbers).
3. **`paced-dodger`**, then **`phase-strategist`**, below.

### 5.2 `paced-dodger`: built (§4.5)

Built as a straight-line schedule with two speeds and a cruise once the quota is met.
Still to try: a pace estimate from the pass rate actually achieved, and using the cap
(being passed costs nothing at the start of a day, so early aggression is cheap).

### 5.3 `phase-strategist`: the control

A **posture** per phase: target speed, how many depth slots to plan around, the narrowest
gap to thread, the speed margin when squeezing between cars, whether to use the
roadside, and when to drop back and let a blocked group reshuffle. The strategist
chooses it at each `PHASE_CHANGE` and adjusts it at pacing checkpoints. The driver never
sees the quota or the clock.

A first posture table, from what is measured now:

| Phase | Seconds | Posture | Why |
|---|---|---|---|
| Day | 0–51 | fast; bank cars | clear, and the cap makes early losses cheap |
| Snow | 51–85 | slower; look further ahead | the manual says steering is less responsive (unmeasured: step 5) |
| Dusk | 85–119 | fast | the road is clear and every car is drawn |
| Night | 119–154 | fast-ish | tail lights are drawn at every depth, so position and lane stay visible |
| **Fog** | 154–188 | **slow; react early** | **cars at depth ≥ 4.0 are invisible**: half the usual warning |
| Night | 188–205 | as night | |
| Dawn | 205–222 | whatever the pace needs | the deadline; a met quota means coast |

Tuning it is most of the work. Phase drills (PLAN §6.3) make that affordable: save the
machine at the start of each phase and run only that phase, hundreds of times, instead
of whole 15-minute games.

**Done when:** it reaches day 5 in the player's-eye view, with a trophy snapshot in the
run directory, over enough seeds to quote a badge rate with an interval, and beats
`dodger`'s rate on the same seeds. That is the project's first milestone.

### 5.4 `phase-strategist-ram`: the ablation

The same agent given every car RAM holds, including the ones fog hides. One comparison
on matched seeds. If it scores much higher, the fog is doing what the designer meant;
if not, fog wasn't the hard part.

### 5.5 `jev-strategist`: a model in the strategy loop

Jev chooses the posture at phase changes and checkpoints, with the same driver, the same
`Posture` schema and the same asynchronous plan call and lag accounting as Pac-Man's
`jev-planner`. Decisions are rare (seven phase changes a day plus checkpoints) and the
driver keeps driving while a plan is pending, so latency should matter less than it did
in Pac-Man. That's a hypothesis, measured against `phase-strategist` on the same seeds,
realtime.

### 5.6 What would change the plan

- **If `dodger` already meets every quota,** strategy has little to add until traffic
  gets denser on later days (`$B8` steps up each day; probably traffic speed, not yet
  confirmed). Then the interesting fight is days 3–4.
- **If snow handling turns out to be harsh,** snow, not fog, becomes the phase that
  decides days, and step 5 moves ahead of the strategist.
- **If no posture table gets past day 2,** the driver is the bottleneck, not the
  strategy, and the next rung is a better driver (a model of how traffic moves, so it
  can plan a path through several cars instead of reacting to the nearest).

---

## 6. Measuring a rung

- **Badge rate:** the share of games that reach day 5, with a Wilson interval. Binary,
  so it needs many games: about 180 per arm to tell 60% from 75%.
- **Days completed:** the early signal, while nothing reaches the badge.
- **Net cars and margin per day:** a day met by 2 cars and one met by 120 are different
  agents. While quotas are missed, net cars on day 1 is the number to move.
- **Per phase:** cars gained, crashes, roadside contacts. Failure attribution names the
  phase that lost the day.

Throughput makes this cheap: a day takes about 10 s unthrottled on its own and 11–14 s
with 6–8 games in parallel, so a game to the badge takes under a minute. 180 games at 8
workers is roughly 20 minutes.

```bash
uv run enduro-agent agents                                  # what exists
uv run enduro-agent play --agent full-throttle --games 20 --seed 100 --workers 8 --headless --speed 0
uv run enduro-agent play --agent dodger --param target_speed=80 --param brake_frames=36 \
    --games 1 --seed 104 --speed 0       # the first trophy, windowed, with its photograph
```
