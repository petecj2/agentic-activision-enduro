"""The eval harness's statistics and bookkeeping (no emulator)."""

from __future__ import annotations

import json
import random

from agentic_enduro import evaluate
from agentic_enduro.evaluate import Arm


def game(days_completed: int, crashes: int = 2, anomalies=()):
    return {"days_completed": days_completed, "day_reached": days_completed + 1,
            "ended": "game_over", "anomalies": list(anomalies), "wall_s": 10.0,
            "days": [{"crashes": crashes}] * (days_completed + 1)}


def test_arm_labels_round_trip():
    arm = Arm.parse("dodger:target_speed=90,ram_view=true")
    assert arm.params == (("target_speed", 90), ("ram_view", True))
    assert arm.label == "dodger[target_speed=90,ram_view=True]"
    assert Arm.parse("paced-dodger").label == "paced-dodger"


def test_wilson_interval():
    lo, hi = evaluate.wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60
    assert evaluate.wilson(0, 10)[0] == 0.0 and evaluate.wilson(10, 10)[1] == 1.0


def test_badge_is_four_days_completed():
    s = evaluate.stats("x", {1: game(3), 2: game(4), 3: game(6)}, random.Random(0))
    assert s.badges == 2 and s.n == 3


def test_paired_comparison_counts_discordant_seeds():
    a = {s: game(3) for s in range(10)}
    b = {s: game(4 if s < 7 else 2) for s in range(10)}
    p = evaluate.pair("a", "b", a, b, random.Random(0))
    assert (p.only_a, p.only_b, p.n) == (0, 7, 10)
    assert abs(p.badge_diff - 0.7) < 1e-9


def test_resume_skips_finished_games(tmp_path):
    arm = Arm("dodger")
    d = tmp_path / arm.label / "seed-5"
    d.mkdir(parents=True)
    (d / "summary.json").write_text(json.dumps(game(4)))
    assert evaluate.done(tmp_path, arm, 5)["days_completed"] == 4
    assert evaluate.done(tmp_path, arm, 6) is None
    (d / "summary.json").write_text(json.dumps({**game(1), "ended": "error"}))
    assert evaluate.done(tmp_path, arm, 5) is None   # errors are replayed


def test_report_renders():
    results = {"a": {s: game(3) for s in range(5)}, "b": {s: game(4) for s in range(5)}}
    text, data = evaluate.report(results)
    assert "badge rate" in text and "b vs a" in text
    assert data["arms"]["b"]["badges"] == 5
