"""Compare agents over many games on matched seeds: the badge rate, with intervals.

Every agent plays the same seeds, so the seed's traffic is held fixed and
differences are the agents'. Each game runs in its own MAME and its own process
(the lookahead planner is CPU-bound Python, which threads would serialise), and
writes ``<out>/<label>/seed-<n>/summary.json`` as it finishes, so an interrupted
eval resumes by skipping what is already there.

The report:

* **Badge rate**: games that reached day 5, with a 95% Wilson interval. This is
  the headline; it is binary, so it needs many games.
* **Days completed**: distribution and mean with a bootstrap interval. It moves
  with far fewer games, so it is the early signal.
* **Paired comparisons** on shared seeds: badge-rate difference with a paired
  bootstrap interval, the discordant seeds (badge for one agent and not the
  other), and the days-completed difference.
* **Integrity**: anomalies and errors, which should both be zero.
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config import BridgeConfig
from .game.race import TROPHY_DAY
from .play import play_game

#: Days completed that put the trophy on screen.
BADGE_DAYS = TROPHY_DAY - 1


@dataclass(frozen=True, slots=True)
class Arm:
    """An agent and its parameters: one column of the comparison."""

    agent: str
    params: tuple[tuple[str, Any], ...] = ()

    @property
    def label(self) -> str:
        if not self.params:
            return self.agent
        return f"{self.agent}[{','.join(f'{k}={v}' for k, v in self.params)}]"

    @classmethod
    def parse(cls, spec: str) -> "Arm":
        """``paced-dodger`` or ``dodger:target_speed=90,horizon=120``."""
        name, _, rest = spec.partition(":")
        params = []
        for item in filter(None, rest.split(",")):
            key, _, raw = item.partition("=")
            params.append((key, _coerce(raw)))
        return cls(name, tuple(params))


def _coerce(raw: str) -> Any:
    if raw.lower() in ("true", "false"):
        return raw.lower() == "true"
    for kind in (int, float):
        try:
            return kind(raw)
        except ValueError:
            pass
    return raw


# -- running -------------------------------------------------------------------


def _play_one(job: tuple[Arm, int, str, int]) -> tuple[str, int, dict]:
    arm, seed, out, max_frames = job
    cfg = BridgeConfig(window=False, speed=0, mechanism="block")
    game_dir = Path(out) / arm.label / f"seed-{seed}"
    result = play_game(cfg, arm.agent, seed, game_dir, max_frames=max_frames,
                       record_ram=False, params=dict(arm.params))
    return arm.label, seed, asdict(result)


def done(out: Path, arm: Arm, seed: int) -> dict | None:
    path = out / arm.label / f"seed-{seed}" / "summary.json"
    if not path.is_file():
        return None
    summary = json.loads(path.read_text())
    return summary if summary.get("ended") in ("game_over", "max_frames") else None


def run(arms: list[Arm], seeds: list[int], out: Path, *, workers: int, max_frames: int,
        progress=print) -> dict[str, dict[int, dict]]:
    """Play every (arm, seed) not already done; return all summaries."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "eval.json").write_text(json.dumps(
        {"arms": [a.label for a in arms], "seeds": [seeds[0], seeds[-1]],
         "max_frames": max_frames}, indent=2))
    results: dict[str, dict[int, dict]] = {a.label: {} for a in arms}
    jobs = []
    for seed in seeds:                 # interleave arms, so a partial run stays matched
        for arm in arms:
            prior = done(out, arm, seed)
            if prior is not None:
                results[arm.label][seed] = prior
            else:
                jobs.append((arm, seed, str(out), max_frames))
    total = len(jobs)
    progress(f"{sum(len(r) for r in results.values())} games already done, {total} to play")
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_play_one, j) for j in jobs]
        for n, fut in enumerate(as_completed(futures), 1):
            label, seed, summary = fut.result()
            results[label][seed] = summary
            badge = "TROPHY" if summary["days_completed"] >= BADGE_DAYS else ""
            progress(f"[{n}/{total}] {label} seed {seed}: day {summary['day_reached']}, "
                     f"{summary['days_completed']} completed {badge}")
    return results


# -- statistics ------------------------------------------------------------------


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap(values: list[float], rng: random.Random, reps: int = 4000,
              level: float = 0.95) -> tuple[float, float]:
    if not values:
        return (float("nan"), float("nan"))
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(reps))
    lo = means[int((1 - level) / 2 * reps)]
    hi = means[int((1 + level) / 2 * reps) - 1]
    return (lo, hi)


@dataclass
class ArmStats:
    label: str
    n: int
    badges: int
    badge_ci: tuple[float, float]
    days: Counter
    days_mean: float
    days_ci: tuple[float, float]
    crashes_per_day: float
    anomalies: int
    errors: int
    wall_s: float

    @property
    def badge_rate(self) -> float:
        return self.badges / self.n if self.n else 0.0


@dataclass
class Pair:
    a: str
    b: str
    n: int
    badge_diff: float                 # b - a
    badge_diff_ci: tuple[float, float]
    only_a: int                       # seeds where only a got the badge
    only_b: int
    days_diff: float
    days_diff_ci: tuple[float, float]


def stats(label: str, games: dict[int, dict], rng: random.Random) -> ArmStats:
    gs = list(games.values())
    days = [g["days_completed"] for g in gs]
    badges = sum(d >= BADGE_DAYS for d in days)
    day_records = [d for g in gs for d in g["days"]]
    crashes = sum(d["crashes"] for d in day_records) / max(1, len(day_records))
    return ArmStats(
        label=label, n=len(gs), badges=badges, badge_ci=wilson(badges, len(gs)),
        days=Counter(days), days_mean=sum(days) / max(1, len(days)),
        days_ci=bootstrap([float(d) for d in days], rng),
        crashes_per_day=crashes,
        anomalies=sum(len(g["anomalies"]) for g in gs),
        errors=sum(g["ended"] not in ("game_over", "max_frames") for g in gs),
        wall_s=sum(g["wall_s"] for g in gs) / max(1, len(gs)),
    )


def pair(a: str, b: str, ga: dict[int, dict], gb: dict[int, dict], rng: random.Random) -> Pair:
    seeds = sorted(set(ga) & set(gb))
    ba = [ga[s]["days_completed"] >= BADGE_DAYS for s in seeds]
    bb = [gb[s]["days_completed"] >= BADGE_DAYS for s in seeds]
    badge_d = [float(y) - float(x) for x, y in zip(ba, bb)]
    days_d = [float(gb[s]["days_completed"] - ga[s]["days_completed"]) for s in seeds]
    n = len(seeds)
    return Pair(
        a=a, b=b, n=n,
        badge_diff=sum(badge_d) / max(1, n), badge_diff_ci=bootstrap(badge_d, rng),
        only_a=sum(x and not y for x, y in zip(ba, bb)),
        only_b=sum(y and not x for x, y in zip(ba, bb)),
        days_diff=sum(days_d) / max(1, n), days_diff_ci=bootstrap(days_d, rng),
    )


def report(results: dict[str, dict[int, dict]], seed: int = 0) -> tuple[str, dict]:
    rng = random.Random(seed)
    arms = {label: stats(label, games, rng) for label, games in results.items()}
    labels = list(results)
    pairs = [pair(a, b, results[a], results[b], rng)
             for i, a in enumerate(labels) for b in labels[i + 1:]]

    width = max(len(label) for label in labels)
    max_days = max((max(s.days) for s in arms.values() if s.days), default=0)
    lines = [f"{'agent':<{width}}  {'games':>5}  {'badge rate (95% CI)':<22}  "
             f"{'days completed, mean (95% CI)':<30}  {'crashes/day':>11}  anomalies  errors"]
    for s in arms.values():
        lo, hi = s.badge_ci
        dlo, dhi = s.days_ci
        lines.append(
            f"{s.label:<{width}}  {s.n:>5}  {s.badge_rate:5.0%} ({lo:4.0%}-{hi:4.0%})        "
            f"{s.days_mean:4.2f} ({dlo:4.2f}-{dhi:4.2f})              {s.crashes_per_day:11.1f}  "
            f"{s.anomalies:9d}  {s.errors:6d}")
    lines.append("")
    lines.append("days completed -> games:")
    for s in arms.values():
        lines.append(f"  {s.label:<{width}}  " + "  ".join(
            f"{d}:{s.days.get(d, 0):>3}" for d in range(0, max_days + 1)))
    if pairs:
        lines.append("")
        lines.append("paired on shared seeds, second minus first (95% bootstrap CI):")
        for p in pairs:
            lo, hi = p.badge_diff_ci
            dlo, dhi = p.days_diff_ci
            sig = "  *" if lo > 0 or hi < 0 else ""
            lines.append(
                f"  {p.b} vs {p.a}: badge {p.badge_diff:+.0%} ({lo:+.0%} to {hi:+.0%}){sig}; "
                f"badge only {p.a}: {p.only_a}, only {p.b}: {p.only_b}; "
                f"days {p.days_diff:+.2f} ({dlo:+.2f} to {dhi:+.2f}); n={p.n}")
        lines.append("  * the interval excludes zero")
    data = {"arms": {k: {**asdict(v), "days": dict(v.days)} for k, v in arms.items()},
            "pairs": [asdict(p) for p in pairs]}
    return "\n".join(lines), data
