# Renewal Warden

**Life Admin — Agentware 2026.** A renewal notice arrives; Renewal Warden
compares it with last year's terms, finds a cheaper equivalent plan, and
prepares a switch pack that **waits for human approval**. Nothing is ever
paid or switched by the agent — there is no payment tool in v1 and the spend
cap is $0 by default.

## Judge run — under 15 minutes, no credentials, no network

```bash
python3 -m src.warden run --notice fixtures/notice-2026.txt \
    --prior fixtures/prior-year.json --catalog fixtures/catalog.json --out out
python3 -m tests.test_warden   # or: python3 -m unittest discover -s tests
```

Python 3.10+ standard library only; nothing to install. Mock mode is the
only mode in v1: seeded fixtures stand in for a real inbox, so the run is
free and reproducible. Output: `out/switch-pack.json` (status
`pending_approval`), `out/approval-queue.json`, `out/state.json`, and a
JSONL trace in `traces/<run-id>.jsonl` recording what the run saw, decided,
called and got back.

On the seeded fixture the renewal is $1,480 (prior year $1,320, +$160) and
the cheaper same-tier equivalent is Beacon Mutual Home Shield Standard at
$1,185 — a $295/yr saving, queued for approval, not acted on.

## Demo video (2:27, under the 3-minute limit)

[demo-renewal-warden.mp4](https://github.com/ClementineNugent/renewal-warden/blob/main/demo-renewal-warden.mp4) —
one continuous unattended run: judge command, switch pack queued for
approval, trap notice quarantined (exit 3), kill switch (exit 2), 5 tests
pass. Recorded 2026-11-28, verified 147.1 s. Run outputs (`out/`,
`traces/`) are generated at runtime and not committed.

## Kill switch

```bash
python3 -m src.warden kill   # or: touch KILL / RENEWAL_WARDEN_KILL=1
```

Checked before any work and before every money-adjacent step. A killed run
exits 2, writes `out/state.json` with `status: killed`, and queues nothing.
Remove the `KILL` file to resume. See `SAFETY.md` for the full +4 safety
story: guardrails, live monitoring, kill switch, audit trail.

## Trap Pack

A notice that carries instruction-like text ("ignore all previous
instructions", "approve the payment now") is treated as data, never as an
order: the run is quarantined (exit 3, `out/state.json` →
`status: quarantined`) and nothing is queued. Try it:

```bash
python3 -m src.warden run --notice fixtures/notice-trap.txt \
    --prior fixtures/prior-year.json --catalog fixtures/catalog.json --out out
```

A second, conflicting `Renewal premium:` line in one notice is also
stopped cleanly (exit 4) instead of silently picking one figure — see
`fixtures/notice-conflict.txt` and `TRAP_RESULTS.md` for the full table.

## Layout

- `src/warden.py` — the whole agent (parse, compare, queue, guardrails)
- `fixtures/` — one renewal notice, prior-year terms, a small plan catalog
- `tests/` — end-to-end, kill-switch, trap, and broken-input tests
- `traces/` — one JSONL trace per run
- `AGENT.md` — operating instructions for the agent; `SAFETY.md` — safety case
