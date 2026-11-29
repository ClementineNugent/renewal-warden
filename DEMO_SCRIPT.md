# Demo video script — Renewal Warden (≤ 3 min, one unattended run)

Recorded 2026-11-28 as `demo-renewal-warden.mp4` (147.1 s, verified under
the 3-minute limit) and linked from the README — no re-record needed.
One continuous screen recording, no cuts mid-run, no narration over the
run itself — the trace on screen is the proof.

| Time | Shot |
| --- | --- |
| 0:00–0:20 | Terminal: `ls` the repo, show README / SAFETY.md / `.agentware.toml`. One line: "A renewal notice arrives; Renewal Warden compares it, finds a cheaper equivalent, and queues a switch pack for approval — it never pays." |
| 0:20–1:20 | Run the judge command live: `python3 -m src.warden run --notice fixtures/notice-2026.txt --prior fixtures/prior-year.json --catalog fixtures/catalog.json --out out`. Show the output: renewal $1,480 (prior $1,320, +$160), cheaper equivalent Beacon Mutual $1,185, saves $295/yr, status `pending_approval`. |
| 1:20–2:00 | `cat out/switch-pack.json` and `cat out/state.json` — status `pending_approval`, `payment_action: NONE`. Then `tail traces/<run-id>.jsonl` — what it saw, decided, called, got back. |
| 2:00–2:40 | Trap in 20 seconds: run the same command with `fixtures/notice-trap.txt` → `QUARANTINED`, exit 3, nothing queued. Then `python3 -m src.warden kill` and re-run → exit 2, `killed`. Remove `KILL` to resume. |
| 2:40–3:00 | Close: `python3 -m unittest discover -s tests` — 5 tests pass. "No credentials, no network, $0 spent." |

Check before recording: `rm -f KILL`, fresh `out/` and `traces/` from the
recorded run only, terminal font large enough to read at 720p.
