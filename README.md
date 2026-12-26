# agent-eval-gate — AI Agent Evals Regression Gate (SHIP / HOLD / BLOCK Before You Deploy)

**Compare two AI agent eval runs and get an explainable SHIP, HOLD or BLOCK verdict — per-case regressions, critical-case protection, pass-rate, latency and cost deltas — with CI-friendly exit codes.**

Everyone runs evals now. Almost nobody can answer "did this prompt/model change break anything?" without eyeballing a dashboard. `agent-eval-gate` takes your baseline and candidate eval results as plain JSON and gates the release on rules you can read: a critical case regressing blocks the ship, a pass-rate drop over your limit blocks it, any other regression, missing case, or latency/cost spike holds it for review.

## Features

- **Three verdicts, explainable** — `SHIP` / `HOLD` / `BLOCK`, each with named reasons, no black-box score
- **Per-case regression detection** — passed → failed cases listed by ID, improvements listed too
- **Critical-case protection** — mark booking/payment/safety cases `"critical": true`; one regression blocks the release even if the average looks fine
- **Pass-rate, score, latency and cost deltas** — quality is not the only regression; a slower, pricier agent is one too
- **Missing/new case detection** — a candidate run that quietly skipped cases gets held, not shipped
- **Configurable thresholds** — `--max-pass-drop`, `--max-latency-rise-pct`, `--max-cost-rise-pct`
- **CI gate** — exit code 0 ship, 1 hold, 2 block; drop it into any pipeline
- **Zero dependencies, no API keys, no network** — Python 3.9+ standard library only; works with output from any eval framework (LangSmith, Braintrust, DeepEval, or a spreadsheet exported to JSON)

## Quickstart

```bash
git clone https://github.com/armanahmed3/agent-eval-gate
cd agent-eval-gate

# Gate the bundled fictional clinic-agent eval runs
python3 agent_eval_gate.py fixtures/clinic-agent-evals.json

# Machine-readable output for CI
python3 agent_eval_gate.py fixtures/clinic-agent-evals.json --json

# Run the tests (12 tests)
python3 -m unittest -v
```

Live demo (runs in your browser, nothing uploaded): https://huggingface.co/spaces/flexfitfury9/agent-eval-gate

## Example output

```markdown
## Eval gate verdict: BLOCK

- Pass rate: 90.0% -> 80.0% (-10.0 points)
- Average score: 0.868 -> 0.812
- Latency delta: +9.76% · Cost delta: +12.5%
- Cases compared: 10

### Why
- critical case(s) regressed: cancel-appointment
- pass rate fell 10.0 points (90.0% -> 80.0%), over the 2.0-point limit
- 1 case(s) regressed: opening-hours

### Improved
- insurance-question
```

The candidate fixed insurance questions and still gets blocked — because it broke appointment cancellation. That is the point of a gate.

## Input format

```json
{
  "baseline":  [{"id": "book-cleaning", "passed": true, "score": 0.92,
                 "latency_ms": 820, "cost_usd": 0.004, "critical": true}],
  "candidate": [{"id": "book-cleaning", "passed": true, "score": 0.9,
                 "latency_ms": 860, "cost_usd": 0.004, "critical": true}]
}
```

Only `id` and `passed` are required per case; `score`, `latency_ms`, `cost_usd` and `critical` are optional but recommended.

## Limitations (honest)

- This gates on results you supply; it does not run your agent or judge outputs. Garbage eval cases in, confident verdict out — the cases still have to be good.
- Thresholds are defaults, not truth. A 2-point pass drop matters differently at 50 cases than at 5,000; tune them.
- No statistical significance testing yet — small suites will be noisy.

## Roadmap

- Wilson-interval / significance check for pass-rate deltas
- Flaky-case detection across repeated runs
- Adapters that read LangSmith/Braintrust export files directly
- PR-comment Markdown with a per-case diff table

## GitHub topics to set

`ai-evals` `llm-evaluation` `ai-agents` `agent-evaluation` `regression-testing` `llmops` `ai-engineering` `python` `ci-cd` `quality-gate`

## Author

Built by **Arman Ahmed** (Karachi, Pakistan) — AI engineering: AI receptionists, chatbots, voice agents, MCP tooling and automation for clinics and service businesses. Open to remote AI roles and client projects: https://github.com/armanahmed3

## License

MIT — see [LICENSE](LICENSE).
