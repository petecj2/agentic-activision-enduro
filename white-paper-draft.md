# Agentic Enduro
A story about reflexes, and about when not to use a model

## Introduction

[Agentic Pac Man](../agentic-pac-man/samples/white-paper-draft.md) was a story about three
things every agent has to get right: latency, correctness and context. Pac-Man punishes
all three, and its best agent needed a planner and a fast executor working together.

Activision's *Enduro* (1983) is a useful second case because it is lopsided. It is a
five-day endurance race on an Atari 2600: pass 200 cars on the first day and 300 on
every day after, before daybreak, while the road turns to snow, then dusk, night and fog.
There are no lives. Collisions cost time, and the only way to lose is to reach the end of
a day with cars still to pass. Last until day 5 and the game puts a trophy on the
screen. In 1983 you photographed your TV and mailed the picture to Activision, and they
sent back a patch making you a member of the Roadbusters.

That trophy was the goal of this project: an agent that earns the Roadbuster badge,
reliably, by reading the game's memory rather than its pixels, and seeing only what a
player would see.

The finding is short. **When a game puts a premium on reaction time and little on
strategy, a deterministic agent is better than one that involves a language model at
all.** The agent that won, `paced-dodger`, has no model in it. What it has is near-perfect
eyesight and reaction time, and exact command of four controls: steer left, steer right,
accelerate, brake. For this task that is all that's needed, and it is best served by
code.

## Methodology

### MAME, Lua, and 128 bytes

The harness is Pac-Man's, carried over: MAME runs the game, a Lua script inside MAME
ships the machine's state to Python over a socket every frame, and Python sends back what
to hold on the joystick. Lua does I/O only. Everything is interpreted in Python, where it
can be tested.

The 2600 made one thing simpler and one thing harder. Simpler: it has 128 bytes of RAM
and no video memory, so every frame carries the machine's entire state. Harder: nothing
in those 128 bytes is labelled. Before an agent could drive, the project had to find out
what each byte meant, by probing it. The findings, each checked against the screen:

- **The day is a fixed 13,312-frame clock** (3 min 42 s), and two bytes give the exact
  frames left. Meeting the quota early doesn't end the day; it **latches** the counter at
  zero, and nothing more can be lost until daybreak.
- **The phases run to a fixed schedule, identical every day:** day, snow at 51 s, dusk at
  85 s, night at 119 s, fog at 154 s, night again, dawn at 205 s. The community guides
  had the order wrong.
- **Seven bytes hold the traffic,** one car per depth slot, with its lane. A scroll byte
  turns slot numbers into a continuous distance.
- **Fog hides every car more than four slots ahead,** but the memory still holds them. So
  the agent is given a **player's-eye view**: cars the screen doesn't draw are masked out.
  Without that, an agent reading memory sees through fog that a human can't, and the
  badge would mean less.
- **The trophy appears when day 5 begins,** after four quotas and 1,100 cars, not when day
  5 ends. Research agreed, and so did the screen: day 4 opens with a car icon beside the
  counter, day 5 with a trophy.

What the agent receives each frame looks like this:

```
{"day": 4, "cars_left": 212, "frames_left": 4096, "phase": "fog",
 "speed": 88, "player_x": -16, "collision": "none",
 "cars": [[1.6, "right"], [2.4, "centre"], [3.7, "left"]]}
```

Each car is `[depth in slots, lane]`, and in fog nothing beyond depth 4 is listed.

### Measuring

Each game is seeded: a seeded wait before Game Reset and a seeded opening steer make
every seed a different race, and the same seed the same race, so agents can be compared
on identical traffic. The comparison that matters ran **100 seeds per agent**, on seeds
the agents were never tuned on, and reports the **badge rate**: the share of games that
reach day 5, with a 95% interval. The emulator runs unthrottled in lockstep, about 1,400
frames a second, so a day takes about ten seconds and 300 games take 38 minutes.

## The Ladder

Each agent was a deliberate step above the last:

| Agent | What it does | Games | Badge rate (95% CI) | Crashes a day |
|---|---|---|---|---|
| `full-throttle` | holds the accelerator, never steers | 5 | 0 (best day: 58 of 200 cars) | 31 |
| `random` | random steer and pedal | 39 | 0 (about one net car a day) | 12 |
| `margin-dodger` | steers to the lane whose nearest car is furthest away | 100 | 1% (0–5%) | 12.8 |
| `dodger` | rolls nine plans forward 1.5 s and keeps the best | 100 | **86% (78–91%)** | 2.5 |
| **`paced-dodger`** | `dodger`, at a speed set by the quota schedule | 100 | **94% (88–97%)** | **1.5** |

The last three were measured on the same 100 fresh seeds.

`full-throttle` taught the first lesson: speed was never the problem. It passed 113 cars a
day, enough for day 1's quota if it kept them, but crashed 31 times, and every crash
leaves the car at a crawl for over two seconds while 85 of those cars come back past.
**Every rung above it is a story about not crashing.**

`margin-dodger` steered away from the nearest car in each lane, and it was no use: about
2 days completed, one badge in a hundred games. When the crashes were sorted by what the
agent could see just before them, most were the same shape, a **trap**. A car ahead, a
second car alongside in the next lane, and the open lane on the far side of it. Looking
only at the nearest car in each lane, it drove into them over and over.

`dodger` stopped reacting and started planning. Thirty times a second it tries every
combination of three lanes and three pedal policies (keep accelerating, hold speed,
drop back below traffic), rolls each forward 90 frames using the game's measured physics,
and keeps the plan that doesn't crash and gets furthest. It sees a trap forming while
there is still a way out. That one change moved the badge rate from **1% to 86%**, and on
no seed did the old agent get the badge and the new one miss it.

`paced-dodger` adds the only strategy in the project: drive fast when behind a
straight-line schedule for the day, a little slower when ahead, and **once the quota is
met, cruise at the speed of traffic**, because nothing more can be lost until daybreak.
It reached day 5 in **94 games of 100**, and its best game completed seven days.

## What Won: Eyes, Reflexes, and Four Controls

Strip `paced-dodger` down and there are three parts.

**Eyesight.** Every frame it knows the exact distance and lane of every car the player
can see. It never misjudges a gap, never loses a car against the scenery, never confuses
a tail light at night with something else. This is not superhuman sight, since fog hides
from it exactly what it hides from a person. It is *perfect* sight of what is there.

**Reaction time.** It decides every second frame, 33 milliseconds, and each decision is
a full look ahead: nine plans, each simulated a second and a half forward. That's about
270 simulated futures a second, every second of a 15-minute race, without a slow one.

**Command of the controls.** Steering, acceleration and braking were each measured, not
assumed. Steering moves the car 0.23 to 0.57 of a unit a frame, faster at speed. The
accelerator adds 0.25 a frame below speed 40 and 0.12 above 50. The brake takes away 0.8.
Traffic closes at a rate set by your speed minus its own, and the game raises the
traffic's speed every day (24 on day 1, 46 by day 7). A crash happens when the car ahead
reaches a measured depth while you are inside its lane's measured band of positions. The
planner simulates with those numbers. It is right about the physics because the physics
was measured.

And the strategy? **Two speeds and a cruise.** Even that was a refinement, not a
necessity: against the same driver at a fixed speed, pacing added 8 points of badge rate
(86% to 94%), and over 100 games that is not yet distinguishable from no difference (the
interval runs from −1 to +17). Almost all of the result is eyes and reflexes.

## Why Not a Model

The project planned a model rung. The plan was to put Jev, the agent that did best in
Pac-Man's planning loop, in charge of choosing a driving posture for each phase of the
day, and compare it with a hand-written version on the same seeds. It was never built,
because by then there was nothing left for it to decide. The argument that it would not
have helped comes from the arithmetic of the game and from latencies measured in the
Pac-Man project.

**The reaction window is shorter than a model's latency.** At the top speed `paced-dodger`
uses, a car that comes out of the fog reaches you in **19 to 24 frames**, about 0.35
seconds. Moving one lane takes **26 frames.** In fog, then, the escape has to start on the
frame the car appears, or the agent has to have slowed down already. For comparison:

| | latency | frames at 60 Hz | fraction of the fog window |
|---|---|---|---|
| `paced-dodger` | well under one frame | < 1 | — |
| Jev (Pac-Man, typed output) | 179 ms | ~11 | about half |
| Claude Haiku 4.5 (Pac-Man, median) | 558 ms | ~33 | more than all of it |

A model in the driving loop would arrive after the crash. Even a fast one would spend half
the window thinking about a manoeuvre that needs all of it.

**The strategy is too thin to need judgement.** Pac-Man's two-loop design worked because
the slow loop had something real to choose: which region of the maze to clear next,
weighed against ghosts that hunt you. Enduro's equivalent choice is how fast to drive,
and it turned out to be a straight line and a comparison. A model could be asked, at each
phase change, whether to drive faster or slower. But the measured value of the entire
strategy layer is a few points of badge rate, smaller than the noise of 100 games, and a
model consulted to make that choice is answering a question whose answer is arithmetic.

**And it would cost something to ask.** The badge takes about 27,000 driving decisions.
In Pac-Man, a per-decision Haiku agent cost $0.22 for a game of a few dozen decisions.
At that rate a model in Enduro's driving loop would cost tens of dollars a game, for a
result the code gets for nothing, and gets within a frame.

This isn't an argument against language models. It's an argument about **where the
uncertainty lives.** In Enduro, every fact that matters is in 128 bytes of memory, the
physics can be measured exactly, and the hard part is acting on it fast enough. There is
almost no uncertainty left for judgement to resolve. Pac-Man was closer to the line: its
best agent also had no model in it, but there the model's planning added real value over
weaker executors. Enduro is past the line.

## The Progress Was in the Measurements

As in Pac-Man, most of the gains came from correcting what the agent believed about the
game, not from cleverer choices:

- **A scroll byte read on the wrong scale.** It wraps at 128, not 256, so every distance
  was off by up to half a slot until the closing rates came out as nonsense and gave it
  away.
- **Collision zones measured too narrowly,** by a probe whose own steering blurred them.
  Re-measured from cars that actually passed through the contact zone, the centre lane
  turned out to be only four units wide, and the agent's chosen position had been sitting
  on the edge of the next lane's danger zone.
- **A stalemate.** Boxed in at traffic speed, with a car ahead and another alongside, all
  moving at one speed, nothing ever changes relative to anything else. The planner held
  station for an entire in-game day. The cure was the manual's own advice ("slow down…
  let them disappear back into the distance"), plus valuing open road ahead, so that
  dropping back to cross behind a car scored as the escape it was.
- **A fix that caused the fault it fixed.** A rule forcing a drop back after a second
  without progress counted its own drop back as no progress, and fired forever. Removing
  it was the fix.

Each was found the same way: replay a failed game through the planner, frame by frame,
and print what it believed against what happened.

## What Three Games Could and Couldn't Say

The trial before the eval was three games each, and `paced-dodger` earned the trophy in
all three. That was true and not useful. A hundred fresh seeds put it at 94%, and the
three-game trial also showed `paced-dodger` well ahead of `dodger`, where a hundred games
say the gap is 8 points and not yet resolved. To settle a difference that size would take
about 300 games a side. The Pac-Man project's lesson held here too: **the sample sizes
that feel sufficient while building an agent aren't sufficient to judge it.**

## Where It Stands

An agent with no language model reaches day 5 of *Enduro*, and the trophy a 1983 player
photographed, in **94% of games**. It does it in the player's-eye view, with no help,
crashing about one and a half times a day. Its best game completed seven days. Everything
in it is measured physics, a 1.5-second lookahead run thirty times a second, and a pacing
rule a person could write on an index card.

**The general claim:** when success depends on reacting within a fraction of a second to
facts that can be read exactly, and the strategy above that is shallow, the right
architecture is deterministic. A model adds latency where time is scarcest, and judgement
where there is little to judge. Pac-Man had enough strategy to make a model worth
considering, and even there the best agent didn't use one. Enduro has almost none.

What's left is at the edge of the agent's reflexes, not its judgement. Most of its games
now end on **day 7**, where traffic is at its fastest, and the next open question is
**how much of the fog it is really fighting**. The same agent given the cars the fog
hides, on the same seeds, would measure what perfect information is worth when reflexes
are already near perfect.
