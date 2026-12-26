#!/usr/bin/env python3
"""agent-eval-gate — compare two AI agent eval runs and gate the release.

Pure Python standard library. No API keys, no network.

Input JSON shape:
{
  "baseline":  [{"id": "booking-1", "passed": true,  "score": 0.9,
                 "latency_ms": 820, "cost_usd": 0.004, "critical": false}],
  "candidate": [{"id": "booking-1", "passed": false, "score": 0.4,
                 "latency_ms": 910, "cost_usd": 0.005, "critical": true}]
}

Verdict rules (explainable, no black box):
- BLOCK  any critical case regressed (passed -> failed), or pass rate fell
         more than `max_pass_drop` points, or candidate is empty.
- HOLD   any non-critical regression, or latency/cost rose beyond limits,
         or cases are missing from the candidate run.
- SHIP   none of the above.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field


@dataclass
class GateConfig:
    max_pass_drop: float = 2.0        # percentage points
    max_latency_rise_pct: float = 25.0
    max_cost_rise_pct: float = 25.0


@dataclass
class GateReport:
    verdict: str
    reasons: list = field(default_factory=list)
    baseline_pass_rate: float = 0.0
    candidate_pass_rate: float = 0.0
    pass_rate_delta: float = 0.0
    baseline_avg_score: float = 0.0
    candidate_avg_score: float = 0.0
    regressions: list = field(default_factory=list)
    critical_regressions: list = field(default_factory=list)
    improvements: list = field(default_factory=list)
    missing_in_candidate: list = field(default_factory=list)
    new_in_candidate: list = field(default_factory=list)
    latency_delta_pct: float = 0.0
    cost_delta_pct: float = 0.0
    total_cases: int = 0

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "reasons": self.reasons,
            "baseline_pass_rate": round(self.baseline_pass_rate, 2),
            "candidate_pass_rate": round(self.candidate_pass_rate, 2),
            "pass_rate_delta_points": round(self.pass_rate_delta, 2),
            "baseline_avg_score": round(self.baseline_avg_score, 4),
            "candidate_avg_score": round(self.candidate_avg_score, 4),
            "regressions": self.regressions,
            "critical_regressions": self.critical_regressions,
            "improvements": self.improvements,
            "missing_in_candidate": self.missing_in_candidate,
            "new_in_candidate": self.new_in_candidate,
            "latency_delta_pct": round(self.latency_delta_pct, 2),
            "cost_delta_pct": round(self.cost_delta_pct, 2),
            "total_cases_compared": self.total_cases,
        }


def _index(cases, label):
    if not isinstance(cases, list):
        raise ValueError(f"{label} must be a list of cases")
    out = {}
    for case in cases:
        if not isinstance(case, dict) or "id" not in case or "passed" not in case:
            raise ValueError(f"each {label} case needs at least 'id' and 'passed': {case!r}")
        cid = str(case["id"])
        if cid in out:
            raise ValueError(f"duplicate case id in {label}: {cid}")
        out[cid] = case
    return out


def _pass_rate(cases):
    if not cases:
        return 0.0
    return 100.0 * sum(1 for c in cases if c.get("passed")) / len(cases)


def _avg(cases, key):
    vals = [float(c[key]) for c in cases if isinstance(c.get(key), (int, float))]
    return sum(vals) / len(vals) if vals else 0.0


def _pct_delta(before, after):
    if before == 0:
        return 0.0 if after == 0 else 100.0
    return 100.0 * (after - before) / before


def compare_runs(baseline, candidate, config=None):
    """Compare two eval runs (lists of case dicts) and return a GateReport."""
    cfg = config or GateConfig()
    base = _index(baseline, "baseline")
    cand = _index(candidate, "candidate")
    report = GateReport(verdict="SHIP")
    report.baseline_pass_rate = _pass_rate(list(base.values()))
    report.candidate_pass_rate = _pass_rate(list(cand.values()))
    report.pass_rate_delta = report.candidate_pass_rate - report.baseline_pass_rate
    report.baseline_avg_score = _avg(list(base.values()), "score")
    report.candidate_avg_score = _avg(list(cand.values()), "score")
    report.latency_delta_pct = _pct_delta(_avg(list(base.values()), "latency_ms"),
                                           _avg(list(cand.values()), "latency_ms"))
    report.cost_delta_pct = _pct_delta(_avg(list(base.values()), "cost_usd"),
                                        _avg(list(cand.values()), "cost_usd"))
    shared = sorted(set(base) & set(cand))
    report.total_cases = len(shared)
    report.missing_in_candidate = sorted(set(base) - set(cand))
    report.new_in_candidate = sorted(set(cand) - set(base))

    for cid in shared:
        was, now = bool(base[cid].get("passed")), bool(cand[cid].get("passed"))
        if was and not now:
            report.regressions.append(cid)
            if base[cid].get("critical") or cand[cid].get("critical"):
                report.critical_regressions.append(cid)
        elif now and not was:
            report.improvements.append(cid)

    block, hold = [], []
    if not cand:
        block.append("candidate run is empty — nothing was evaluated")
    if report.critical_regressions:
        block.append("critical case(s) regressed: " + ", ".join(report.critical_regressions))
    if report.pass_rate_delta < -cfg.max_pass_drop:
        block.append(
            f"pass rate fell {abs(report.pass_rate_delta):.1f} points "
            f"({report.baseline_pass_rate:.1f}% -> {report.candidate_pass_rate:.1f}%), "
            f"over the {cfg.max_pass_drop:.1f}-point limit")
    non_critical = [c for c in report.regressions if c not in report.critical_regressions]
    if non_critical:
        hold.append(f"{len(non_critical)} case(s) regressed: " + ", ".join(non_critical))
    if report.missing_in_candidate:
        hold.append("case(s) missing from candidate run: "
                    + ", ".join(report.missing_in_candidate))
    if report.latency_delta_pct > cfg.max_latency_rise_pct:
        hold.append(f"average latency rose {report.latency_delta_pct:.1f}% "
                    f"(limit {cfg.max_latency_rise_pct:.0f}%)")
    if report.cost_delta_pct > cfg.max_cost_rise_pct:
        hold.append(f"average cost per case rose {report.cost_delta_pct:.1f}% "
                    f"(limit {cfg.max_cost_rise_pct:.0f}%)")

    if block:
        report.verdict = "BLOCK"
    elif hold:
        report.verdict = "HOLD"
    report.reasons = block + hold or [
        "no regressions, pass rate held, latency and cost within limits"]
    return report


def render_markdown(report):
    d = report.to_dict()
    lines = [
        f"## Eval gate verdict: {d['verdict']}",
        "",
        f"- Pass rate: {d['baseline_pass_rate']}% -> {d['candidate_pass_rate']}% "
        f"({d['pass_rate_delta_points']:+} points)",
        f"- Average score: {d['baseline_avg_score']} -> {d['candidate_avg_score']}",
        f"- Latency delta: {d['latency_delta_pct']:+}% · Cost delta: {d['cost_delta_pct']:+}%",
        f"- Cases compared: {d['total_cases_compared']}",
        "",
        "### Why",
    ]
    lines += [f"- {r}" for r in d["reasons"]]
    if d["improvements"]:
        lines += ["", "### Improved", "- " + ", ".join(d["improvements"])]
    if d["new_in_candidate"]:
        lines += ["", "### New cases in candidate", "- " + ", ".join(d["new_in_candidate"])]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gate an AI agent release on eval results.")
    parser.add_argument("file", help="JSON file with 'baseline' and 'candidate' case lists")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    parser.add_argument("--max-pass-drop", type=float, default=2.0)
    parser.add_argument("--max-latency-rise-pct", type=float, default=25.0)
    parser.add_argument("--max-cost-rise-pct", type=float, default=25.0)
    args = parser.parse_args(argv)
    with open(args.file, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "baseline" not in data or "candidate" not in data:
        parser.error("input JSON must have 'baseline' and 'candidate' keys")
    cfg = GateConfig(args.max_pass_drop, args.max_latency_rise_pct, args.max_cost_rise_pct)
    report = compare_runs(data["baseline"], data["candidate"], cfg)
    print(json.dumps(report.to_dict(), indent=2) if args.json else render_markdown(report))
    # CI-friendly exit codes: 0 ship, 1 hold, 2 block.
    return {"SHIP": 0, "HOLD": 1, "BLOCK": 2}[report.verdict]


if __name__ == "__main__":
    sys.exit(main())
