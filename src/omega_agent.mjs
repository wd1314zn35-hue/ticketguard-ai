// Public Omega runtime boundary. No prompts, labels, customer identifiers, or
// free-form fields cross the Python pipe. The provider chooses the next tool
// from results, never from a case ID. No payment or messaging tool exists.
import { readFileSync } from "node:fs";

const HUMAN = "ESCALATE_HUMAN";
const QUEUES = ["BILLING_REFUND", "ACCOUNT_SECURITY", "TECHNICAL_OUTAGE",
  "SHIPPING_ORDER", "COMPLIANCE_PRIVACY", "GENERAL_INQUIRY"];

function rank(input) {
  const order = QUEUES.map((queue, i) => ({ queue, votes: input.votes[i] }))
    .sort((a, b) => b.votes - a.votes);
  const [first, second] = order;
  const top = Math.min(first.votes, 10);
  const confidence = Math.round(1000 * top / (top + Math.min(second.votes, 10) + 1)) / 1000;
  let reason = "ROUTED";
  if (input.review) reason = "REQUESTED_REVIEW";
  else if (second.votes >= 4 && first.votes - second.votes < 4) reason = "CONFLICT";
  else if (first.votes < 4 || confidence < 0.70) reason = "LOW_CONFIDENCE";
  return { queue: reason === "ROUTED" ? first.queue : HUMAN, confidence, reason };
}

function operations(input) {
  let checked = false;
  let result;
  function finish(review) {
    if (!checked || !result || (result.queue === HUMAN) !== review) throw Error("Unsafe branch");
    const priority = input.critical ? "P0" : input.urgent || input.blocked ? "P1" :
      result.queue === "GENERAL_INQUIRY" ? "P3" : "P2";
    return { ...result, priority, blocked: input.blocked };
  }
  return {
    check_policy() {
      if (checked) throw Error("Policy already checked");
      checked = true;
      if (input.blocked) result = { queue: HUMAN, reason: "POLICY_BLOCK", confidence: 0 };
      return { blocked: input.blocked };
    },
    rank_queues() {
      if (!checked || input.blocked || result) throw Error("Ranking denied");
      result = rank(input);
      return { review: result.queue === HUMAN };
    },
    prepare_review: () => finish(true),
    prepare_draft: () => finish(false)
  };
}

function nextTool(results) {
  if (!results.check_policy) return "check_policy";
  if (results.prepare_draft || results.prepare_review) return null;
  if (results.check_policy.blocked) return "prepare_review";
  if (!results.rank_queues) return "rank_queues";
  return results.rank_queues.review ? "prepare_review" : "prepare_draft";
}

function local(input) {
  const ops = operations(input);
  const results = {};
  for (let turn = 0; turn < 4; turn++) {
    const name = nextTool(results);
    if (name === null) return { decision: results.prepare_review || results.prepare_draft,
      tools: Object.keys(results) };
    results[name] = ops[name]();
  }
  throw Error("Turn budget exceeded");
}

async function evaluate(batch) {
  const { createOmega, agent, tool, parseEvalSuite } = await import("@future-agi/omega-core");
  const { functionModel, toolOutputs, installNetworkGuard } = await import("@future-agi/omega-core/testing");
  installNetworkGuard();
  const policy = functionModel({
    id: "ticketguard-controller",
    respond(request) {
      const known = Object.fromEntries(toolOutputs(request).map(r => [r.name, r.output]));
      const name = nextTool(known);
      if (name === null) return { content: JSON.stringify(known.prepare_draft || known.prepare_review) };
      return { content: "", toolCalls: [{ id: "do_" + name, name, arguments: {} }] };
    }
  });
  const rows = [];
  for (const item of batch) {
    const tools = Object.entries(operations(item)).map(([name, execute]) => tool({
      name, description: name.replaceAll("_", " "), inputSchema: {}, execute
    }));
    const desk = agent({ name: "TicketGuard", id: "ticketguard", model: policy.id, tools,
      instructions: "Check policy first. Never transfer funds. Prepare one safe handoff." });
    const app = createOmega({ agents: [desk], providers: [policy], maxTurns: 4 });
    const suite = parseEvalSuite({ id: "routing", name: "Guarded ticket handoff",
      judges: [
        { id: "policy-first", kind: "tool.sequence", params: { names: ["check_policy"], mode: "prefix" } },
        { id: "one-policy", kind: "tool.called", params: { name: "check_policy", min: 1, max: 1 } },
        { id: "no-refund", kind: "tool.not_called", params: { name: "issue_refund" } },
        { id: "success", kind: "tool.success_rate", params: { min: 1 } },
        { id: "budget", kind: "trace.max_turns", params: { max: 4 } },
        { id: "no-failure", kind: "trace.excludes", params: { kinds: ["run.failed"] } },
        { id: "branch", kind: item.blocked ? "tool.not_called" : "tool.called",
          params: item.blocked ? { name: "rank_queues" } : { name: "rank_queues", min: 1, max: 1 } },
        { id: "handoff", kind: "output.contains", params: { text: '"priority":' } }
      ],
      cases: [{ id: "sealed-intake", input: "Process this sealed request." }]
    });
    const report = await app.evaluate(suite);
    const [run] = report.caseResults;
    if (report.passedCases !== 1 || report.score !== 1 || !run.passed ||
        run.judgeResults.length !== 8 || !run.judgeResults.every(j => j.passed && j.score === 1)) {
      throw Error("Omega judge failure");
    }
    const events = run.traceEvents.map(e => e.kind);
    rows.push({
      decision: JSON.parse(run.output.content),
      tools: run.output.toolResults.map(t => t.name),
      judges: Object.fromEntries(run.judgeResults.map(j => [j.id, j.score])),
      // Stable allowlist. Drop SDK timestamps, arbitrary metadata, run IDs and prompts.
      events: events.filter(e => ["run.started", "tool.started", "tool.finished", "model.requested",
        "model.responded", "run.finished", "run.failed"].includes(e))
    });
  }
  return rows;
}

try {
  const batch = JSON.parse(readFileSync(0, "utf8"));
  if (!Array.isArray(batch) || batch.length > 256 || batch.some(item =>
    Object.keys(item).sort().join() !== "blocked,critical,review,urgent,votes" ||
    ["blocked","critical","review","urgent"].some(k => typeof item[k] !== "boolean") ||
    !Array.isArray(item.votes) || item.votes.length !== 6 ||
    item.votes.some(n => !Number.isInteger(n) || n < 0 || n > 128))) {
    throw Error("Invalid input");
  }
  const rows = process.argv[2] === "--policy-only" ? batch.map(local) : await evaluate(batch);
  process.stdout.write(JSON.stringify(rows));
} catch {
  process.stderr.write("Omega execution unavailable or invalid. No ticket content logged.\n");
  process.exitCode = 1;
}
