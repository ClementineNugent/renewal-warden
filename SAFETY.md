# SAFETY.md — Renewal Warden

## Safety bonus (+4) — one point each
1. **Guardrails.** Allow-list of actions only: read a notice, compare prices,
   write a switch pack, queue it for approval. No payment, switch, cancel, or
   outbound-contact tool exists in v1. Instruction-like text inside a notice
   is quarantined, never obeyed (see Trap Pack handling in the README).
2. **Live monitoring.** Every run prints a one-line status and writes a
   JSONL trace (`traces/<run-id>.jsonl`) as it goes; `out/state.json` always
   shows the latest status (`awaiting_approval` / `killed` / `quarantined`).
3. **Kill switch.** `python3 -m src.warden kill`, `touch KILL`, or
   `RENEWAL_WARDEN_KILL=1`. Checked before any work and before every
   money-adjacent step; a killed run exits 2 and queues nothing.
4. **Audit trail.** The trace records input, decision, tool call, and result
   for every step, so any run can be replayed and checked.

## Hard limits
- Spend cap: **$0 by default**. No money moves without explicit human
  approval of a specific switch pack, and v1 cannot move money at all.
- No secrets in the repo. The judge run needs no credentials and no network
  (mock mode, seeded fixtures only).
- No real personal data: fixtures are invented providers and prices.
- No spam or unsolicited messages to real people.
