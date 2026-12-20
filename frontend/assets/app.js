(function () {
  "use strict";

  let universe = null;
  let activeTicker = "DE";
  let rbacRole = "public";
  let hitlCount = 0;

  function showRbacBanner(msg) {
    const el = document.getElementById("rbac-banner");
    if (!msg) {
      el.classList.add("hidden");
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function renderPills() {
    const wrap = document.getElementById("issuer-pills");
    wrap.innerHTML = "";
    universe.issuers.forEach((is) => {
      const locked = is.restricted && rbacRole === "public";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "issuer-btn" + (is.ticker === activeTicker ? " active" : "") + (locked ? " locked" : "");
      btn.innerHTML = `<span class="mono">${is.ticker}</span><span>${locked ? "\uD83D\uDD12 Restricted" : is.name.split(" ")[0]}</span>`;
      btn.addEventListener("click", () => {
        if (locked) {
          showRbacBanner(
            "RBAC Policy Enforced (HTTP 403): Public Research Analyst role cannot query wall-crossed Deal Room issuer 'DEAL_X'. Switch RBAC Scope to Restricted Wall-Crossed to test authorization."
          );
          return;
        }
        showRbacBanner(
          is.restricted
            ? "Wall-Crossed RBAC Authorized: Zero-data-retention deal-room session active for Project Meridian (DEAL_X)."
            : ""
        );
        activeTicker = is.ticker;
        renderAll();
      });
      wrap.appendChild(btn);
    });
  }

  async function logHitl(ticker, quoteId, action, btnEl) {
    hitlCount += 1;
    btnEl.classList.add(action === "approve" ? "approved" : "flagged");
    btnEl.textContent = action === "approve" ? "\u2713 Approved" : "\u2691 Queued for Eval";
    document.getElementById("hitl-counter").textContent =
      `HITL Queue: ${hitlCount} feedback trace${hitlCount === 1 ? "" : "s"} logged`;

    try {
      await fetch("/api/hitl/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-RBAC-Role": rbacRole },
        body: JSON.stringify({
          ticker,
          quote_id: quoteId,
          action,
          analyst_note: action === "override" ? "Analyst flagged for golden eval regression" : "Verified accurate",
        }),
      });
    } catch (_e) {
      // Static hosting mode keeps trace in-memory
    }
  }

  function renderEvals() {
    if (!universe.evals) return;
    document.getElementById("eval-badge").textContent =
      `${universe.evals.passed}/${universe.evals.total} Evals Passing`;
    document.getElementById("evals-tbody").innerHTML = universe.evals.results
      .map(
        (r) => `
        <tr>
          <td class="mono">${r.id}</td>
          <td>${r.category}</td>
          <td class="mono">${r.ticker}</td>
          <td class="mono">${r.check}</td>
          <td><span class="tag ${r.passed ? "tag-green" : "tag-red"} mono">${r.passed ? "PASS" : "FAIL"}</span></td>
          <td class="mono">${r.detail}</td>
        </tr>
      `
      )
      .join("");
  }

  function renderAll() {
    if (!universe) return;
    renderPills();
    renderEvals();

    const is = universe.issuers.find((x) => x.ticker === activeTicker) || universe.issuers[0];
    document.getElementById("call-title").textContent = `${is.name} (${is.ticker}) · ${is.quarter}`;
    const driftStr = is.drift_5d_pct !== null ? `${is.drift_5d_pct >= 0 ? "+" : ""}${is.drift_5d_pct.toFixed(1)}%` : "N/A";
    document.getElementById("call-sub").textContent =
      `Transcript grounded · Post-call 5D drift: ${driftStr} · ${is.quotes.length} scored Q&A segment${is.quotes.length === 1 ? "" : "s"}`;

    const r = is.rubric;
    const scores = [
      { k: "Guidance Tone", v: `${r.guidance_tone.toFixed(1)} / 10`, d: `${r.guidance_delta >= 0 ? "+" : ""}${r.guidance_delta.toFixed(1)} QoQ`, c: r.guidance_delta >= 0 ? "#15803D" : "#B91C1C" },
      { k: "CFO Hedging Index", v: `${r.cfo_hedging.toFixed(1)} / 10`, d: `${r.cfo_hedging_delta >= 0 ? "+" : ""}${r.cfo_hedging_delta.toFixed(1)} QoQ`, c: r.cfo_hedging_delta <= 0 ? "#15803D" : "#B45309" },
      { k: "Q&A Evasiveness", v: `${r.qa_evasiveness.toFixed(1)} / 10`, d: `${r.qa_evasiveness_delta >= 0 ? "+" : ""}${r.qa_evasiveness_delta.toFixed(1)} QoQ`, c: r.qa_evasiveness_delta <= 0 ? "#15803D" : "#B45309" },
      { k: "5D Post-Call Drift", v: driftStr, d: is.drift_5d_pct >= 0 ? "Outperform" : "Underperform", c: is.drift_5d_pct >= 0 ? "#15803D" : "#B91C1C" },
    ];

    document.getElementById("score-grid").innerHTML = scores
      .map(
        (s) => `
        <div class="score-box">
          <span class="score-k">${s.k}</span>
          <span class="score-v mono">${s.v}</span>
          <span class="score-d mono" style="color:${s.c};">${s.d}</span>
        </div>
      `
      )
      .join("");

    const qWrap = document.getElementById("quotes-wrap");
    qWrap.innerHTML = is.quotes
      .map(
        (q) => `
        <div class="quote-card">
          <div class="quote-head">
            <strong class="mono">${q.speaker} <span style="color:#64748B;font-weight:400;">[${q.id}]</span></strong>
            <span class="tag tag-${q.severity}">${q.tag}</span>
          </div>
          <div class="quote-text">"${q.text}"</div>
          <div class="quote-foot">
            <span>${q.reason}</span>
            <div class="hitl-actions">
              <button type="button" class="btn-sm" data-act="approve" data-qid="${q.id}">Approve Label</button>
              <button type="button" class="btn-sm" data-act="override" data-qid="${q.id}">Log HITL Override</button>
            </div>
          </div>
        </div>
      `
      )
      .join("");

    qWrap.querySelectorAll(".btn-sm").forEach((b) => {
      b.addEventListener("click", () => logHitl(is.ticker, b.dataset.qid, b.dataset.act, b));
    });

    document.getElementById("bridge-tbody").innerHTML = is.bridge.rows
      .map(
        (row) => `
        <tr class="${row.is_total ? "total-row" : ""}">
          <td>${row.label}</td>
          <td class="num mono">$${row.prior_m.toLocaleString("en-US", { maximumFractionDigits: 0 })}</td>
          <td class="num mono">$${row.curr_m.toLocaleString("en-US", { maximumFractionDigits: 0 })}</td>
          <td class="num mono">${row.qoq_pct >= 0 ? "+" : ""}${row.qoq_pct.toFixed(1)}%</td>
        </tr>
      `
      )
      .join("");

    document.getElementById("py-trace").textContent = is.bridge.python_verification_expr;
  }

  function wireControls() {
    document.getElementById("rbac-role").addEventListener("change", (e) => {
      rbacRole = e.target.value;
      if (rbacRole === "public" && activeTicker === "DEAL_X") {
        activeTicker = "DE";
      }
      showRbacBanner("");
      renderAll();
    });

    document.querySelectorAll(".wb-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".wb-tab").forEach((t) => {
          t.classList.remove("active");
          t.setAttribute("aria-selected", "false");
        });
        document.querySelectorAll(".wb-panel").forEach((p) => p.classList.remove("active"));
        tab.classList.add("active");
        tab.setAttribute("aria-selected", "true");
        document.getElementById(`wb-${tab.dataset.wb}`).classList.add("active");
      });
    });

    document.querySelectorAll(".chip-btn").forEach((chip) => {
      chip.addEventListener("click", () => {
        document.getElementById("qa-question").value = chip.dataset.q;
        document.getElementById("qa-question").focus();
      });
    });

    document.getElementById("qa-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const q = document.getElementById("qa-question").value.trim();
      const code = document.getElementById("qa-code").value.trim();
      const status = document.getElementById("qa-status");
      const out = document.getElementById("qa-answer");
      if (!q || !code) return;

      status.textContent = "Running zero-retention grounded query...";
      out.classList.add("hidden");
      try {
        const res = await fetch("/api/qa", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-RBAC-Role": rbacRole },
          body: JSON.stringify({ ticker: activeTicker, question: q, access_code: code }),
        });
        const data = await res.json();
        if (!res.ok) {
          status.textContent = data.detail || "Unable to complete query.";
          return;
        }
        out.textContent = data.answer;
        out.classList.remove("hidden");
        document.getElementById("telemetry-stat").textContent =
          `${data.latency_ms}ms · $${Number(data.estimated_cost_usd).toFixed(4)}`;
        const rem = data.quota ? data.quota.user_remaining : 0;
        status.textContent = `Grounded answer (${data.source}, ${data.latency_ms}ms, ${rem} queries remaining).`;
      } catch (_err) {
        status.textContent =
          "Live transcript Q&A requires the local API service. Static snapshot mode displays all Python GAAP bridges, evals, and HITL controls.";
      }
    });
  }

  async function init() {
    wireControls();
    try {
      const resp = await fetch("data/universe.json");
      if (!resp.ok) throw new Error("Static snapshot missing");
      universe = await resp.json();
    } catch (_e) {
      const resp = await fetch("/api/universe", { headers: { "X-RBAC-Role": "restricted" } });
      universe = await resp.json();
    }
    renderAll();
  }

  init();
})();
