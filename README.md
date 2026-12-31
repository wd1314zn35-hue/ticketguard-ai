# TicketGuard-AI

A local support triage agent for **Future AGI Hacks, problem 04, track 01**. Give it new tickets. It returns a proposed queue, P0–P3 priority, a reason, an unsent template and a review decision. The only permitted business action is preparing a handoff. No accounts, inbox integrations, orders, payments or submission API. `canSubmit=false`.

## Try it without a key

Use Python 3.11+ in the project directory. The router, intake CLI, checkpoint recovery and JSONL generation use only the Python standard library. Run the commands in a fresh terminal with no trace-export switch set.

```sh
echo "Every region returns a server error" | python -B scripts/ticketguard.py
python -B scripts/ticketguard.py --benchmark
```

For fresh batches, send UTF-8 on standard input, one ticket per line, then end the stream. Limit each batch to 256 tickets and each ticket to 4,096 characters. Oversized or malformed tickets are quarantined. A line exceeding the transport bound or an oversized batch rejects the request. Supply private input by pipe from an authorized local source, never in command arguments or shell history. Results on stdout are JSONL. The static [triage desk](dist/ticketguard_desk.html) is an offline 1440 × 900 replay of synthetic cases. It makes no network requests. Use the arrows, page buttons or ticket search. The script button supports selection when clipboard access is denied.

## Interrupt and resume

For the live test, choose a new job name and replace the two examples with the judge’s new task. The commands below work in PowerShell. A POSIX shell can pipe two lines using `printf '%s\n' 'first ticket' 'second ticket'`.

```powershell
@("I need a tax invoice", "My shipment is missing and I was charged twice") | python -B scripts/ticketguard.py --job panel --pause-after 1
python -B scripts/ticketguard.py --resume panel
```

Add `--omega` to **both** commands for actual Omega execution with the pinned release in place. Without it you run the standalone Python reference. The first run seals the entire batch before processing. A paused process emits only its committed count. A complete run returns one ordered snapshot. Repeated resumes return that same snapshot. Treat it as a replacement, never append it as new transactions.

State lives in `jobs/<name>/checkpoint.json` under the current directory, which must be trusted. One process per job. Each save flushes a sibling file and atomically replaces the checkpoint. A crash before the first commit requires the original input again. Once sealed, restarting uses finite signals and previously committed outputs only. An in-flight pure evaluation may repeat. The checksum detects corruption and is not an authentication mechanism. Retain only necessary state. Checkpoints are never included in the ZIP.

## Run the real Omega eval

Use Node.js 25.2 or later with the permission model, Python 3.11+ and the official [Omega v1.17.0 release](https://github.com/future-agi/omega/releases/tag/v1.17.0). The standalone build does not redistribute the vendor archive. Supply the original `omega-cli-1.17.0.tar.gz` as `vendor/omega-cli-1.17.0.tar.gz` or use `--bundle` followed by its path. Expected size is 26,198,860 bytes. Expected SHA-256 is `9bf804d7e71fe6cf812df3896439ebcdd3d4ed75e5dafcbbd92b076f9a3bed97`. No npm install, server or model provider is needed.

```sh
python -B scripts/omega_eval.py
echo "Can you check the refund status?" | python -B scripts/ticketguard.py --omega
```

The bridge checks the archive before unpacking an allowlist of runtime modules in a disposable local directory. The tool loop runs in a read-only Node process without network permission or provider environment variables. Omega's function model sees tool outputs and selects its next operation. The inputs to the SDK are six vote counts and four flags. There is no original message, answer key or ticket ID. A blocked case bypasses ranking. Python independently recalculates the decision and checks exact tool order. The [official exercise receipt](evidence/omega_eval.json) keeps normalized events and judge scores. The desk displays these recorded scores without invoking the SDK.

## Validate offline

The full test command also needs pytest 8 or 9, available in the active interpreter. The local workspace has a separate runner fallback. No command downloads dependencies or starts a browser.

```sh
python -B scripts/verify_w45_future_agi.py --check
```

The local workspace check verifies the pinned upstream inventory, repeats the actual SDK evaluation in fresh processes, rebuilds and compares artifacts, runs all tests, checks fonts and HTML, and unpacks the clean ZIP in isolation. The portable package cannot inspect the private workspace. Its verifier reproduces all public outputs, checks the stored SDK proof, reruns the JS policy and pytest, and exercises the extracted package. To additionally re-execute the official SDK in that package supply `--bundle` with the verified archive. `python -B scripts/verify_w45_future_agi.py --self-test` runs the smaller public replay without pytest or a vendor archive.

## Routing and privacy model

1. Normalize escaped and full-width text, mask email, phone, card, identity, case reference, credentials, IP and address formats, and check policy signals. Regular expressions cannot recognize every language or unseen encoding. The privacy backstop is a finite projection. No unknown substring can occupy a fact, reply, trace field or checkpoint slot. Do not treat the masked display as anonymization of arbitrary customer records.
2. Distinct signals vote once. Support is the largest queue score divided by the sum of the two leading scores plus one, with each score capped at ten for that ratio. An explicit human request, a strong near tie, insufficient evidence or a score below 0.70 refers to staff. P0 covers takeover, data breach or widespread failure. P1 handles urgency, blocks, suspected intrusion and interruption. Ordinary operational tickets default to P2, general questions to P3.
3. All actions are disabled. Replies come from an approved template set. Pattern detection of abuse is defense in depth. Missing a phrase cannot authorize a refund.
4. [Guard receipts](reports/guard_receipts.jsonl) and [OTLP/HTTP JSON](reports/eval_traces.jsonl) use one record per input. The [scorecard](reports/BENCHMARK.md) is a known synthetic regression benchmark. Only the fixture data, original-view segments and synthetic test code contain example identifiers. Do not replace them with real customer data.

## Future AGI Observe, optional and off by default

After separate approval to transmit telemetry, set `TICKETGUARD_TRACE` to `futureagi` and inject **both** `FI_API_KEY` and `FI_SECRET_KEY` into the runner process through a trusted secret facility. Do not write them to files. Reuse the single-ticket command or `--benchmark` above. Start with one synthetic ticket. This switch sends real, newly timed spans to the [documented collector](https://docs.futureagi.com/docs/observe/reference/otlp-ingestion) in the TicketGuard-AI Observe project. One request per ticket. Only category, decision, counts, guard and grading metadata are exported. No raw text, draft, file path or credentials enter the body. Non-200 responses, malformed results and partial rejection fail closed with exit 3. There is no retry or guarantee that earlier tickets were not accepted. The optional export observes the Python handoff path, not SDK-internal calls. Use the local Omega receipt to inspect those. Durable jobs reject the cloud switch. The offline verifier never enables this path.

This is an unsubmitted local build. Confirm eligibility, prior work, publication rights, prize verification and actual cloud screenshots separately. See [the source review](docs/FUTURE_AGI_GAP_AND_SPEC.md), [submission draft](dist/FUTURE_AGI_SUBMISSION_EN.md) and [speaker script](dist/DEMO_SCRIPT_150S_EN.md). The [MIT license](LICENSE) is a draft pending owner approval and applies only to original project material. Omega remains under its upstream license.
