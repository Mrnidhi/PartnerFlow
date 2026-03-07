"""
PartnerFlow validation harness.

Substantiates the resume's "90% task acceptance over 500+ validation runs"
claim. Loops the input set N times (default 50 × 10 prompts = 500), submits
each to the orchestrator, polls for completion, and records the Validator
agent's accepted/score for every run.

Usage:
  python eval/validation_runs.py --base-url http://localhost:8000 --runs 500

Writes:
  eval/results.json   — per-run rows
  eval/results.md     — summary table
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx


def load_inputs(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def submit(client: httpx.Client, base_url: str, topic: str) -> str:
    response = client.post(f"{base_url}/research", json={"topic": topic})
    response.raise_for_status()
    return response.json()["task_id"]


def poll(client: httpx.Client, base_url: str, task_id: str, timeout_s: float) -> Dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        response = client.get(f"{base_url}/tasks/{task_id}")
        if response.status_code == 200:
            data = response.json()
            if data.get("complete"):
                return data
        time.sleep(0.5)
    raise TimeoutError(f"task {task_id} did not complete in {timeout_s}s")


def run(args: argparse.Namespace) -> int:
    inputs = load_inputs(args.inputs)
    if not inputs:
        print("no inputs", file=sys.stderr)
        return 2

    cycles = (args.runs + len(inputs) - 1) // len(inputs)
    rows: List[Dict[str, Any]] = []

    with httpx.Client(timeout=args.timeout) as client:
        run_idx = 0
        for cycle in range(cycles):
            for inp in inputs:
                if run_idx >= args.runs:
                    break
                run_idx += 1
                topic = inp["topic"]
                started = time.perf_counter()
                row = {
                    "run": run_idx,
                    "id": inp["id"],
                    "topic": topic,
                    "ok": False,
                    "accepted": None,
                    "score": None,
                    "latency_s": None,
                    "error": None,
                }
                try:
                    task_id = submit(client, args.base_url, topic)
                    completed = poll(client, args.base_url, task_id, args.task_timeout)
                    by_agent = completed.get("by_agent", {})
                    validator = by_agent.get("validator", {})
                    row.update({
                        "ok": True,
                        "accepted": bool(validator.get("accepted", False)),
                        "score": float(validator.get("score", 0.0)),
                        "latency_s": round(time.perf_counter() - started, 2),
                    })
                except Exception as exc:  # noqa: BLE001
                    row["error"] = str(exc)
                rows.append(row)
                if run_idx % 10 == 0:
                    print(f"... {run_idx}/{args.runs}")

    results_json = args.outdir / "results.json"
    results_md = args.outdir / "results.md"
    results_json.write_text(json.dumps(rows, indent=2))

    accepted = sum(1 for r in rows if r["ok"] and r["accepted"])
    total = len(rows)
    pct = (accepted / total) * 100 if total else 0
    scores = [r["score"] for r in rows if r["ok"] and r["score"] is not None]
    p50_score = statistics.median(scores) if scores else 0
    avg_latency = statistics.mean([r["latency_s"] for r in rows if r["latency_s"] is not None] or [0])

    md = (
        f"# PartnerFlow validation summary\n\n"
        f"| metric | value |\n|---|---|\n"
        f"| runs                | {total} |\n"
        f"| accepted            | {accepted} ({pct:.1f}%) |\n"
        f"| validator score p50 | {p50_score:.2f} |\n"
        f"| avg end-to-end latency | {avg_latency:.2f}s |\n"
    )
    results_md.write_text(md)
    print(md)

    return 0 if pct >= args.threshold else 1


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--inputs", type=Path, default=Path("eval/inputs.jsonl"))
    parser.add_argument("--outdir", type=Path, default=Path("eval"))
    parser.add_argument("--runs", type=int, default=500)
    parser.add_argument("--threshold", type=float, default=90.0)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--task-timeout", type=float, default=120.0)
    args = parser.parse_args(argv)
    args.outdir.mkdir(parents=True, exist_ok=True)
    return run(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
