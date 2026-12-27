(function () {
  const navButtons = document.querySelectorAll(".nav-btn");
  const panels = document.querySelectorAll(".tab-panel");

  navButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      navButtons.forEach((b) => b.classList.remove("active"));
      panels.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    });
  });

  function showBox(el, cls, html) {
    el.className = "result-box visible " + cls;
    el.innerHTML = html;
  }

  async function loadHealth() {
    const dot = document.getElementById("health-dot");
    const txt = document.getElementById("health-text");
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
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
    btn.disabled = true;
    showBox(box, "", "Running research query...");
    try {
      const res = await fetch("/api/research");
      const data = await res.json();
      qEl.textContent = data.question || "";
      if (res.status === 200 && data.status === "ok") {
        showBox(
          box,
          "ok",
          `<strong>Distinct Patients:</strong> ${data.count} &nbsp;|&nbsp; ` +
            `<strong>Oracle:</strong> ${data.verification_status} &nbsp;|&nbsp; ` +
            `<strong>SQL Time:</strong> ${data.duration_ms} ms`
        );
      } else if (res.status === 403) {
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
    try {
      const res = await fetch("/api/proof-card");
      const data = await res.json();
      if (!res.ok || !data.snapshot) {
        box.innerHTML = "<p class='muted'>Proof card unavailable.</p>";
        return;
      }
      const ov = data.oracle_verification || {};
      const di = data.data_integrity || {};
      box.innerHTML = `
        <table>
          <tbody>
            <tr><th>Snapshot Run ID</th><td><code>${data.snapshot.run_id}</code></td></tr>
            <tr><th>Rules / Schema</th><td>${data.snapshot.rules_version} / ${data.snapshot.schema_version}</td></tr>
            <tr><th>Row Conservation</th><td>${di.all_tables_conserved ? "VERIFIED (All 4 tables)" : "FAILED"} (${di.accepted_rows_total || 0} accepted / ${di.source_logical_rows_total || 0} source)</td></tr>
            <tr><th>Oracle Agreement</th><td>${ov.status || "NOT_VERIFIED"} (SQL ${ov.sql_duration_ms ?? "-"} ms / Python ${ov.oracle_duration_ms ?? "-"} ms)</td></tr>
            <tr><th>Privacy Policy</th><td>HMAC-SHA256 pseudonymized · Min cohort ${data.privacy_policy?.min_cohort_size ?? 10}</td></tr>
          </tbody>
        </table>`;
    } catch {
      box.innerHTML = "<p class='muted'>Unable to load proof card.</p>";
    }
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
      const rows = data.tables
        .map(
          (t) => `<tr>
            <td><code>${t.source_file}</code></td>
            <td>${t.source_logical_rows.toLocaleString()}</td>
            <td>${t.accepted_rows.toLocaleString()}</td>
            <td>${t.rejected_rows.toLocaleString()}</td>
            <td>${t.removed_duplicate_rows.toLocaleString()}</td>
            <td>${t.conserved ? "Conserved" : "Mismatch"}</td>
            <td><code>${JSON.stringify(t.reason_counts)}</code></td>
          </tr>`
        )
        .join("");
      box.innerHTML = `<table>
        <thead><tr><th>Source File</th><th>Logical Rows</th><th>Accepted</th><th>Rejected</th><th>Duplicates</th><th>Conservation</th><th>Reason Breakdown</th></tr></thead>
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
        <ul>
          <li><strong>Dates:</strong> ${data.date_policy}</li>
          <li><strong>Age:</strong> ${data.age_policy}</li>
          <li><strong>Medications:</strong> ${data.medication_policy}</li>
          <li><strong>Labs:</strong> ${data.lab_policy}</li>
          <li><strong>Pseudonymization:</strong> ${data.privacy_policy.pseudonymization}</li>
          <li><strong>Differencing Risk:</strong> ${data.privacy_policy.differencing_risk}</li>
        </ul>`;
    } catch {
      box.innerHTML = "<p class='muted'>Unable to load rules.</p>";
    }
  }

  const filterKind = document.getElementById("filter-kind");
  filterKind.addEventListener("change", () => {
    document.getElementById("diagnosis-fields").classList.toggle("hidden", filterKind.value !== "diagnosis");
    document.getElementById("drug-fields").classList.toggle("hidden", filterKind.value !== "drug");
    document.getElementById("lab-fields").classList.toggle("hidden", filterKind.value !== "lab");
  });

  document.getElementById("cohort-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const box = document.getElementById("explorer-result");
    const submitBtn = e.target.querySelector("button[type='submit']");
    submitBtn.disabled = true;
    const kind = filterKind.value;
    let flt;
    if (kind === "diagnosis") {
      flt = { kind: "diagnosis", code: document.getElementById("diag-code").value };
    } else if (kind === "drug") {
      flt = { kind: "drug", generic_name: document.getElementById("drug-name").value };
    } else {
      flt = {
        kind: "lab",
        code: document.getElementById("lab-code").value,
        operator: document.getElementById("lab-op").value,
        value: document.getElementById("lab-val").value,
        unit: document.getElementById("lab-unit").value || null,
      };
    }

    showBox(box, "", "Querying aggregate cohort...");
    try {
      const res = await fetch("/api/cohorts/count", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filters: [flt] }),
      });
      const data = await res.json();
      if (res.status === 200) {
        showBox(box, "ok", `<strong>Distinct Patients:</strong> ${data.count} (Snapshot <code>${data.snapshot}</code>)`);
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
        showBox(box, "ok", `<strong>Scenario:</strong> ${data.scenario_id}<pre>${JSON.stringify(data, null, 2)}</pre>`);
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
