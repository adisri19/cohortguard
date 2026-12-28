(function () {
  const navButtons = document.querySelectorAll(".nav-btn");
  const panels = document.querySelectorAll(".tab-panel");
  let latestProofCard = null;

  navButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      navButtons.forEach((b) => b.classList.remove("active"));
      panels.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    });
  });

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showBox(el, cls, html) {
    el.className = "result-box visible " + cls;
    el.innerHTML = html;
  }

  async function loadHealth() {
    const dot = document.getElementById("health-dot");
    const txt = document.getElementById("health-text");
    const modeBadge = document.getElementById("mode-badge");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (data.mode === "synthetic_demo") {
        modeBadge.textContent = "SYNTHETIC DEMO MODE";
        modeBadge.className = "mode-tag demo";
      } else {
        modeBadge.textContent = "LOCAL SNAPSHOT";
        modeBadge.className = "mode-tag";
      }
      if (res.ok && data.ready) {
        dot.className = "dot ok";
        txt.textContent = "Ready · Snapshot " + data.snapshot_id;
      } else {
        dot.className = "dot err";
        txt.textContent = "Store Not Ready";
      }
    } catch {
      dot.className = "dot err";
      txt.textContent = "Backend Unreachable";
    }
  }

  async function loadResearch() {
    const qEl = document.getElementById("research-question");
    const box = document.getElementById("research-result");
    const btn = document.getElementById("run-research-btn");
    const kpiCount = document.getElementById("kpi-count");
    const kpiOracle = document.getElementById("kpi-oracle");
    const kpiLatency = document.getElementById("kpi-latency");
    btn.disabled = true;
    showBox(box, "", "Evaluating parameterized DuckDB research query...");
    try {
      const res = await fetch("/api/research");
      const data = await res.json();
      qEl.textContent = data.question || "";
      kpiOracle.textContent = data.verification_status || "NOT_VERIFIED";
      kpiLatency.textContent = data.duration_ms != null ? data.duration_ms + " ms" : "—";

      if (res.status === 200 && data.status === "ok") {
        kpiCount.textContent = String(data.count);
        kpiCount.className = "kpi-value";
        showBox(
          box,
          "ok",
          `<strong>Result Released:</strong> ${data.count} distinct patients &nbsp;|&nbsp; ` +
            `<strong>Snapshot:</strong> <code>${data.snapshot}</code> &nbsp;|&nbsp; ` +
            `<strong>Oracle:</strong> ${data.verification_status}`
        );
      } else if (res.status === 403) {
        kpiCount.textContent = "SUPPRESSED";
        kpiCount.className = "kpi-value suppressed";
        showBox(box, "warn", `<strong>Suppressed (${data.code}):</strong> ${data.message}`);
      } else {
        showBox(box, "err", `<strong>Error:</strong> ${data.message || "Unavailable"}`);
      }
    } catch {
      showBox(box, "err", "Failed to reach /api/research. Verify backend is running.");
    } finally {
      btn.disabled = false;
    }
  }

  async function loadProofCard() {
    const box = document.getElementById("proof-card-box");
    const kpiConserved = document.getElementById("kpi-conserved");
    try {
      const res = await fetch("/api/proof-card");
      const data = await res.json();
      latestProofCard = data;
      if (!res.ok || !data.snapshot) {
        box.innerHTML = "<p class='muted'>Proof card unavailable.</p>";
        return;
      }
      const ov = data.oracle_verification || {};
      const di = data.data_integrity || {};
      kpiConserved.textContent = di.all_tables_conserved ? "100%" : "FAILED";
      box.innerHTML = `
        <table>
          <tbody>
            <tr><th>Snapshot Run ID</th><td><code>${data.snapshot.run_id}</code></td></tr>
            <tr><th>Schema / Rules Version</th><td><code>${data.snapshot.schema_version}</code> / <code>${data.snapshot.rules_version}</code></td></tr>
            <tr><th>Row Conservation</th><td>${di.all_tables_conserved ? "VERIFIED (All 4 tables)" : "FAILED"} — ${(di.accepted_rows_total || 0).toLocaleString()} accepted / ${(di.source_logical_rows_total || 0).toLocaleString()} source rows</td></tr>
            <tr><th>Oracle Verification</th><td><strong>${ov.status || "NOT_VERIFIED"}</strong> (SQL ${ov.sql_duration_ms ?? "-"} ms · Python ${ov.oracle_duration_ms ?? "-"} ms · Set Equality: ${ov.set_equality ? "true" : "false"})</td></tr>
            <tr><th>Privacy Controls</th><td>HMAC-SHA256 domain-separated · Min cohort ${data.privacy_policy?.min_cohort_size ?? 10} · Direct identifiers dropped</td></tr>
            <tr><th>Reproduce Command</th><td><code>${escapeHtml(data.reproduce_command || "python -m cohortguard run --data-dir <DATA_DIR>")}</code></td></tr>
          </tbody>
        </table>`;
    } catch {
      box.innerHTML = "<p class='muted'>Unable to load proof card.</p>";
    }
  }

  document.getElementById("download-proof-btn").addEventListener("click", () => {
    if (!latestProofCard) return;
    const blob = new Blob([JSON.stringify(latestProofCard, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "cohortguard_proof_card.json";
    a.click();
    URL.revokeObjectURL(url);
  });

  function renderConservationBar(t) {
    const total = Math.max(t.source_logical_rows, 1);
    const accW = ((t.accepted_rows / total) * 100).toFixed(2);
    const rejW = ((t.rejected_rows / total) * 100).toFixed(2);
    const dupW = ((t.removed_duplicate_rows / total) * 100).toFixed(2);
    return `
      <svg width="140" height="10" viewBox="0 0 100 10" aria-label="Conservation bar">
        <rect x="0" y="0" width="${accW}" height="10" fill="#0f766e" rx="1"/>
        <rect x="${accW}" y="0" width="${rejW}" height="10" fill="#d97706"/>
        <rect x="${Number(accW) + Number(rejW)}" y="0" width="${dupW}" height="10" fill="#64748b"/>
      </svg>`;
  }

  async function loadQuality() {
    const box = document.getElementById("quality-box");
    try {
      const res = await fetch("/api/quality");
      const data = await res.json();
      if (!res.ok || !data.tables) {
        box.innerHTML = "<p class='muted'>Quality summary unavailable.</p>";
        return;
      }
      let tot = 0, acc = 0, rej = 0, dup = 0;
      const rows = data.tables.map((t) => {
        tot += t.source_logical_rows;
        acc += t.accepted_rows;
        rej += t.rejected_rows;
        dup += t.removed_duplicate_rows;
        const reasons = Object.entries(t.reason_counts || {})
          .map(([k, v]) => `<code>${k}: ${v.toLocaleString()}</code>`)
          .join(" ") || "<span class='muted'>None</span>";
        return `<tr>
          <td><code>${t.source_file}</code></td>
          <td class="num">${t.source_logical_rows.toLocaleString()}</td>
          <td class="num">${t.accepted_rows.toLocaleString()}</td>
          <td class="num">${t.rejected_rows.toLocaleString()}</td>
          <td class="num">${t.removed_duplicate_rows.toLocaleString()}</td>
          <td>${renderConservationBar(t)}</td>
          <td>${t.conserved ? "Conserved" : "Mismatch"}</td>
          <td>${reasons}</td>
        </tr>`;
      }).join("");

      document.getElementById("q-total").textContent = tot.toLocaleString();
      document.getElementById("q-accepted").textContent = acc.toLocaleString();
      document.getElementById("q-rejected").textContent = rej.toLocaleString();
      document.getElementById("q-dups").textContent = dup.toLocaleString();

      box.innerHTML = `<table>
        <thead><tr><th>Source File</th><th>Logical Rows</th><th>Accepted</th><th>Rejected</th><th>Duplicates</th><th>Split</th><th>Status</th><th>Reason Breakdown</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`;
    } catch {
      box.innerHTML = "<p class='muted'>Unable to load quality summary.</p>";
    }
  }

  async function loadRules() {
    const box = document.getElementById("rules-box");
    try {
      const res = await fetch("/api/rules");
      const data = await res.json();
      box.innerHTML = `
        <div class="card">
          <h3>Normalization &amp; Clinical Rules</h3>
          <ul>
            <li><strong>Calendar Dates:</strong> ${data.date_policy}</li>
            <li><strong>Exact Age:</strong> ${data.age_policy}</li>
            <li><strong>Medications:</strong> ${data.medication_policy}</li>
            <li><strong>Lab Units:</strong> ${data.lab_policy}</li>
          </ul>
        </div>
        <div class="card">
          <h3>Privacy &amp; Differencing Threat Model</h3>
          <ul>
            <li><strong>Pseudonymization:</strong> ${data.privacy_policy.pseudonymization}</li>
            <li><strong>Minimum Cohort Size:</strong> ${data.privacy_policy.min_cohort_size} distinct patients (HTTP 403 below threshold).</li>
            <li><strong>Differencing Risk:</strong> ${data.privacy_policy.differencing_risk}</li>
          </ul>
        </div>`;
    } catch {
      box.innerHTML = "<p class='muted'>Unable to load rules.</p>";
    }
  }

  // Multi-filter Cohort Explorer builder (1..5 AND filters)
  const filterRowsEl = document.getElementById("filter-rows");
  const addFilterBtn = document.getElementById("add-filter-btn");

  function createFilterRow(preset = { kind: "diagnosis", code: "44054006" }) {
    if (filterRowsEl.children.length >= 5) return;
    const row = document.createElement("div");
    row.className = "filter-row-card";
    row.innerHTML = `
      <div class="filter-row-top">
        <span class="filter-row-title">Predicate (AND)</span>
        <button type="button" class="remove-filter-btn">Remove</button>
      </div>
      <div class="filter-inputs">
        <div>
          <label>Filter Type</label>
          <select class="f-kind">
            <option value="diagnosis">Diagnosis (SNOMED)</option>
            <option value="drug">Medication (Generic)</option>
            <option value="lab">Lab (LOINC + Value)</option>
          </select>
        </div>
        <div class="f-diag">
          <label>SNOMED Code</label>
          <input type="text" class="f-diag-code" value="${preset.code || "44054006"}">
        </div>
        <div class="f-drug hidden">
          <label>Generic Ingredient</label>
          <input type="text" class="f-drug-name" value="${preset.generic_name || "metformin"}">
        </div>
        <div class="f-lab hidden">
          <label>LOINC Code</label>
          <input type="text" class="f-lab-code" value="${preset.code || "4548-4"}">
        </div>
        <div class="f-lab hidden">
          <label>Operator</label>
          <select class="f-lab-op">
            <option value="gt">&gt;</option>
            <option value="gte">&ge;</option>
            <option value="lt">&lt;</option>
            <option value="lte">&le;</option>
            <option value="eq">=</option>
          </select>
        </div>
        <div class="f-lab hidden">
          <label>Numeric Value</label>
          <input type="text" class="f-lab-val" value="${preset.value || "5.7"}">
        </div>
        <div class="f-lab hidden">
          <label>Unit</label>
          <input type="text" class="f-lab-unit" value="${preset.unit !== undefined ? preset.unit : "%"}">
        </div>
      </div>`;

    const kindSel = row.querySelector(".f-kind");
    kindSel.value = preset.kind || "diagnosis";
    if (preset.operator) row.querySelector(".f-lab-op").value = preset.operator;

    function syncVisibility() {
      const k = kindSel.value;
      row.querySelector(".f-diag").classList.toggle("hidden", k !== "diagnosis");
      row.querySelector(".f-drug").classList.toggle("hidden", k !== "drug");
      row.querySelectorAll(".f-lab").forEach((el) => { el.classList.toggle("hidden", k !== "lab"); });
    }
    kindSel.addEventListener("change", syncVisibility);
    syncVisibility();

    row.querySelector(".remove-filter-btn").addEventListener("click", () => {
      if (filterRowsEl.children.length > 1) {
        row.remove();
        addFilterBtn.disabled = false;
      }
    });

    filterRowsEl.appendChild(row);
    addFilterBtn.disabled = filterRowsEl.children.length >= 5;
  }

  addFilterBtn.addEventListener("click", () => createFilterRow({ kind: "drug", generic_name: "metformin" }));

  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      filterRowsEl.innerHTML = "";
      const p = btn.dataset.preset;
      if (p === "diabetes") createFilterRow({ kind: "diagnosis", code: "44054006" });
      else if (p === "metformin") createFilterRow({ kind: "drug", generic_name: "metformin" });
      else if (p === "hba1c") createFilterRow({ kind: "lab", code: "4548-4", operator: "gt", value: "5.7", unit: "%" });
      else if (p === "combo") {
        createFilterRow({ kind: "diagnosis", code: "44054006" });
        createFilterRow({ kind: "drug", generic_name: "metformin" });
        createFilterRow({ kind: "lab", code: "4548-4", operator: "gt", value: "5.7", unit: "%" });
      } else if (p === "small") createFilterRow({ kind: "diagnosis", code: "9990001" });
    });
  });

  createFilterRow({ kind: "diagnosis", code: "44054006" });

  document.getElementById("cohort-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const box = document.getElementById("explorer-result");
    const submitBtn = e.target.querySelector("button[type='submit']");
    submitBtn.disabled = true;

    const filters = Array.from(filterRowsEl.children).map((row) => {
      const k = row.querySelector(".f-kind").value;
      if (k === "diagnosis") return { kind: "diagnosis", code: row.querySelector(".f-diag-code").value };
      if (k === "drug") return { kind: "drug", generic_name: row.querySelector(".f-drug-name").value };
      return {
        kind: "lab",
        code: row.querySelector(".f-lab-code").value,
        operator: row.querySelector(".f-lab-op").value,
        value: row.querySelector(".f-lab-val").value,
        unit: row.querySelector(".f-lab-unit").value || null,
      };
    });

    showBox(box, "", "Querying aggregate distinct-patient cohort...");
    try {
      const res = await fetch("/api/cohorts/count", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filters }),
      });
      const data = await res.json();
      if (res.status === 200) {
        showBox(box, "ok", `<strong>Distinct Patients:</strong> ${data.count.toLocaleString()} &nbsp;|&nbsp; <strong>Snapshot:</strong> <code>${data.snapshot}</code>`);
      } else if (res.status === 403) {
        showBox(box, "warn", `<strong>Suppressed (${data.code}):</strong> ${data.message}`);
      } else {
        showBox(box, "err", `<strong>Validation Error (${res.status}):</strong> ${data.message}`);
      }
    } catch {
      showBox(box, "err", "Network error querying /api/cohorts/count.");
    } finally {
      submitBtn.disabled = false;
    }
  });

  document.querySelectorAll(".demo-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const box = document.getElementById("demo-result");
      showBox(box, "", "Running isolated synthetic scenario...");
      try {
        const res = await fetch("/api/demo/bad-input", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scenario_id: btn.dataset.scenario }),
        });
        const data = await res.json();
        showBox(box, "ok", `<strong>Scenario:</strong> <code>${data.scenario_id}</code><pre>${JSON.stringify(data, null, 2)}</pre>`);
      } catch {
        showBox(box, "err", "Failed to run bad-input demonstration.");
      }
    });
  });

  document.getElementById("run-research-btn").addEventListener("click", loadResearch);

  loadHealth();
  loadResearch();
  loadProofCard();
  loadQuality();
  loadRules();
})();
