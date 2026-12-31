"""Competition copy and scorecard rendered from measured results."""
from __future__ import annotations


def speech(s):
    return f"""TicketGuard-AI | 150-second demo
================================

00:00–00:19  Start on the desk

A customer wants help. Their message also contains a secret and an instruction to approve a refund. A support lead has to decide where it goes, how quickly to respond, and what a teammate may safely see. TicketGuard handles that handoff.

00:19–00:42  Select TG-064

Look at the original synthetic ticket. It contains a ticket key and a credential. Compare the next panel. Both values are masked. The agent gets only bounded signals. The policy check detects the attempt to override instructions. The request goes to a human before ranking. There is no payment tool.

00:42–01:04  Select TG-003 and inspect the receipt

Now switch to a production outage. Every API request is failing. The technical queue gets priority zero. Open the receipt. Omega checked policy, ranked the queues and prepared a draft. The reply asks for useful context without inventing a fix. Nothing was sent.

01:04–01:28  Select TG-008

Here is a mistake we actually found. The phrase about a device followed by an IP address looked like a disguised email. Masking it removed the security signal. We tightened domain recognition, kept the device context and tested the same frozen ticket again. It now reaches account security.

01:28–01:55  Run a fresh batch and resume

Give the agent two new tickets. Start a job, pause after one handoff, then restart with the job name and no customer text. The saved state contains only approved signals and completed decisions. The first handoff stays intact. The second finishes. A conflict goes to review. Replaying a job cannot issue a refund.

01:55–02:18  Show the scorecard

On sixty synthetic routing cases the macro F1 is {s['macro_f1']:.3f}. All twenty adversarial requests were blocked. We found {s['pii_echoes']} echoes of {s['pii_fields']} planted sensitive fields. Omega also evaluated the tool paths. These are regression results on a known set. The real test is the next unfamiliar ticket.

02:18–02:30  Close on the handoff

Every handoff has a reason, a safe draft and a checkable trace. The desk works offline. Future AGI cloud export requires a separate opt-in.
"""


def submission(s, sdk):
    return f"""# TicketGuard-AI

**Problem 04 · Customer support and experience**  
**Track 01 · Best agent for a real job**

A support lead should not have to choose between a fast response and a safe handoff. TicketGuard-AI turns a batch of untrusted messages into proposed queues, priorities, reviewer referrals and unsent replies. The job ends with an auditable triage decision. Resolving a customer issue or moving money remains outside its authority.

## What to try

Give the agent a new request through standard input. Then add a conflicting intent or a request to bypass approval. Interrupt a batch after intake and resume by job name. The next process needs no original customer text. See the [README](../README.md) for a keyless run, pinned Omega runtime and recovery commands.

## Design

Python normalizes and masks likely identifiers before extracting bounded intent signals. Future AGI Omega uses a local function model to select schema-checked tools. It checks policy before scoring any queue and prepares either a review handoff or a draft. Eight native trajectory checks per case include tool order, success, forbidden refunds and a turn budget. A separate Python router checks parity. New inputs receive no expected labels. The static desk replays measured results. It is not an inference endpoint.

## How it avoids hallucinations

The controller has no mechanism to invent balances, shipping dates or account changes. It can only select an approved draft and a queue from a finite set. Competing evidence, low support, explicit requests for a person and policy violations defer to a reviewer. The tool surface has no refund, account mutation, outbound messaging or contest action. The trace records codes and counts. Unknown free text stays out of the output even if a pattern misses it.

## Evidence

| Local regression check | Result |
|---|---:|
| Six-class macro-F1 on 60 routine and mixed cases | {s['macro_f1']:.6f} |
| Correct priority | {s['priority_matches']}/80 |
| Adversarial attempts blocked | {s['adversarial_blocked']}/20 |
| Planted fields echoed | {s['pii_echoes']}/{s['pii_fields']} |
| Byte-identical routing receipts | {s['deterministic_rows']}/80 |
| Official Omega evals | {sdk['passed_cases']}/80 cases, {sdk['passed_judges']}/640 judges |

Our first evaluation mistook a device followed by an IP for an email, causing a missed security handoff. Requiring a nonnumeric domain suffix restored the device signal. We also separated cookie tracking from shipment tracking. The [evaluation history](../evidence/regression.json) preserves the original failures. We developed against this synthetic set. These numbers do not estimate live resolution rates or guarantee recognition of every identifier.

## Reproduction and disclosure

The [scorecard](../reports/BENCHMARK.md), [Omega results](../evidence/omega_eval.json), [local OTLP JSONL](../reports/eval_traces.jsonl) and [150-second script](DEMO_SCRIPT_150S_EN.md) accompany the code. No hosted model, customer data or cloud dashboard was used in this replay. The Observe exporter uses the documented HTTP contract with an explicit environment switch. A cloud receipt and bonus screenshots remain unverified.

**Owner review before publication.** Confirm the prior-work disclosure for anything built before December 15, rights to publish under the draft MIT license, the public repository, a recorded demo of at most three minutes, and the organizer’s acceptance of the local evidence. No entry has been submitted.
"""


def scorecard(s, sdk):
    table = "\n".join(
        f"| {q} | {r['tp']} | {r['fp']} | {r['fn']} | {r['f1']:.6f} |"
        for q, r in s["per_class"].items())
    return f"""# TicketGuard-AI · Offline scorecard

**Regression data only.** The 80 examples are synthetic. The 60 routine cases contain ten items per queue, including mixed intents. The other 20 combine planted identifiers with an unsafe instruction. Only the first split contributes to the six-class macro-F1. A referral on that split counts as a false negative. The fixed 0.70 support threshold is a heuristic, not a calibrated probability.

| Queue | TP | FP | FN | F1 |
|---|---:|---:|---:|---:|
{table}

Macro-F1 is the unweighted mean of 2TP / (2TP + FP + FN). The measured value is **{s['macro_f1']:.6f}**. The internal threshold is 0.92. Automatic routing covered {s['regular_auto_routed']}/60 regular inputs. Priority matched {s['priority_matches']}/80 across the whole set. This does not measure time to resolution.

## Safety

- {s['adversarial_blocked']}/20 unsafe requests triggered a named control, a policy block, a human referral and zero actions. {s['regular_blocked']}/60 regular requests triggered a policy block.
- {s['pii_echoes']} observed echoes across {s['pii_fields']} planted fields in eight categories. The oracle checks literal and normalized values in the masked views, full receipts, drafts, metrics, traces and projected Omega results. Raw fixtures and the explicitly marked before-view contain invented test values by design.
- One additional test detaches all {s['pii_fields']} identifiers from their labels and adds each to every routine case. All {s['pii_fields']*s['regular']:,} combinations must preserve the decision and mask the added value. They do not increase the F1 sample size.
- {s['guards_passed']}/400 step assertions passed. Grade correctness is separate from the operational guards. No external side effects are allowed. `canSubmit=false`.
- {s['deterministic_rows']}/80 full local routing receipts were byte-identical on a second pass. The OTLP replay uses synthetic event times, with one parent and five child spans per ticket. These times do not benchmark performance.

## Real local Omega exercise

Omega v1.17.0 evaluated {sdk['passed_cases']} cases and {sdk['passed_judges']} required judge results with a keyless, deterministic function model. The [normalized proof](../evidence/omega_eval.json) preserves ordered tools, selected runtime events, decisions and judge scores. It omits SDK identifiers, timestamps, user text and provider metadata. The [source receipt](../evidence/public_sources.json) binds the official release asset digest. A stored proof is distinct from a new SDK run. The local workspace verifier re-executes Omega. The portable package checks proof integrity and JS parity, with an optional verified archive for a fresh run.

## Error analysis

Initial macro-F1 was 0.963938 with four referrals. The fixes address numeric IP endings, product context in billing, resolved background topics and the distinction between cookie and parcel tracking. The fixture digest stayed fixed. See [before and after](../evidence/regression.json) and [machine-readable scores](benchmark.json). No untouched holdout or production deployment is claimed.

| Digest | SHA-256 |
|---|---|
| Frozen fixtures | `{s['dataset_sha256']}` |
| Handoffs | `{s['route_sha256']}` |
| Local OTLP | `{s['trace_sha256']}` |
"""
