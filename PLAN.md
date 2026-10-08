# Agentic Enduro — Plan

An agent that plays Activision **Enduro** (Atari 2600, 1983) in an emulator, with one
goal: **earn the Roadbuster badge**: reach day 5 of the National Enduro, where the game
puts up its trophy.

This is the third project in the family, after [`../agentic-pac-man`](../agentic-pac-man)
(built) and [`../agentic-intellivision-utopia`](../agentic-intellivision-utopia)
(planned). It reuses Pac-Man's architecture and its lessons. Nothing has been built yet;
this document is the plan and the research behind it.

> **Status of the facts below.** Step 0 has run; its results are in
> [`spike/RESULTS.md`](spike/RESULTS.md), and facts it settled are tagged **[spike]**.
> Everything else is still unverified. Each fact is tagged with where it came from: **[manual]** the 1983 Activision
> instruction booklet, read from a scan; **[ALE]** the Arcade Learning Environment's
> Enduro reward code, which reads RAM; **[OCAtari]** the OCAtari object extractor for
> Enduro; **[FAQ]** community guides; **[inferred]** my reading, not sourced. Pac-Man's
> RAM map taught that a plausible unverified fact is worse than none, so every one of
> these gets checked before an agent relies on it.

---

## 1. Goals

- **The headline:** an agent that earns the Roadbuster badge, which means it **reaches
  day 5** (four quotas met, 1,100 cars), reliably, and the run is captured with a screenshot of the trophy, the way
  a 1983 player photographed their TV.
- **The metric is a rate:** the share of games that reach the badge, with a confidence
  interval, over matched seeds. One lucky run is a demo, not a result.
- Drive Enduro from Python with an emulator, reading game state from **RAM, never pixels**.
- **A dual loop, as in Pac-Man,** with the slow loop's strategy **keyed to the game's
  phases**: day, snow, dusk, night, fog, dawn. Snow and fog are the hard ones.
- **Both loops in code first.** A code strategist over a code driver is the control and
  the first serious attempt at the badge. Models come later, most likely Jev in the
  strategy loop, measured against that control on the same seeds.

### Non-goals (for now)

- Reinforcement learning or training loops (same as Pac-Man). The ALE has made Enduro a
  standard RL benchmark; this project deliberately does it the other way.
- Computer vision.
- Sharing a library with the sibling projects. Copy and adapt first, as Utopia's plan
  also says.

---

## 2. The game

Designed by Larry Miller, published by Activision in 1983, in 4 KB of 6502 assembly.
**[manual] [Wikipedia]**

### 2.1 The race

- **One player, left joystick.** The difficulty and game-select switches **are not
  used**. **To start, press Game Reset.** **[manual]** The ALE starts the game with a
  single FIRE instead. **[ALE]** Both are needed: **Reset arms the race (`$AF` = `$01`), and the button
  starts it one frame later, once Reset is released.** Without the button it never starts. **[step 2]**
- **Daily quota.** The number of cars to pass is shown in the lower right of the
  instrument panel at the start of each day: **200 on the first day, 300 on every day
  after**. It counts down by one for each car you pass. **[manual]** The ALE's reward
  code assumes the same 200/300 split. **[ALE]** One FAQ claims 400 on day 3. **[FAQ]**
  The manual wins until the emulator says otherwise.
- **Being passed counts against you.** After a collision, "around five cars will pass
  you". **[FAQ]** Being passed adds a car back, **but the quota is capped at the day's
  starting number**, so being passed at the cap costs nothing and leaves no trace. **[step 2]**
- **Meeting the quota** shows green flags. You keep driving; extra miles add to the
  odometer, and you move on to the next day **when the present day ends**. **[manual]**
  Confirmed: the quota latches at 0, and **every day lasts exactly 13,312 frames** (3 min
  42 s) whether or not it was met. Day 2's quota is 300. **[step 2]**
- **The only way to lose:** fail to pass the required cars **by daybreak**, and the game
  ends. **[manual]** Collisions cost time and position, not lives. **[manual, inferred]**
- **Score:** the odometer (miles) and the day indicator together are the result.
  **[manual]** The ALE scores cars passed instead. **[ALE]**
- **Increasing difficulty:** each new day, the other cars travel faster and spread out
  across the road more. **[manual]**

### 2.2 The badge

> "Do you have the drive, the stamina, the grit to endure this race for 5 days or more?
> If so, an on-screen racing trophy will pop up before your very eyes."
> — the manual, *Join the Activision "Roadbusters"* **[manual]**

Players photographed the screen and mailed it in for the Roadbuster patch. **[manual]**

**The bar: reach day 5.** **[decided, after step 3 and research]** The trophy is what
the game awards and what a 1983 player photographed, and it goes up **on the first
frame of day 5**: it replaces the car icon beside the cars-left counter and stays for
every day after. Reaching day 5 means meeting the quota on days 1–4: **1,100 cars**
(200 + 3 × 300), and **4 × 13,312 = 53,248 frames** (14 min 47 s) of racing, since days
end on the clock. In tracker terms, `days_completed >= 4`, or the `TROPHY` event.

Why not "complete day 5" (1,400 cars), as this section first said:
- **The game:** day 4 opens with the car icon and 300; day 5 opens with the trophy and
  300, before a day-5 car is passed. **[step 3, snapshots]**
- **The manual** ties the patch to the trophy, not to a car count: endure "5 days or more"
  and "an on-screen racing trophy will pop up"; photograph the screen and mail it in.
- **Secondary sources:** "Make it to day 5 or beyond. Starting at day 5 a trophy will
  appear where the car indicator was" (PlusROM High Score Club); "all you have to do is
  reach day 5" (Old School Gamer Magazine). AtariAge's "Survive 5 game days" and
  activisionpatches.com's "survive through the 5th day" read either way; the game settles it.
- **There is no special tune.** The only jingle is the six-note
  quota-met tune (channel 1, AUDC 12, AUDF 29 23 19 14 19 14), played after *every*
  day's quota. Day 5 opens in silence. **[step 3, TIA tap]**

Completing day 5 and beyond is still reported, as days completed: it says how far past
the badge an agent gets.

**Detecting it** takes two signals that don't share a failure:
- **RAM:** the day byte reaching 5 in a race, with every earlier day ending on its clock
  and no tracker anomalies (`RaceView.trophy`, event `TROPHY`).
- **The screen:** a snapshot one second into day 5 (`play` requests it; windowed MAME
  only), kept in the run directory as the photograph. Matching its panel against the
  trophy icon automatically is still to do; the first one was checked by eye.

### 2.3 Controls

| Input | Effect **[manual]** |
|---|---|
| Joystick left/right | Move the car left or right |
| Red button, held | Accelerate; the longer it's held, the faster, up to top speed |
| Red button released | **Holds the current speed.** There's no drag, so you coast at whatever speed you let go at |
| Joystick back | Brake |

Speed is **sticky**: the throttle is a rate of change, not a position. That makes speed
part of the state the driver controls deliberately, and it's the most important
difference from Pac-Man's "hold one of four directions".

The ALE's minimal action set has nine actions: NOOP, FIRE, RIGHT, LEFT, DOWN, DOWNRIGHT,
DOWNLEFT, RIGHTFIRE, LEFTFIRE. **[ALE]** There's no accelerate-while-braking, which
matches the controls.

### 2.4 Time of day and weather: the phases

> "From dawn till the black of night, you'll be on the road. Pay attention to the
> lighting and scenery. It represents the time of day, letting you know how much time
> is remaining. And, use caution at night. You can only see the tail lights of the
> other cars." **[manual]**

> "A white, icy road means your car will be less responsive to your steering. A thick,
> fog-shrouded screen gives you less time to react, since it will take you longer to
> see the cars up ahead." **[manual]**

The phase order, as community sources describe it:

**Measured in step 3, and identical on all seven days recorded.** A day is 52 steps of
256 frames (13,312 frames, 3 min 42 s). `game/phases.py` holds this table:

| Phase | Steps | Frames into the day | What changes | Source |
|---|---|---|---|---|
| **Day** | 0–11 | 0–3,071 | Clear | [step 3] |
| **Snow** | 12–19 | 3,072–5,119 | White road; steering less responsive [manual] (not yet measured) | [step 3] |
| **Dusk** | 20–27 | 5,120–7,167 | Clear road, the sky darkening | [step 3] |
| **Night** | 28–35 | 7,168–9,215 | Tail lights only, **at every depth** | [step 3] |
| **Fog** | 36–43 | 9,216–11,263 | **Cars at depth 4.0 and beyond aren't drawn**: half the road | [step 3] |
| **Night** | 44–47 | 11,264–12,287 | As before | [step 3] |
| **Dawn** | 48–51 | 12,288–13,311 | Visibility back; daybreak ends the day | [step 3] |

The community order was wrong (it put fog before night) and nobody published lengths.
The schedule is fixed, as the manual's "get to know the timing" implied. The warning tone
is a beep (AUDC 4, AUDF 12) every 64 frames from about 33 s before daybreak, heard only
when the quota isn't met. **[step 3]**

### 2.5 What the designer says wins

Larry Miller's tips, from the manual. **[manual]** These are the closest thing this
project has to Pac-Man's ghost-targeting rules, and each one maps onto a loop:

| Tip | Loop | What it becomes |
|---|---|---|
| "Pace yourself… **go only as fast as it takes** to pass the required number of cars each day." | Strategy | A target pass rate from the quota and the time left, not maximum speed |
| "If you can choose between steering into the side of the road or hitting another car, **always steer into the roadside**." | Tactics | The roadside is a cheap escape; a car is an expensive one |
| "It's always better to **go around diagonally paired cars** than to squeeze between them. If you must squeeze, keep your speed **just above theirs**." | Tactics | A gap-scoring rule and a speed-matching rule |
| "If you approach a group of cars that are really blocking the road — **slow down**. Let them disappear back into the distance… When you meet up with these cars again, they will probably have changed their positions." | Both | Strategy decides that dropping back is affordable; tactics executes it |
| "Slow down on the ice and keep your eyes on the patterns of cars in the distance. Drive defensively, since the other cars will not get out of your way." | Strategy, snow | Snow posture: lower speed, look further ahead |
| "The fog will really test your reflexes. You'll need to **slow down** and develop a **rapid steering response** to make up for the limited visibility." | Strategy, fog | Fog posture: lower speed, react sooner |

Community guides add: **bank cars early in the clear daytime, when traffic is light**,
and use the run-up to dawn to recover. **[FAQ]**

### 2.6 What is known about the RAM

The 2600 has **128 bytes of RAM, at `$80`–`$FF`**, and **no video RAM**: the picture is
drawn from registers, line by line, as the beam scans. So everything the game knows
lives in those 128 bytes, and **there's no tilemap to fall back on**. Pac-Man read its
dots from video RAM; nothing like that exists here.

Two independent projects have already read Enduro's RAM. Their claims are a head start,
not a result:

| Address | Claim | Source |
|---|---|---|
| `$AB`, `$AC` | **Cars left to pass**, as BCD: `$AC` hundreds, `$AB` tens and units | [ALE] **[spike]** |
| `$AD` | **Day** (the ALE calls it level); 0 before the race starts | [ALE] [OCAtari] **[spike]** |
| `$AF` | **Game over** when it reads `$FF`, but it is **also `$FF` in attract mode**; `$01` just after Reset, `$00` while racing | [ALE] **[spike]** |
| `$96` | **Speed**: rises with the button, falls with brake, holds when released; 6 is the slowest a running car goes; a car crash drops it to 6 for ~2 s | **[step 2]** |
| `$A3` | **Collision**: 0 clear; bit 7 car crash, bit 6 roadside; bit 4 the side; low nibble a countdown | **[step 2]** |
| `$B1` | **Day clock**: steps down every 256 frames, 52 steps a day (12 values skipped after step 27); top bits advance per day | [ALE] **[step 3]** |
| `$B0` | **Frame timer** under the clock. Frames left = (51 − step) × 256 + `$B0` + 1, exact | **[step 3]** |
| `$9B`–`$A1` | **Car slots**, nearest first; bit 4 clear centre lane, else bit 0 right/left | [OCAtari] **[step 3]** |
| `$BB` | **Scroll**: 0–120 in steps of 8, wrapping at 128; depth = slot + `$BB`/128 (step 4 corrected /256) | [OCAtari] **[step 3]** |
| `$B8` | **Traffic speed** on the scale of `$96`: 24, 31, 38, 41, 44, 45, 46 on days 1–7; traffic approaches only when you're faster | **[step 4]** |
| `$A2` | **Road curve**: `$00` straight, `$32` and `$CD` the two ways; drifts the car ~0.075 a frame | **[step 4]** |
| `$AE` | **Player x**: signed offset from the road centre, left positive, about −26..+24; curves drift it | [OCAtari] **[step 2]** |
| `$A2` | "Changes depending on turn": probably road curvature | [OCAtari] |
| `$B4` | Player vertical offset | [OCAtari] |
| `$EA` | Player's Y during a crash animation | [OCAtari] |

OCAtari indexes RAM from `$80`, so its `ram[45]` is `$AD`; the two sources agree on the
day byte, which is mildly encouraging. **Not found yet:** speed, the phase or
time-of-day counter (`$B1` is the candidate), each car's lateral position, the trophy
flag, and the random number generator.

No commented disassembly of Enduro turned up. If one exists, it changes step 3 from
probing to checking.

---

## 3. How this differs from Pac-Man

| | Pac-Man | Enduro |
|---|---|---|
| **Goal** | Maximise score | **Pass a threshold:** reach day 5. Success is binary |
| **Losing** | Three lives, one per collision | **No lives.** Collisions cost time; you lose only by missing a quota at daybreak |
| **Control** | Hold one of 4 directions; turns happen at junctions | **Continuous:** steer every frame, and set a sticky speed |
| **When to decide** | At decision points (~185 a game) | **Every frame** for the driver; at **phase changes** and pacing checkpoints for strategy |
| **The map** | A fixed maze, read once | A road that curves, with cars in 7 depth slots |
| **What changes over a game** | Level: ghost speed, frightened time | **Phases within each day** (handling and visibility) **and** days (traffic speed and spread) |
| **Hardware** | Arcade Z80, video RAM tilemap | **2600 6502, 128 bytes of RAM, no video RAM** |
| **Game length** | Minutes, open-ended | **Four days to the badge** (14 min 47 s), fixed by the clock |
| **Information** | RAM and screen show the same things | **RAM may show cars the screen hides** in fog and at night (§5.3) |

### 3.1 The dual loop, keyed by phase

Pac-Man's best result was **the slow loop picks the goal, and code carries it out**.
Enduro fits that shape, and the phases give the slow loop a natural schedule:

| Loop | Owner (first) | Cadence | Job |
|---|---|---|---|
| **Strategy** (Goal Loop) | code, later Jev | **at each phase change**, plus pacing checkpoints (~every 10 s) | Choose the **posture** for this phase: target speed, how far ahead to look, minimum gap, roadside willingness, when to drop back. Track the **quota pace**: cars left against time left, and how much surplus to bank before snow and fog |
| **Driving** (Tactical Loop) | code | **every frame** (60 Hz) | Pick a gap, steer to it, hold the target speed, dodge, prefer the roadside to a car, match speed when squeezing through |

**What a posture is.** A small, typed record, the counterpart of Pac-Man's `Goal`:

```
Posture(
  target_speed,       # what the driver holds when the way is clear
  lookahead_slots,    # how many of the 7 depth slots to plan around
  min_gap,            # narrowest gap the driver will thread
  squeeze_margin,     # speed above the cars it squeezes between
  roadside_ok,        # whether to use the shoulder as an escape
  drop_back_when,     # how blocked the road must be before slowing to reshuffle
)
```

The strategist picks one per phase, and adjusts it at checkpoints if the pace slips. The
driver never sees the quota or the clock; the strategist never steers.

**Why phases are the right schedule.** The phases change the two things the driver
depends on most: **handling** (snow) and **visibility** (night, fog). Each phase needs a
different posture, and the transitions are discrete and readable from RAM. A model only
has to answer when something has actually changed, which is the property that made
Jev's ~200 ms affordable in Pac-Man.

**The pacing arithmetic is not judgement.** "Cars left ÷ time left" is a division.
Pac-Man found that goal choice over exact facts was close to arithmetic, and that the
code control repeatedly matched or beat the model. Expect the same here, and build the
code strategist first precisely so that the comparison exists.

### 3.2 What carries over from Pac-Man

- The **Lua bridge**: MAME autoboot script ↔ Python over TCP, newline-delimited JSON.
  Lua does I/O only; Python decodes everything.
- The wait mechanisms (`block` / `pause` / `realtime`), and the trap that the frame
  notifier keeps firing while paused.
- **`AgentRunner`**: triggers, coercion, validation, failure handling, timing.
  `Trigger.EVERY_FRAME` becomes the driver's trigger, and a new `Trigger.PHASE_CHANGE`
  becomes the strategist's.
- The **two-loop structure** from `jev-planner` / `code-planner`, including the async
  plan call, plan lag accounting and discarded-plan counting.
- **Capability gating:** an agent can't launch until the facts it depends on are
  verified.
- The **probe method:** identify addresses by behaviour, require cross-run agreement,
  use controls to rule out confounders, never break a tie by address order.
- **Out-of-process agents** over the same wire protocol.
- The **recorder** (JSONL, outcomes filled in afterwards) and **`eval`** (matched seeds,
  bootstrap intervals, required sample size, parallel unthrottled workers, resume).
- `runs/` layout, `doctor`, `mock-handshake`, `clean`, and a `deaths` counterpart
  (§6.3).
- **Lessons, in particular:** the seed doesn't vary a lockstep game on its own (§6.2);
  a code control is not optional; a change to shared code invalidates the table it
  touches.

### 3.3 What doesn't carry over

- **The decision-point trigger.** There are no junctions. The driver acts every frame.
- **Static geometry.** There's no maze to freeze. The road curves, and the curve is
  state.
- **Reading position from a tile.** There's no grid; car positions come from slot bytes
  that need decoding into lanes.
- **Score as the objective.** The badge is a threshold. Score (odometer) is secondary
  and mostly a by-product.

---

## 4. Emulator

| | MAME (`a2600`) | ALE (Stella core, `ale-py`) | Stella |
|---|---|---|---|
| Accuracy | Adequate, unverified for Enduro | **Stella's core**, the 2600 reference | **Reference standard** |
| Scripting | **Lua: reads RAM, sets inputs, frame-exact** | **Python API:** RAM, actions, save/restore state, frame-exact | Debugger only; no scripting |
| Real time | Built in (`realtime` mechanism) | Python would have to pace frames to the wall clock | Interactive only |
| Throughput | Unthrottled, measured in step 0 | **Thousands of frames per second** **[inferred]** | — |
| Video | `-aviwrite`, snapshots | Frame grabs | Interactive |
| Reuse from Pac-Man | **Almost everything** | Agents, eval and recorder; a new environment layer | Nothing |
| Already installed | **0.289, with the `a2600` driver** | No | No |

**Decision: MAME first, as in both sibling projects,** because the bridge, the wait
mechanisms and the realtime contest all carry over. ALE comes into the spike as a
**reference**: its Enduro code already names three addresses, and comparing RAM between
MAME and a Stella core on the same inputs is a cheap accuracy check.

**Keep ALE in mind as the eval engine** if unthrottled MAME is too slow for the sample
sizes in §6.4. The agents don't care which emulator produced a `GameView`, so this is a
change to the environment layer, not a rewrite.

**You need to supply** the Enduro cartridge image. MAME loads it as a cartridge for the
`a2600` system; the 2600 has no BIOS. Like the other ROMs, it goes in a gitignored
`roms/` directory.

---

## 5. The agent

### 5.1 What a driver sees

A `GameView`, built in Python from decoded RAM, never from the raw packet:

| Field | |
|---|---|
| `frame` | emulated frame number |
| `day`, `phase` | which day (1-based) and which phase |
| `time_left` | frames until daybreak, once the clock byte is verified |
| `cars_left` | the quota counter |
| `speed` | the player's speed, once found |
| `player_x` | lateral position on the road |
| `road_curve` | current curvature |
| `cars` | per depth slot: present, lane or x, and whether it's **visible** (§5.3) |
| `crashed` | in a collision or recovering from one |
| `trophy` | day ≥ 5: the trophy is on screen |
| `raw` | escape hatch |

### 5.2 Capabilities

| Capability | What it is | Unlocks |
|---|---|---|
| `quota` | cars left, day, game over | anything that knows it can lose |
| `clock` | time left in the day, phase | pacing; the strategy loop |
| `player` | lateral position, speed, crash state | the driver |
| `traffic` | car slots decoded to lane and depth | dodging |
| `curve` | road curvature | steering through bends |
| `handling` | measured steering response per phase (§7, step 5) | snow driving |
| `visibility` | measured visible depth per phase (§5.3) | the player's-eye view |
| `trophy` | day 5 reached: the day byte, plus the trophy icon in a snapshot | the definition of done |

### 5.3 Fog and night: what the agent is allowed to see

**Decided: the player's-eye view is the headline.** Every badge claim is made in it.

On screen, fog hides distant cars and night shows only tail lights. **RAM may still hold
every car in every slot.** If it does, an agent reading RAM can see through the fog, and
**fog stops being hard**. That would leave snow (handling) as the only phase that tests
anything.

The RAM view is kept only as an ablation, to measure what seeing through the fog is worth:

| View | What the driver gets | Use |
|---|---|---|
| **Player's-eye** | Car slots beyond the phase's **measured visible depth** are masked out, and at night only what tail lights convey | **The headline condition.** A badge earned this way is a badge a human could earn |
| **RAM** | Every slot, every phase | An ablation: what is seeing through the fog worth? |

Visible depth per phase is **measured, not guessed**: render frames from the emulator,
note the furthest slot whose car is actually drawn, and freeze it as a table with a
verification test, the way Pac-Man froze its maze.

**Measured in step 3:** RAM does keep the far cars in fog, so the question stands. The
player's-eye view masks depth ≥ 4.0 in fog and nothing else; night draws tail lights at
every depth, so position and lane stay visible (`game/traffic.py`, `VISIBLE_DEPTH`).

### 5.4 The ladder

Each rung is a deliberate comparison with the one below it. **Both loops are code until
the code strategist has been measured.**

| Rung | Strategy | Driving | Question it answers |
|---|---|---|---|
| `idle` | — | presses start, nothing else | Does the harness end a game cleanly on a missed quota? |
| `full-throttle` | — | holds FIRE, never steers | How far does pure speed get before collisions eat the quota? |
| `random-steer` | — | throttle plus random steering | The blind baseline (Pac-Man's `random-walk`) |
| `dodger` | fixed speed | gap-picking, roadside escape | Is tactics alone enough for day 1? |
| `paced-dodger` | quota pace only, one posture all day | `dodger` | Does Miller's "only as fast as it takes" pay? |
| **`phase-strategist`** | **a posture per phase, plus pacing and banking** | `dodger` plus handling and visibility models | **The control.** Does a phase-keyed strategy earn the badge? |
| `phase-strategist-ram` | same | same, with the RAM view | What is seeing through the fog worth? |
| `jev-strategist` *(later)* | **Jev picks the posture** at phase changes and checkpoints | same driver | Does a model beat the code control at matched latency? |

`phase-strategist` starts with a hand-written posture table, one row per phase, from §2.5
and from measurement. Tuning that table, phase by phase, is most of the work on the
code side. That's what §6.3's phase drills are for.

**The Jev rung is configuration, not construction** if the loops are built right: the
same driver, the same `Posture` schema as the model's output, the same async plan call
and lag accounting as `jev-planner`. The prompt carries the phase, the day, the pace, and
the recent record of the current phase (collisions, cars gained and lost). Pac-Man's
throttle experiment showed that latency, not judgement, made most of the difference
between models. Because Enduro's strategy decisions are rare and the driver keeps
working while a plan is pending, latency should matter less here. That's a hypothesis,
and `eval` measures it.

---

## 6. Measurement

### 6.1 Metrics

- **Badge rate**: the share of games that earn the trophy. The headline. Binary, so it
  gets a binomial interval (Wilson) as well as the bootstrap.
- **Days completed**: distribution per agent. Moves on far fewer games than the badge
  rate, so it's the early signal.
- **Quota margin at daybreak**: cars to spare (or short) on each day. A day passed by 2
  cars and a day passed by 120 are very different agents.
- **Per phase**: cars gained, cars lost to being passed, collisions per minute,
  roadside contacts, time spent below target speed.
- **Where the day was lost**: for every failed game, which phase cost the most cars
  against plan (§6.3).

### 6.2 Reproducibility

Pac-Man's lockstep run produced **10 distinct games from 100 seeds**: the emulated game
doesn't depend on the seed unless something feeds the seed in. Enduro's random number
generator is probably driven by frame counts and input timing **[inferred]**, so the
same will happen here.

**Build the perturbation from day one:** a seeded number of idle frames before pressing
Game Reset, plus a seeded opening steer. Then check, as an acceptance test, that N seeds
produce N distinct games, by hashing the car-slot sequence over the first minute.

### 6.3 Phase drills and failure attribution

Five days is a long game, and snow and fog arrive only once a day. Measuring a snow
posture by playing whole games would waste most of every run on phases that don't
matter to the question.

**Phase drills:** save the machine state at the start of each phase on each day, from a
pool of games, and run an agent from those states for just that phase. Score: cars
gained against plan, collisions. That turns "is this snow posture better?" from hundreds
of 20-minute games into hundreds of 30-second drills. Whole games remain the final test,
because a drill can't capture a deficit carried in from the phase before.

MAME supports save states from Lua **[inferred: check the API in 0.289]**; ALE has
`cloneState` / `restoreState`. The seeded perturbation has to apply after a restore too,
or every drill from one state is the same drill.

**Failure attribution**, the counterpart of Pac-Man's `deaths`: for each lost day,
compare cars gained per phase against the pace plan, and name the phase that lost the
most. Aggregated across games, it says where the work is. Expect snow and fog to
dominate; if they don't, that's the finding.

### 6.4 Sample sizes

A badge-rate difference is a difference in proportions. Near 50%, resolving a gap of
`d` needs roughly `4 / d²` games per arm: about **180 games** to separate 60% from 75%,
about 45 for 50% against 80%. With five days per game, throughput decides whether that is
an afternoon or a week. Measure unthrottled game length in step 0. This is the main
reason ALE stays on the table (§4).

---

## 7. Build order

Each step has a concrete definition of done, as in the sibling projects.

0. **Spike: emulator and determinism.** ✅ Done; see [`spike/RESULTS.md`](spike/RESULTS.md).
   One day = 13,312 frames, ~10 s unthrottled; 30 seeds → 30 distinct games.
   - MAME's `a2600` boots Enduro, and pressing Game Reset (or FIRE) starts a race.
   - Lua reads `$80`–`$FF` through the main CPU's program space, and the ALE's three
     addresses behave as claimed: `$AD` reads 1 on day 1, `$AB`/`$AC` count down from
     200 in BCD, `$AF` reads `$FF` at game over.
   - Joystick left/right/back and the button can be driven from Lua, re-applied every
     frame.
   - Unthrottled speed: frames per second, and the wall-clock time of one full day.
   - Determinism: identical inputs give identical RAM traces; the perturbation gives
     distinct games.
   - Optional: the same inputs in ALE produce the same RAM as in MAME.
1. **Port the bridge and the handshake.** Steering moves the player, the button changes
   speed, RAM change tallies prove emulation is running, and `mock-handshake` works with
   no ROM. ✅ Done: `enduro-agent handshake` passes in block, pause and
   realtime (1.9 s headless, unthrottled). Lockstep runs are identical across mechanisms
   and window modes. Coast held `$96` exactly for 60 frames (sticky speed). Speed also fell
   during acceleration and steering (collisions?), and `$AE` drifts back while a steer is
   still held: both are for step 3.
2. **The race state machine:** attract → racing → crash/recovery → quota met → day
   change → game over. Verified by watching the transitions happen in RAM across a
   whole game played by `full-throttle` and `idle`. ✅ Done: `game/race.py`, and
   `enduro-agent play` with `idle`, `full-throttle` and `random`. 38 whole games ended
   cleanly with zero anomalies. The quota-met and day-change transitions were seen only in
   a game whose quota was poked to 3, because no policy yet passes 200 cars.
3. **RAM map, by probe:**
   - Confirm the quota, day and game-over bytes; find **speed** (hold the button, then
     brake), **player x** (hold left, then right), and the **crash flag**.
   - Find the **clock** and the **phase**: check `$B1`, record a full day, and **freeze
     the phase schedule** (which frame each phase starts on, and whether it's the same
     every day) as a table with a verification test.
   - Decode the **car slots** into depth and lane: correlate slot bytes with rendered
     frames, as Pac-Man fitted its tile mapping.
   - Find the **trophy**: play (or restore) to the end of day 5, then record which RAM
     bytes change and the TIA write sequence of the congratulatory tune. Freeze the
     tune's signature as a test fixture.
   - **Visible depth per phase** (§5.3): from rendered frames.
   - Whether **being passed adds back to the quota**.

   ✅ Done. The badge is reaching day 5 (§2.2). Phases, clock, car slots, visible
   depth and the trophy are decoded and pinned by fixtures: seven assisted days of clock
   bytes and 3,887 screen observations of occupied slots. Day-phase slot occupancy
   matched the cars drawn in 97% of snapshots.
4. **Driver, clear weather:** `dodger` completes day 1 on most seeds. Collision geometry
   (how close is a hit) and car speed per day measured, not assumed. ✅ Done: 12/12 seeds
   meet day 1 from target speed 70; contact geometry, closing rate and traffic speed
   (`$B8`) are in `game/driving.py`. **First trophy:** seed 104 reached day 5 unassisted
   in the player's-eye view, photographed by a new bridge snapshot request. One game, not
   yet a rate (AGENT-LADDER §4.4).
5. **Handling model:** step responses per phase. Hold a steer for N frames and record
   `player_x`, in day and in snow, at several speeds. The driver uses the measured
   response in snow, so it doesn't steer as if the road were dry.
6. **The recorder and the eval harness:** per-frame inputs, per-decision records with the
   active posture, per-phase summaries, failure attribution, badge rate with intervals,
   phase drills from saved states. ✅ Partly: `enduro-agent eval` (matched seeds, badge
   rate with Wilson intervals, paired comparisons, resume). Not yet: per-phase summaries,
   failure attribution, phase drills. **First eval, 100 fresh seeds each, player's-eye
   view: `paced-dodger` 94% (88–97%), `dodger` 86% (78–91%), `margin-dodger` 1%.**
   The badge milestone's bar (step 7) is met by `paced-dodger`, without a phase
   strategist; see AGENT-LADDER §4.6.
7. **`paced-dodger`, then `phase-strategist`:** the posture table, pacing and banking.
   Tune snow and fog with drills, confirm with whole games.
   **Definition of done for the project's first milestone: `phase-strategist` earns the
   badge in the player's-eye view, with a trophy screenshot saved to the run directory,
   and a badge rate measured over enough seeds to quote an interval.**
8. **The RAM-view ablation.** One comparison, matched seeds.
9. **Jev in the strategy loop:** `jev-strategist`, realtime, against `phase-strategist`
   on the same seeds. Then a throttled control, as Pac-Man did, if the gap might be
   latency.

---

## 8. Concerns and risks

**The goal**
- **Detecting the badge** relies on the day byte and a trophy snapshot agreeing (§2.2).
  The snapshot check needs the bridge to take snapshots on request.
- **The badge may be easy or very hard for code**, and either is a legitimate finding.
  A frame-perfect driver with exact positions may coast through days 1–3; days 4–5, with
  faster and more spread-out traffic in snow and fog, are where it'll be decided.
  **[inferred]**
- **Seeing through the fog** (§5.3) could make the result meaningless if it isn't
  handled on purpose. That's why the player's-eye view is the headline, and why the
  visible-depth table has to be measured and tested rather than guessed.

**Facts**
- **The 200/300 quotas** come from the manual and match the ALE; one FAQ says 400 on day
  3. Verify.
- **The phase order is from community guides**, not the manual, and the phase lengths
  aren't published at all.
- **The RAM claims are second-hand**: one from an RL benchmark's reward code (well used,
  so probably right), one from an object extractor whose slot decoding contains
  hand-fitted constants.
- **Being passed** may or may not add to the quota. That changes how expensive a
  collision is, which changes every posture.

**Emulator and input**
- **MAME's 2600 accuracy for Enduro is unknown.** Stella is the reference. The ALE
  cross-check in step 0 exists for this reason.
- **RAM read mid-frame.** The 2600 updates game state during vertical blank. If the Lua
  frame callback lands in the middle of an update, some bytes will be torn. Check that
  multi-byte values (the BCD quota) are never read inconsistent.
- **Input timing.** Pac-Man had to re-apply inputs every frame. Assume the same.
- **Sticky speed** means an input bug shows up as a speed that drifts, not as a missed
  move. Log speed every frame from the start.

**Measurement**
- **Long games.** Five days is the minimum length of a successful game. Unthrottled
  speed and phase drills are what make proper samples affordable.
- **Lockstep gives identical games** without the perturbation (§6.2).
- **Drills aren't games.** A posture that wins its drill can still lose the day if the
  phase before it left a deficit. Whole games decide.

**Practical**
- **ROM supply.** The cartridge is copyrighted and not distributed. Same arrangement as
  the sibling projects.

---

## 9. Open questions

*Settled:* the badge means reaching day 5, where the trophy appears (§2.2); the
player's-eye view is the headline condition.

- **Realtime or lockstep for code agents?** Code is fast enough either way; lockstep is
  faster to evaluate. Realtime matters once Jev arrives.
- **Jev only, or other models too** (Haiku, local Ollama) for the strategy loop?
- **Odometer as a secondary score**, or ignored entirely once the badge is the goal?
- **ALE as the eval engine** if MAME's throughput is poor: acceptable, or MAME only?

---

## 10. Sources

**Game and rules**
- *Activision National Enduro Rules and Regulations* (1983 manual), scan via
  [regvault](https://api.regvault.org/api/v1/game/atari2600/94b92a882f6dbaa6993a46e2dcc58402/manual):
  controls, quotas, phases, the Roadbuster offer, and Larry Miller's tips
- [AtariAge — Enduro manual (HTML)](https://atariage.com/manual_html_page.php?SoftwareLabelID=163)
- [Enduro (video game) — Wikipedia](https://en.wikipedia.org/wiki/Enduro_(video_game))
- [Enduro FAQ by Andrew_Testa — GameFAQs](https://gamefaqs.gamespot.com/atari2600/584709-enduro/faqs/35485): collisions, fog extent, the 400-car claim
- [Enduro tips and strategies — activisionpatches.com](https://www.activisionpatches.com/enduro-by-activision-tips-tricks-hints-and-strategies/): phase order, banking early

**RAM**
- [ALE `Enduro.cpp`](https://github.com/Farama-Foundation/Arcade-Learning-Environment/blob/main/src/ale/games/supported/Enduro.cpp): `$AB`/`$AC` cars, `$AD` day, `$AF` game over, `$B1` time left (commented)
- [ALE Enduro environment](https://ale.farama.org/environments/enduro/): action set, quotas
- [OCAtari `ram/enduro.py`](https://github.com/k4ntz/OC_Atari/blob/master/ocatari/ram/enduro.py): car slots, drift, perspective
- [RAM bits info for Atari 2600 games — AtariAge forum](https://forums.atariage.com/topic/289360-ram-bits-info-for-atari-2600-games/)

**Emulators**
- [MAME Lua scripting](https://docs.mamedev.org/luascript/index.html)
- [Arcade Learning Environment](https://ale.farama.org/)

**Sibling projects**
- [`../agentic-pac-man`](../agentic-pac-man): `ARCHITECTURE.md`, `AGENT-LADDER.md` (the
  dual loop, §9.8 onwards), `DESIGN.md`
- [`../agentic-intellivision-utopia`](../agentic-intellivision-utopia): `PLAN.md`
