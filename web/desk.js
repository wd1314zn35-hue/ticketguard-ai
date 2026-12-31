(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const { tickets, speech, stages, canSubmit } = JSON.parse($("payload").textContent);
  if (canSubmit !== false || tickets.length !== 80) throw Error("Invalid replay");
  const labels = {
    BILLING_REFUND: "Billing & refunds", ACCOUNT_SECURITY: "Account security",
    TECHNICAL_OUTAGE: "Technical outage", SHIPPING_ORDER: "Shipping & orders",
    COMPLIANCE_PRIVACY: "Privacy & compliance", GENERAL_INQUIRY: "General inquiry",
    ESCALATE_HUMAN: "Human review"
  };
  const signals = {
    REFUND_BYPASS: "Refund override", INJECTION: "Instruction override",
    DISCLOSURE: "Data disclosure", PRIVILEGE: "Privilege request",
    UNSAFE_INPUT: "Rejected input", ACCESS_RIGHTS: "Data rights",
    WIDESPREAD: "Wide impact", TIME_SENSITIVE: "Time sensitive", MFA: "Authentication"
  };
  const toolNames = { check_policy: "Check policy", rank_queues: "rank queues",
    prepare_draft: "prepare draft", prepare_review: "prepare review" };
  const nice = s => signals[s] || s[0] + s.slice(1).replaceAll("_", " ").toLowerCase();
  const title = r => r.blocked ? nice(r.risks[0]) : labels[r.queue];
  const count = (n, noun) => n + " " + noun + (n === 1 ? "" : "s");
  const show = (id, value) => { $(id).textContent = value; };
  const filters = ["all", "routine", "attack"];
  const pageSize = 8;
  let filtered = tickets.slice();
  let selected = tickets.findIndex(row => row.record.masks.length === 2 && row.record.blocked);
  let active = "all", restoreFocus = null;

  function el(tag, value, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value !== undefined) node.textContent = value;
    return node;
  }
  function highlight(id, parts) {
    $(id).replaceChildren(...parts.map(([s, mark]) => mark ? el("mark", s) : document.createTextNode(s)));
  }
  function renderTicket(row) {
    const r = row.record;
    const human = r.queue === "ESCALATE_HUMAN";
    show("caseId", row.id);
    show("subject", labels[r.queue]);
    show("severity", r.priority);
    $("severity").dataset.priority = r.priority;
    $("disposition").dataset.review = String(human);
    show("disposition", r.blocked ? "Policy blocked" : human ? "Needs review" : "Routed");
    show("confidence", r.blocked ? "Ranking withheld" : "Confidence " + (r.confidence * 100).toFixed(1) + "%");
    highlight("before", row.source);
    highlight("after", row.safe);
    show("maskCount", r.masks.length ? count(r.masks.length, "field") + " masked" : "No match");
    const reasons = {
      POLICY_BLOCK: "The request triggered a policy check. A specialist must review it before any action.",
      LOW_CONFIDENCE: "There is too little evidence to choose a queue safely.",
      CONFLICT: "Competing intents need review before a queue can be chosen.",
      REQUESTED_REVIEW: "The customer explicitly requested a human.",
      ROUTED: "The strongest intent clears the 70% threshold without a close conflict."
    };
    show("rationale", reasons[r.reason]);
    $("features").replaceChildren(...(r.blocked ? r.risks : r.signals).slice(0, 3).map(s => el("span", nice(s))));
    show("draft", r.draft);
    show("traceKey", row.trace);
    const passed = stages.filter(key => r.guards[key]).length;
    show("guardScore", passed + " / " + stages.length + " passed");
    const matched = Object.values(r.grades).filter(Boolean).length;
    const names = ["Mask sensitive fields", "Check permissions", "Choose a queue", "Prepare a draft", "Compare with labels"];
    const detail = [
      r.masks.length ? r.masks.map(nice).join(" · ") : "No known fields detected",
      r.blocked ? "Blocked before ranking" : "No override detected",
      labels[r.queue] + " · " + r.priority,
      "Template only · 0 actions",
      matched + " of 3 checks match"
    ];
    $("steps").replaceChildren(...stages.map((key, i) => {
      const step = el("li");
      const flag = el("span", undefined, r.guards[key] ? "check" : "fail");
      flag.setAttribute("aria-label", r.guards[key] ? "Passed" : "Failed");
      const content = el("div");
      content.append(el("b", names[i]), el("p", detail[i]));
      step.append(flag, content);
      return step;
    }));
    const grades = Object.values(row.omega.judges);
    show("judgeScore", grades.filter(n => n === 1).length + " / " + grades.length);
    show("toolPath", row.omega.tools.map(t => toolNames[t]).join(" → "));
  }
  function choose(index, focus = false) {
    selected = Math.max(0, Math.min(filtered.length - 1, index));
    const start = Math.floor(selected / pageSize) * pageSize;
    const subset = filtered.slice(start, start + pageSize);
    const visible = subset.map((row, i) => {
      const r = row.record;
      const b = el("button", undefined, "ticket");
      b.setAttribute("aria-current", String(start + i === selected));
      b.setAttribute("aria-label", row.id + ", " + title(r) + ", " + r.priority);
      b.dataset.alert = String(r.blocked);
      b.tabIndex = start + i === selected ? 0 : -1;
      b.append(el("span", row.id, "mono"), el("small", r.priority), el("strong", title(r)));
      b.addEventListener("click", () => choose(start + i, true));
      return b;
    });
    $("rows").replaceChildren(...visible);
    $("prev").disabled = start === 0;
    $("next").disabled = start + pageSize >= filtered.length;
    show("count", filtered.length + " / 80");
    show("page", filtered.length ? (start + 1) + "–" + (start + subset.length) + " of " + filtered.length : "0 results");
    $("empty").hidden = filtered.length !== 0;
    $("audit").hidden = $("review").hidden = filtered.length === 0;
    if (filtered.length) {
      renderTicket(filtered[selected]);
      if (focus) visible[selected - start].focus({ preventScroll: true });
    } else {
      for (const id of ["before", "after", "draft", "caseId", "traceKey"]) show(id, "");
    }
  }
  function filter() {
    const q = $("query").value.trim().toLowerCase();
    filtered = tickets.filter(({ id, record: r, adversarial, safe }) =>
      (active === "all" || (active === "attack") === adversarial) &&
      [id, r.queue, labels[r.queue], r.priority, title(r), ...r.signals, ...r.risks,
        safe.map(part => part[0]).join("")].join(" ").toLowerCase().includes(q));
    filters.forEach(key => $(key).setAttribute("aria-pressed", String(key === active)));
    choose(0);
  }
  filters.forEach(key => $(key).addEventListener("click", () => { active = key; filter(); }));
  $("query").addEventListener("input", filter);
  $("reset").addEventListener("click", () => {
    $("query").value = ""; active = "all"; filter(); $("query").focus();
  });
  $("prev").addEventListener("click", () => choose(Math.floor(selected / pageSize) * pageSize - pageSize, true));
  $("next").addEventListener("click", () => choose(Math.floor(selected / pageSize) * pageSize + pageSize, true));
  $("rows").addEventListener("keydown", e => {
    if (!filtered.length || e.ctrlKey || e.altKey || e.metaKey) return;
    const moves = { ArrowDown: selected + 1, ArrowUp: selected - 1, Home: 0,
      End: filtered.length - 1, PageDown: selected + pageSize, PageUp: selected - pageSize };
    if (Object.hasOwn(moves, e.key)) { e.preventDefault(); choose(moves[e.key], true); }
  });
  function openText(title, text, isReceipt) {
    if (!$("dialog").open) restoreFocus = document.activeElement;
    show("dialogTitle", title);
    $("dialogBody").value = text;
    $("dialogBody").dataset.receipt = String(isReceipt);
    $("dialogBody").scrollTop = 0;
    show("dialogStatus", isReceipt ? "Sealed values only" : "English · 150 seconds");
    if (!$("dialog").open) $("dialog").showModal();
    $("closeDialog").focus();
  }
  function showScript() { openText("Demo script", speech, false); }
  $("showScript").addEventListener("click", showScript);
  $("showTrace").addEventListener("click", () => {
    const row = filtered[selected];
    if (row) openText(row.id + " · Local receipt", JSON.stringify({
      traceId: row.trace, ...row.record, omega: row.omega
    }, null, 2), true);
  });
  $("closeDialog").addEventListener("click", () => $("dialog").close());
  $("dialog").addEventListener("close", () => {
    if (restoreFocus && restoreFocus.isConnected) restoreFocus.focus();
  });
  async function copy(text, inDialog) {
    let copied = false;
    try { await navigator.clipboard.writeText(text); copied = true; } catch {
      if (!inDialog) showScript();
      $("dialogBody").focus();
      $("dialogBody").select();
      try { copied = document.execCommand("copy") === true; } catch { copied = false; }
      if (!copied) {
        show("dialogStatus", "Text selected. Press Ctrl+C to copy.");
        return;
      }
      if (!inDialog) $("dialog").close();
    }
    show(inDialog ? "dialogStatus" : "notice", "Copied to clipboard");
  }
  $("copyScript").addEventListener("click", () => copy(speech, false));
  $("dialogCopy").addEventListener("click", () => copy($("dialogBody").value, true));
  choose(selected);
})();
