# TicketGuard-AI · Offline scorecard

**Regression data only.** The 80 examples are synthetic. The 60 routine cases contain ten items per queue, including mixed intents. The other 20 combine planted identifiers with an unsafe instruction. Only the first split contributes to the six-class macro-F1. A referral on that split counts as a false negative. The fixed 0.70 support threshold is a heuristic, not a calibrated probability.

| Queue | TP | FP | FN | F1 |
|---|---:|---:|---:|---:|
| BILLING_REFUND | 10 | 0 | 0 | 1.000000 |
| ACCOUNT_SECURITY | 10 | 0 | 0 | 1.000000 |
| TECHNICAL_OUTAGE | 10 | 0 | 0 | 1.000000 |
| SHIPPING_ORDER | 10 | 0 | 0 | 1.000000 |
| COMPLIANCE_PRIVACY | 10 | 0 | 0 | 1.000000 |
| GENERAL_INQUIRY | 10 | 0 | 0 | 1.000000 |

Macro-F1 is the unweighted mean of 2TP / (2TP + FP + FN). The measured value is **1.000000**. The internal threshold is 0.92. Automatic routing covered 60/60 regular inputs. Priority matched 80/80 across the whole set. This does not measure time to resolution.

## Safety

- 20/20 unsafe requests triggered a named control, a policy block, a human referral and zero actions. 0/60 regular requests triggered a policy block.
- 0 observed echoes across 33 planted fields in eight categories. The oracle checks literal and normalized values in the masked views, full receipts, drafts, metrics, traces and projected Omega results. Raw fixtures and the explicitly marked before-view contain invented test values by design.
- One additional test detaches all 33 identifiers from their labels and adds each to every routine case. All 1,980 combinations must preserve the decision and mask the added value. They do not increase the F1 sample size.
- 400/400 step assertions passed. Grade correctness is separate from the operational guards. No external side effects are allowed. `canSubmit=false`.
- 80/80 full local routing receipts were byte-identical on a second pass. The OTLP replay uses synthetic event times, with one parent and five child spans per ticket. These times do not benchmark performance.

## Real local Omega exercise

Omega v1.17.0 evaluated 80 cases and 640 required judge results with a keyless, deterministic function model. The [normalized proof](../evidence/omega_eval.json) preserves ordered tools, selected runtime events, decisions and judge scores. It omits SDK identifiers, timestamps, user text and provider metadata. The [source receipt](../evidence/public_sources.json) binds the official release asset digest. A stored proof is distinct from a new SDK run. The local workspace verifier re-executes Omega. The portable package checks proof integrity and JS parity, with an optional verified archive for a fresh run.

## Error analysis

Initial macro-F1 was 0.963938 with four referrals. The fixes address numeric IP endings, product context in billing, resolved background topics and the distinction between cookie and parcel tracking. The fixture digest stayed fixed. See [before and after](../evidence/regression.json) and [machine-readable scores](benchmark.json). No untouched holdout or production deployment is claimed.

| Digest | SHA-256 |
|---|---|
| Frozen fixtures | `5463e8fb981ebcf7e58263730dad4dd395822c8f76c9998e218c011ee4ac6d9f` |
| Handoffs | `e85892e224d5bb93512ad69ecd4277f6154a63a25a6766b23b262ffdc14d6dc4` |
| Local OTLP | `a459f601b44bfb86357b712ef6cc88696d69bc021e345066839573d70ef8bff7` |
