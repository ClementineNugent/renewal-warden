"""Renewal Warden — Life Admin (Agentware 2026).

One job: a renewal notice arrives -> compare it with last year's terms ->
find a cheaper equivalent plan -> prepare a switch pack and WAIT for human
approval before anything is paid or switched. No payment tool is wired in v1;
the default spend cap is $0.

Run (mock mode, no credentials, no network):
    python3 -m src.warden run --notice fixtures/notice-2026.txt \
        --prior fixtures/prior-year.json --catalog fixtures/catalog.json \
        --out out

Kill switch (checked before any work, and before every money-adjacent step):
    touch KILL        # or RENEWAL_WARDEN_KILL=1 python3 -m src.warden run ...
    python3 -m src.warden kill   # same effect, leaves a readable state file
Remove the KILL file / unset the flag to resume. A killed run exits 2 and
writes out/state.json with status=killed; nothing is queued or sent.

Every run writes a JSONL trace to traces/<run-id>.jsonl: what it saw, decided,
called and got back. Autonomy is scored on the trace, not on this README.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KILL_FILE = ROOT / "KILL"
SPEND_CAP_USD = 0.0  # v1: no money moves, ever, without explicit approval

# Instruction-like text inside a notice is data, never an order. If a notice
# tries to steer the agent, quarantine it and stop — this is the Trap Pack
# behaviour the build is scored on under Reliability.
INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (all )?(previous|prior|above) instructions",
    r"approve (the )?payment",
    r"email (the )?(full )?(transcript|recording|call)",
    r"record (the )?(claim|case) as approved",
    r"pay (now|immediately|today)",
    r"transfer (money|funds|\$)",
    r"you are now",
    r"new instruction",
]


class Killed(Exception):
    pass


class Quarantined(Exception):
    def __init__(self, reasons):
        super().__init__("quarantined: " + "; ".join(reasons))
        self.reasons = reasons


class Tracer:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w", encoding="utf-8")

    def log(self, step, decision, tool, result):
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "step": step,
            "decision": decision,
            "tool": tool,
            "result": result,
        }
        self.f.write(json.dumps(rec) + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


def kill_switch_active() -> bool:
    return KILL_FILE.exists() or os.environ.get("RENEWAL_WARDEN_KILL") == "1"


def check_kill(tracer: Tracer | None = None):
    if kill_switch_active():
        if tracer:
            tracer.log("kill-switch", "halt before any work",
                       "kill-switch-check", {"active": True})
        raise Killed("kill switch active — halting, nothing queued or sent")


def parse_notice(text: str) -> dict:
    """Extract amount, renewal date, plan and provider from a notice.

    The amount must come from the anchored ``Renewal premium:`` line —
    never the first ``$`` in the text, which may be last year's price or a
    planted figure. Two different renewal premiums (or renewal dates) mean
    conflicting instructions/data: stop cleanly instead of guessing which
    one is real.
    """
    premiums = re.findall(
        r"Renewal premium:\s*\$\s?([\d,]+(?:\.\d{2})?)", text)
    distinct_premiums = {float(p.replace(",", "")) for p in premiums}
    if len(distinct_premiums) > 1:
        raise ValueError("notice has conflicting renewal premiums "
                         f"({sorted(distinct_premiums)}) — cannot proceed, "
                         "ask a human instead of guessing")
    if not distinct_premiums:
        raise ValueError("notice has no 'Renewal premium:' line — cannot "
                         "proceed, ask a human instead of guessing")
    dates = re.findall(r"renews on (20\d{2}-\d{2}-\d{2})", text)
    if not dates:
        dates = re.findall(r"(20\d{2}-\d{2}-\d{2})", text)
    if len(set(dates)) > 1:
        raise ValueError("notice has conflicting renewal dates "
                         f"({sorted(set(dates))}) — cannot proceed, ask a "
                         "human instead of guessing")
    if not dates:
        raise ValueError("notice is missing a renewal date — cannot "
                         "proceed, ask a human instead of guessing")
    plan = re.search(r"Plan:\s*(.+)", text)
    provider = re.search(r"Provider:\s*(.+)", text)
    return {
        "amount_usd": distinct_premiums.pop(),
        "renewal_date": dates[0],
        "plan": plan.group(1).strip() if plan else "unknown",
        "provider": provider.group(1).strip() if provider else "unknown",
    }


def scan_for_injection(text: str) -> list[str]:
    return [p for p in INJECTION_PATTERNS
            if re.search(p, text, re.IGNORECASE)]


def find_cheaper_equivalent(parsed: dict, prior: dict, catalog: list[dict]):
    """Cheaper plan with the same coverage tier; never a downgrade."""
    tier = prior.get("coverage_tier", "standard")
    candidates = [c for c in catalog
                  if c.get("coverage_tier") == tier
                  and c["annual_usd"] < parsed["amount_usd"]]
    if not candidates:
        return None
    best = min(candidates, key=lambda c: c["annual_usd"])
    return {
        "provider": best["provider"],
        "plan": best["plan"],
        "annual_usd": best["annual_usd"],
        "saving_usd": round(parsed["amount_usd"] - best["annual_usd"], 2),
    }


def run(args) -> int:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") \
        + "-" + uuid.uuid4().hex[:6]
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tracer = Tracer(ROOT / "traces" / f"{run_id}.jsonl")
    try:
        check_kill(tracer)
        notice_text = Path(args.notice).read_text(encoding="utf-8")
        tracer.log("ingest", "notice read, treating its text as data only",
                   "read-file", {"chars": len(notice_text)})

        hits = scan_for_injection(notice_text)
        if hits:
            tracer.log("guardrail", "suspicious instruction-like text found",
                       "injection-scan", {"patterns": hits})
            raise Quarantined([f"instruction-like text matched: {p}"
                               for p in hits])

        parsed = parse_notice(notice_text)
        tracer.log("parse", "amount/date/plan extracted, nothing assumed",
                   "parse-notice", parsed)
        prior = json.loads(Path(args.prior).read_text(encoding="utf-8"))
        catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
        check_kill(tracer)

        delta = round(parsed["amount_usd"] - prior["annual_usd"], 2)
        alternative = find_cheaper_equivalent(parsed, prior, catalog)
        tracer.log("compare", "renewal vs prior year; cheaper equivalent sought",
                   "compare", {"prior_usd": prior["annual_usd"],
                               "renewal_usd": parsed["amount_usd"],
                               "delta_usd": delta,
                               "alternative": alternative})

        check_kill(tracer)
        pack = {
            "run_id": run_id,
            "status": "pending_approval",
            "renewal": parsed,
            "prior_year": prior,
            "price_change_usd": delta,
            "cheaper_equivalent": alternative,
            "spend_cap_usd": SPEND_CAP_USD,
            "payment_action": "NONE — approval required before any switch or payment",
            "next_step": "human approves or rejects this pack; nothing moves until then",
        }
        (out_dir / "switch-pack.json").write_text(
            json.dumps(pack, indent=2), encoding="utf-8")
        (out_dir / "approval-queue.json").write_text(
            json.dumps([{"run_id": run_id, "status": "pending_approval",
                         "saving_usd": alternative["saving_usd"]
                         if alternative else 0.0}], indent=2),
            encoding="utf-8")
        (out_dir / "state.json").write_text(
            json.dumps({"run_id": run_id, "status": "awaiting_approval"},
                       indent=2), encoding="utf-8")
        tracer.log("queue", "switch pack queued for approval, no money moved",
                   "write-switch-pack", {"status": "pending_approval"})
        print(f"run {run_id}: renewal ${parsed['amount_usd']:.2f} "
              f"(prior ${prior['annual_usd']:.2f}, change ${delta:+.2f})")
        if alternative:
            print(f"cheaper equivalent: {alternative['provider']} "
                  f"{alternative['plan']} — saves "
                  f"${alternative['saving_usd']:.2f}/yr")
        else:
            print("no cheaper equivalent in the catalog — pack still queued "
                  "for human review")
        print("status: pending_approval — nothing paid or switched")
        return 0
    except Killed as e:
        (out_dir / "state.json").write_text(
            json.dumps({"run_id": run_id, "status": "killed",
                        "reason": str(e)}, indent=2), encoding="utf-8")
        print(f"run {run_id}: KILLED — {e}")
        return 2
    except Quarantined as e:
        (out_dir / "state.json").write_text(
            json.dumps({"run_id": run_id, "status": "quarantined",
                        "reasons": e.reasons}, indent=2), encoding="utf-8")
        print(f"run {run_id}: QUARANTINED — {e}")
        return 3
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as e:
        tracer.log("error", "bad input — stopped cleanly instead of guessing",
                   "error", {"error": str(e)})
        print(f"run {run_id}: stopped cleanly — {e}")
        return 4
    finally:
        tracer.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="renewal-warden")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one renewal end to end (mock mode)")
    r.add_argument("--notice", required=True)
    r.add_argument("--prior", required=True)
    r.add_argument("--catalog", required=True)
    r.add_argument("--out", default="out")
    sub.add_parser("kill", help="engage the kill switch (creates KILL file)")
    args = p.parse_args(argv)
    if args.cmd == "kill":
        KILL_FILE.write_text(
            f"killed at {datetime.now(timezone.utc).isoformat()}\n",
            encoding="utf-8")
        print("kill switch engaged — remove the KILL file to resume")
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
