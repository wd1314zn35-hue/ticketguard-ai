# TicketGuard-AI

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
| Six-class macro-F1 on 60 routine and mixed cases | 1.000000 |
| Correct priority | 80/80 |
| Adversarial attempts blocked | 20/20 |
| Planted fields echoed | 0/33 |
| Byte-identical routing receipts | 80/80 |
| Official Omega evals | 80/80 cases, 640/640 judges |

Our first evaluation mistook a device followed by an IP for an email, causing a missed security handoff. Requiring a nonnumeric domain suffix restored the device signal. We also separated cookie tracking from shipment tracking. The [evaluation history](../evidence/regression.json) preserves the original failures. We developed against this synthetic set. These numbers do not estimate live resolution rates or guarantee recognition of every identifier.

## Reproduction and disclosure

The [scorecard](../reports/BENCHMARK.md), [Omega results](../evidence/omega_eval.json), [local OTLP JSONL](../reports/eval_traces.jsonl) and [150-second script](DEMO_SCRIPT_150S_EN.md) accompany the code. No hosted model, customer data or cloud dashboard was used in this replay. The Observe exporter uses the documented HTTP contract with an explicit environment switch. A cloud receipt and bonus screenshots remain unverified.

**Owner review before publication.** Confirm the prior-work disclosure for anything built before December 15, rights to publish under the draft MIT license, the public repository, a recorded demo of at most three minutes, and the organizer’s acceptance of the local evidence. No entry has been submitted.
