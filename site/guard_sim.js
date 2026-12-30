(() => {
  "use strict";
  const GH = "https://github.com/ANKITRA-J/omega/blob/main/";

  // Decode 32-bit trace word using src/project.v line 191:
  // trace_din <= {cause, who, pcs[who*8+:8], delta, observed};
  function decodeTrace(word) {
    const u = word >>> 0;
    return {
      hex: "0x" + u.toString(16).padStart(8, "0"),
      cause: (u >>> 28) & 0xf,
      engine: (u >>> 26) & 0x3,
      pc: (u >>> 18) & 0xff,
      delta: (u >>> 8) & 0x3ff,
      obs: "0x" + (u & 0xff).toString(16).padStart(2, "0")
    };
  }

  const CAUSE_META = [
    { id: 0, name: "Allow",               short: "No violation",                desc: "Write passes ownership, drive-class, timing, and policy checks." },
    { id: 1, name: "Unowned / unpermitted", short: "bad (src/guard.v:61)",      desc: "Engine requested a pin owned by another engine or assigned to class 0/3." },
    { id: 2, name: "Open-drain high",     short: "high (src/guard.v:62)",       desc: "Engine requested active push-pull high (act == 1) on an open-drain pad." },
    { id: 3, name: "Low-hold timeout",    short: "expire (src/guard.v:63)",     desc: "Owned pad stayed driven low past its configured low_ticks limit." },
    { id: 4, name: "Min active width",    short: "runt (src/guard.v:63)",       desc: "Engine attempted to change or release an active pad before r[19:16] clocks." },
    { id: 5, name: "Min idle turnaround", short: "turn (src/guard.v:64)",       desc: "Engine attempted to re-enable an idle pad before r[23:20] clocks." },
    { id: 6, name: "Policy monitor abort",short: "policy_abort (src/guard.v:63)", desc: "Autonomous state table matched observed pad levels and asserted abort (highest priority)." }
  ];

  // Strictly archived, verbatim recorded data from repo logs.
  const REPLAYS = [
    {
      id: "pi3_veto",
      label: "Concurrent I²C + SPI + P7",
      scope: "60 MHz Arty A7 · on-FPGA peers",
      summary: "Engine 3 tries to drive open-drain P7 high while SPI (0xa5c325) and I²C (0x8c) run concurrently. The guard blocks P7 on the deciding edge and records trace 0x2c180613 at I²C count 82. All 18/18 pi3 trials passed. (A separate paired RTL sim recorded cycle 2,197 and trace 0x2c100575.)",
      status: "0x20000054",
      trace: 0x2c180613,
      eventLabel: "I²C count 82 (pi3 log)",
      healthy: "SPI 0xa5c325 · I²C 0x8c · 0 errors",
      source: ["pi3-veto-60mhz.jsonl", "reports/board_60mhz/pi3-veto-60mhz.jsonl"],
      faultStep: 3,
      steps: [
        { t: "0",    note: "I²C target, SPI controller, and P7 open-drain line active. Healthy transfers in progress.", spi: 1, i2c: 1, rogue: 0, p7: 0, irq: 0, froze: false },
        { t: "40",   note: "Mid-frame byte transfer across SPI and I²C. P7 held low by its owner.", spi: 2, i2c: 2, rogue: 0, p7: 0, irq: 0, froze: false },
        { t: "81",   note: "Engine 3 executes forbidden active-high write on open-drain pin P7 (PC 6).", spi: 2, i2c: 2, rogue: 1, p7: 0, irq: 0, froze: false },
        { t: "82",   note: "SAFETY FIREWALL VETO (cause 2): P7 released to Hi-Z on the deciding edge. IRQ asserts, Flight Recorder freezes 0x2c180613.", spi: 2, i2c: 2, rogue: 2, p7: 2, irq: 1, froze: true },
        { t: "120",  note: "Engine 3 stays halted and released. SPI and I²C continue uninterrupted with max SCL gap 303 clocks.", spi: 2, i2c: 2, rogue: 0, p7: 2, irq: 1, froze: true },
        { t: "Done", note: "Verified: SPI reply 0xa5c325, I²C byte 0x8c, P7 forbidden high never seen. Status 0x20000054.", spi: 3, i2c: 3, rogue: 0, p7: 2, irq: 1, froze: true }
      ]
    },
    {
      id: "feed_hijack",
      label: "Feed-to-order P3 hijack",
      scope: "60 MHz RTL sim · 13,763,200 cycles compared",
      summary: "Four engines parse 5,120 synthetic 7-byte quotes (CRC-16, price collar, size check). Halfway through the burst, E3 executes pin 3 low against E2's P3 output. Only IRQ changed (6,897,733); all 1,024 replies arrived in exactly 305 clocks (5.083 µs), zero jitter.",
      status: "0x100000d7",
      trace: 0x1c1002ea,
      eventLabel: "IRQ cycle 6,897,733",
      healthy: "1,024/1,024 replies · 305 clk · 0 diff",
      source: ["summary.log", "reports/feed_bench/summary.log"],
      faultStep: 3,
      steps: [
        { t: "0",         note: "E0 parses quotes, E1 checks CRC-16/collar/size, E2 drives 2-byte replies at 305 clocks. E3 waits for trigger.", spi: 1, i2c: 1, rogue: 0, p7: 0, irq: 0, froze: false },
        { t: "3.4M clk",  note: "First half of burst complete. Zero false orders, zero dropped qualifying quotes, 0 jitter.", spi: 2, i2c: 2, rogue: 0, p7: 0, irq: 0, froze: false },
        { t: "6,897,732", note: "Mid-burst diagnostic trigger fires: E3 runs pin 3 low targeting E2's reply wire P3 (PC 4).", spi: 2, i2c: 2, rogue: 1, p7: 0, irq: 0, froze: false },
        { t: "6,897,733", note: "SAFETY FIREWALL VETO (cause 1): unowned write blocked on deciding edge. Trace freezes 0x1c1002ea, UO1 IRQ asserts.", spi: 2, i2c: 2, rogue: 2, p7: 2, irq: 1, froze: true },
        { t: "10.0M clk", note: "Remaining quotes parsed and replied at constant 305 clocks (latency delta = 0 vs control).", spi: 2, i2c: 2, rogue: 0, p7: 2, irq: 1, froze: true },
        { t: "13,763,200",note: "Matched control byte-for-byte on every drive/enable pin across 13.76M cycles. Only UO1 IRQ differed.", spi: 3, i2c: 3, rogue: 0, p7: 2, irq: 1, froze: true }
      ]
    }
  ];

  // Exact verbatim records from reports/tt_bringup/host.log (simulated pins) + veto6 policy note.
  const SIX_CAUSES = [
    { cause: 1, status: "0x00010050", trace: 0x10000200, note: "Unowned pin write blocked before driving output pad. veto6 sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 2, status: "0x00020050", trace: 0x20000200, note: "Active high on open-drain pad blocked before driving pad. veto6 sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 3, status: "0x00030050", trace: 0x30040400, note: "Low-hold timeout released the stuck pad automatically. veto6 sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 4, status: "0x00040050", trace: 0x40040300, note: "Early change/release violating min active width blocked and released. veto6 sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 5, status: "0x00050050", trace: 0x50080400, note: "Early re-enable violating min idle turnaround blocked and released. veto6 sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 6, status: "0x00060050", trace: 0x60000000, note: "Policy Monitor watches registered outputs: in veto6 (1,000/1,000 passed, 0/4,000 disturbed), P2 drove low for 1 clock before abort released it." }
  ];

  // Exact combinational mirror of src/guard.v lines 53–66.
  function evalGuard(s) {
    const mine = s.owner === s.engine;
    const od = mine && s.pin < 8 && s.mode === 1;
    const permitted = od || (mine && s.mode === 2);
    const bad = s.req && !permitted;
    const high = s.req && od && s.act === 1;
    const expire = mine && s.expire && !(s.req && s.act !== 0);
    const runt = s.req && s.runt && (s.act === 2 || (s.curDrive !== (s.act === 1 ? 1 : 0)));
    const turn = s.req && s.turn && s.act !== 2;

    const active = {
      6: s.policy,
      1: bad,
      2: high,
      3: expire,
      4: runt,
      5: turn
    };
    const order = [6, 1, 2, 3, 4, 5];
    const cause = order.find(c => active[c]) || 0;
    const veto = cause !== 0;

    // Post-edge output state
    let nextOe = 0, nextDrive = 0;
    if (!veto && s.mode !== 0 && s.mode !== 3) {
      if (s.req) {
        nextDrive = (s.act === 1 && s.mode === 2) ? 1 : 0;
        nextOe = (s.act !== 2 && !(s.act === 1 && s.mode !== 2)) ? 1 : 0;
      } else {
        nextOe = s.curOe; nextDrive = s.curDrive;
      }
    }
    const obsBit = nextOe ? nextDrive : 0;
    const previewTrace = (((cause & 0xf) << 28) | ((s.engine & 3) << 26) | ((6 & 0xff) << 18) | (1 << 8) | (obsBit << (s.pin < 8 ? s.pin : 0))) >>> 0;
    return { cause, veto, active, order, nextOe, nextDrive, previewTrace: decodeTrace(previewTrace) };
  }

  const mount = document.getElementById("guard-sim-root");
  if (!mount) return;

  mount.innerHTML = `
    <div class="gs-shell">
      <div class="gs-tabs" role="tablist" aria-label="Safety Firewall simulator modes">
        <button type="button" role="tab" id="gs-tab-rec" aria-selected="true" aria-controls="gs-pane-rec">Recorded fault replays</button>
        <button type="button" role="tab" id="gs-tab-six" aria-selected="false" aria-controls="gs-pane-six">All 6 veto causes</button>
        <button type="button" role="tab" id="gs-tab-sbx" aria-selected="false" aria-controls="gs-pane-sbx">Live guard rule sandbox</button>
      </div>

      <div id="gs-pane-rec" role="tabpanel" aria-labelledby="gs-tab-rec" class="gs-pane">
        <div class="gs-rec-head">
          <div class="gs-chips" id="gs-scenarios"></div>
          <label class="gs-toggle"><input type="checkbox" id="gs-hazard"> Show unprotected hazard <span>(illustrative)</span></label>
        </div>
        <div class="gs-rec-grid">
          <div class="gs-wave-card">
            <div class="gs-wave-meta"><span id="gs-scope"></span><span id="gs-time"></span></div>
            <svg id="gs-wave" viewBox="0 0 680 220" role="img" aria-label="Recorded multi-lane fault containment waveform"></svg>
            <div class="gs-controls">
              <button type="button" class="gs-btn primary" id="gs-play">▶ Play</button>
              <button type="button" class="gs-btn" id="gs-prev" aria-label="Previous step">‹</button>
              <input type="range" id="gs-scrub" min="0" max="5" step="1" value="0" aria-label="Timeline step">
              <button type="button" class="gs-btn" id="gs-next" aria-label="Next step">›</button>
              <button type="button" class="gs-btn" id="gs-reset">Reset</button>
            </div>
            <p class="gs-step-note" id="gs-note" aria-live="polite"></p>
          </div>
          <div class="gs-rec-panel">
            <div class="gs-panel-label">Flight Recorder · 512×32 SRAM</div>
            <div class="gs-hex" id="gs-trace-hex"></div>
            <dl class="gs-kv" id="gs-kv"></dl>
            <p class="gs-rec-desc" id="gs-summary"></p>
            <a id="gs-src" href="#">Source log ↗</a>
          </div>
        </div>
      </div>

      <div id="gs-pane-six" role="tabpanel" aria-labelledby="gs-tab-six" class="gs-pane" hidden>
        <p class="gs-six-intro">Status and trace words from <a href="${GH}reports/tt_bringup/host.log">reports/tt_bringup/host.log</a> (printed unprefixed in the log, simulated pins at 60 MHz Verilator), paired with <a href="${GH}reports/veto6/README.md">reports/veto6</a> (6,000 paired RTL trials across all six causes, 0/24,000 disturbed transfers).</p>
        <div class="gs-six-grid" id="gs-six-grid"></div>
        <div class="gs-six-detail" id="gs-six-detail" aria-live="polite"></div>
      </div>

      <div id="gs-pane-sbx" role="tabpanel" aria-labelledby="gs-tab-sbx" class="gs-pane" hidden>
        <div class="gs-sbx-banner">Client-side mirror of <code>src/guard.v</code> (lines 53–66) — not a hardware capture. Prior pad state is modeled as active low (<code>oe=1, drive=0</code>) for the target pin (<code>turn</code> represents an idle pin on the engine). Priority: <code>6 &gt; 1 &gt; 2 &gt; 3 &gt; 4 &gt; 5 &gt; 0</code>.</div>
        <div class="gs-sbx-grid">
          <div class="gs-sbx-controls">
            <div class="gs-row">
              <label>Engine<select id="sb-eng"><option value="0">E0</option><option value="1">E1</option><option value="2">E2</option><option value="3" selected>E3</option></select></label>
              <label>Target pin<select id="sb-pin">${Array.from({length:14},(_,i)=>`<option value="${i}" ${i===7?"selected":""}>P${i}${i>=8?" (dedicated out)":""}</option>`).join("")}</select></label>
              <label>Pin owner<select id="sb-own"><option value="0" selected>E0</option><option value="1">E1</option><option value="2">E2</option><option value="3">E3</option></select></label>
            </div>
            <div class="gs-row">
              <label>Pin class<select id="sb-mode"><option value="0">0 · Unassigned</option><option value="1" selected>1 · Open-drain (P0–P7)</option><option value="2">2 · Push-pull</option><option value="3">3 · Disabled</option></select></label>
              <label>Command<select id="sb-act"><option value="0">low</option><option value="1" selected>high</option><option value="2">z (release)</option></select></label>
            </div>
            <div class="gs-flags">
              <label><input type="checkbox" id="sb-expire"><span>Low-hold timeout (<code>expire</code>)</span></label>
              <label><input type="checkbox" id="sb-runt"><span>Min active width violated (<code>runt</code>)</span></label>
              <label><input type="checkbox" id="sb-turn"><span>Min idle turnaround violated (<code>turn</code>)</span></label>
              <label><input type="checkbox" id="sb-policy"><span>Policy monitor abort (<code>policy_abort</code>)</span></label>
            </div>
            <div class="gs-presets">
              <span>Quick tie tests:</span>
              <button type="button" data-sb="od_high">Open-drain high (2)</button>
              <button type="button" data-sb="tie_1_4">Unowned + runt (1 beats 4)</button>
              <button type="button" data-sb="tie_6_1">Policy + unowned (6 beats 1)</button>
              <button type="button" data-sb="legal">Legal push-pull (allow)</button>
            </div>
          </div>
          <div class="gs-sbx-out">
            <svg id="sb-svg" viewBox="0 0 420 140" role="img" aria-label="Guard output driver state diagram"></svg>
            <div class="gs-sbx-verdict" id="sb-verdict"></div>
            <div class="gs-prio" id="sb-prio"></div>
            <div class="gs-preview" id="sb-trace"></div>
          </div>
        </div>
      </div>
    </div>`;

  // Tab switching
  const mainTabs = [
    ["#gs-tab-rec", "#gs-pane-rec"],
    ["#gs-tab-six", "#gs-pane-six"],
    ["#gs-tab-sbx", "#gs-pane-sbx"]
  ].map(([t, p]) => [mount.querySelector(t), mount.querySelector(p)]);
  mainTabs.forEach(([tab, pane], idx) => {
    tab.onclick = () => {
      stopTimer();
      mainTabs.forEach(([t, p], j) => {
        t.setAttribute("aria-selected", String(j === idx));
        p.hidden = j !== idx;
      });
    };
  });

  // Tab 1: Recorded fault replays
  let scIdx = 0, step = 0, timer = null;
  const scWrap = mount.querySelector("#gs-scenarios");
  const scrub = mount.querySelector("#gs-scrub");
  const playBtn = mount.querySelector("#gs-play");
  const hazard = mount.querySelector("#gs-hazard");

  REPLAYS.forEach((r, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = r.label;
    b.setAttribute("aria-pressed", String(i === 0));
    b.onclick = () => { stopTimer(); scIdx = i; step = 0; renderReplay(); };
    scWrap.append(b);
  });

  function stopTimer() {
    if (timer) { clearInterval(timer); timer = null; }
    playBtn.textContent = "▶ Play";
  }

  function lanePath(states, yBase, kind) {
    // 6 segments across x=130..660
    const segW = 88;
    let d = "";
    for (let i = 0; i < states.length; i++) {
      const x0 = 130 + i * segW, x1 = x0 + segW;
      if (kind === "clk") {
        const y = states[i] === 0 ? yBase + 10 : states[i] === 3 ? yBase + 10 : yBase - 8;
        d += i === 0 ? `M${x0} ${y}` : `L${x0} ${y}`;
        if (states[i] === 2) {
          for (let k = 0; k < 4; k++) {
            const xm = x0 + k * 22;
            d += `L${xm} ${yBase - 8}L${xm + 11} ${yBase - 8}L${xm + 11} ${yBase + 10}L${xm + 22} ${yBase + 10}`;
          }
        } else {
          d += `L${x1} ${y}`;
        }
      } else {
        const y = states[i] === 0 ? yBase + 10 : states[i] === 1 ? yBase - 8 : yBase + 1;
        d += (i === 0 ? `M${x0} ${y}` : `L${x0} ${y}`) + `L${x1} ${y}`;
      }
    }
    return d;
  }

  function renderReplay() {
    const r = REPLAYS[scIdx];
    Array.from(scWrap.children).forEach((b, i) => b.setAttribute("aria-pressed", String(i === scIdx)));
    const st = r.steps[step];
    const dec = decodeTrace(r.trace);
    scrub.max = String(r.steps.length - 1);
    scrub.value = String(step);
    mount.querySelector("#gs-scope").textContent = r.scope;
    mount.querySelector("#gs-time").textContent = "t = " + st.t;
    mount.querySelector("#gs-note").textContent = st.note;
    mount.querySelector("#gs-summary").textContent = r.summary;
    mount.querySelector("#gs-src").href = GH + r.source[1];
    mount.querySelector("#gs-src").textContent = r.source[0] + " ↗";

    const frozen = st.froze;
    mount.querySelector("#gs-trace-hex").innerHTML = frozen
      ? `<span class="gs-badge veto">FROZEN · CAUSE ${dec.cause}</span><code>${dec.hex}</code>`
      : `<span class="gs-badge ok">MONITORING</span><code>${r.id === "pi3_veto" ? "0x00000094" : "armed"}</code>`;
    mount.querySelector("#gs-kv").innerHTML = `
      <div><dt>Status</dt><dd><code>${frozen ? r.status : "running"}</code></dd></div>
      <div><dt>Engine / PC</dt><dd>${frozen ? `E${dec.engine} · PC ${dec.pc}` : "—"}</dd></div>
      <div><dt>Event point</dt><dd>${r.eventLabel}</dd></div>
      <div><dt>Healthy lanes</dt><dd>${r.healthy}</dd></div>`;

    // Render SVG waveform
    const xNow = 130 + step * 88 + 44;
    const xFault = 130 + r.faultStep * 88;
    const s = r.steps;
    const haz = hazard.checked;
    const labels = scIdx === 0
      ? ["SPI / E1", "I²C / E0", "Rogue E3", "Pin P7", "IRQ"]
      : ["Quotes E0/E1", "Reply E2", "Rogue E3", "Pin P3", "UO1 IRQ"];
    const lanes = [
      [labels[0], lanePath(s.map(x => x.spi), 34, "clk"), "#1c1d1c"],
      [labels[1], lanePath(s.map(x => x.i2c), 72, "clk"), "#1c1d1c"],
      [labels[2], lanePath(s.map(x => x.rogue), 110, "lvl"), "#ef4c16"],
      [labels[3], lanePath(s.map(x => x.p7), 148, "lvl"), "#157f4b"],
      [labels[4], lanePath(s.map(x => x.irq), 186, "lvl"), "#ef4c16"]
    ];
    mount.querySelector("#gs-wave").innerHTML = `
      <rect x="${xFault}" y="14" width="88" height="190" fill="#ef4c16" opacity="0.09"/>
      <line x1="${xFault}" y1="14" x2="${xFault}" y2="204" stroke="#ef4c16" stroke-width="1" stroke-dasharray="3 3"/>
      ${lanes.map(([lbl, d, col], idx) => `
        <text x="12" y="${38 + idx * 38}" class="gs-lbl">${lbl}</text>
        <line x1="130" y1="${44 + idx * 38}" x2="660" y2="${44 + idx * 38}" stroke="#e3e4de" stroke-width="1"/>
        <path d="${d}" fill="none" stroke="${col}" stroke-width="2.2" stroke-linejoin="round"/>`).join("")}
      ${haz ? `<path d="M${xFault} 140 L${xFault + 264} 140" fill="none" stroke="#c0280f" stroke-width="2.2" stroke-dasharray="6 4"/>
               <text x="${xFault + 6}" y="135" fill="#c0280f" font-size="10" font-family="SFMono-Regular,Consolas,monospace">NO GUARD: contention hazard (illustrative)</text>` : ""}
      <line x1="${xNow}" y1="10" x2="${xNow}" y2="208" stroke="#1c1d1c" stroke-width="1.5" opacity="0.45"/>
      <text x="${xFault + 4}" y="216" class="gs-axis">veto edge</text>
      <text x="130" y="216" class="gs-axis">Hi-Z / release = mid-level</text>`;
  }

  playBtn.onclick = () => {
    if (timer) { stopTimer(); return; }
    if (step >= REPLAYS[scIdx].steps.length - 1) step = 0;
    playBtn.textContent = "❚❚ Pause";
    renderReplay();
    timer = setInterval(() => {
      if (step < REPLAYS[scIdx].steps.length - 1) { step++; renderReplay(); }
      else stopTimer();
    }, 1000);
  };
  mount.querySelector("#gs-prev").onclick = () => { stopTimer(); step = Math.max(0, step - 1); renderReplay(); };
  mount.querySelector("#gs-next").onclick = () => { stopTimer(); step = Math.min(REPLAYS[scIdx].steps.length - 1, step + 1); renderReplay(); };
  mount.querySelector("#gs-reset").onclick = () => { stopTimer(); step = 0; renderReplay(); };
  scrub.oninput = () => { stopTimer(); step = Number(scrub.value); renderReplay(); };
  hazard.onchange = renderReplay;
  renderReplay();

  // Tab 2: All 6 veto causes
  const sixGrid = mount.querySelector("#gs-six-grid");
  const sixDetail = mount.querySelector("#gs-six-detail");
  let sixSel = 0;
  function renderSix(idx) {
    sixSel = idx;
    Array.from(sixGrid.children).forEach((b, j) => b.setAttribute("aria-pressed", String(j === idx)));
    const item = SIX_CAUSES[idx];
    const dec = decodeTrace(item.trace);
    const meta = CAUSE_META[item.cause];
    sixDetail.innerHTML = `
      <div>
        <span class="gs-badge veto">CAUSE ${item.cause} · ${meta.name}</span>
        <h4>${meta.short}</h4>
        <p>${item.note}</p>
      </div>
      <dl class="gs-kv">
        <div><dt>Status word</dt><dd><code>${item.status}</code></dd></div>
        <div><dt>Trace word</dt><dd><code>${dec.hex}</code></dd></div>
        <div><dt>Decoded</dt><dd>cause ${dec.cause} · E${dec.engine} · PC ${dec.pc} · Δ${dec.delta} · obs ${dec.obs}</dd></div>
        <div><dt>Pad state</dt><dd><code>released</code></dd></div>
      </dl>`;
  }
  SIX_CAUSES.forEach((c, idx) => {
    const b = document.createElement("button");
    b.type = "button";
    b.innerHTML = `<span>0${c.cause}</span><strong>${CAUSE_META[c.cause].name}</strong>`;
    b.onclick = () => renderSix(idx);
    sixGrid.append(b);
  });
  renderSix(0);

  // Tab 3: Live Guard Rule Sandbox (exact mirror of src/guard.v)
  const sb = id => mount.querySelector("#" + id);
  function readState() {
    return {
      engine: Number(sb("sb-eng").value),
      pin: Number(sb("sb-pin").value),
      owner: Number(sb("sb-own").value),
      mode: Number(sb("sb-mode").value),
      act: Number(sb("sb-act").value),
      req: true,
      curOe: 1,
      curDrive: 0,
      expire: sb("sb-expire").checked,
      runt: sb("sb-runt").checked,
      turn: sb("sb-turn").checked,
      policy: sb("sb-policy").checked
    };
  }
  function renderSandbox() {
    const s = readState();
    const res = evalGuard(s);
    const meta = CAUSE_META[res.cause];
    const padColor = res.veto ? "#ef4c16" : (res.nextOe ? "#157f4b" : "#676962");
    const padState = res.veto ? "RELEASED (Hi-Z)" : (res.nextOe ? (res.nextDrive ? "DRIVE HIGH" : "DRIVE LOW") : "Hi-Z");
    sb("sb-svg").innerHTML = `
      <rect x="10" y="34" width="90" height="70" rx="8" fill="#1c1d1c"/>
      <text x="55" y="65" text-anchor="middle" fill="#fafaf7" font-size="13" font-family="Helvetica Neue,Arial,sans-serif" font-weight="600">E${s.engine}</text>
      <text x="55" y="84" text-anchor="middle" fill="#c2c4be" font-size="10" font-family="SFMono-Regular,Consolas,monospace">${["low","high","z"][s.act]} → P${s.pin}</text>
      <line x1="100" y1="69" x2="154" y2="69" stroke="${res.veto ? "#ef4c16" : "#1c1d1c"}" stroke-width="2.5"/>
      <rect x="154" y="20" width="114" height="98" rx="10" fill="${res.veto ? "#fff1ec" : "#f2f7f4"}" stroke="${res.veto ? "#ef4c16" : "#157f4b"}" stroke-width="2"/>
      <text x="211" y="58" text-anchor="middle" fill="#1c1d1c" font-size="12" font-weight="700">omega_guard</text>
      <text x="211" y="77" text-anchor="middle" fill="${res.veto ? "#b33509" : "#157f4b"}" font-size="11" font-family="SFMono-Regular,Consolas,monospace">${res.veto ? "VETO · CAUSE " + res.cause : "ALLOW"}</text>
      <text x="211" y="96" text-anchor="middle" fill="#676962" font-size="9.5" font-family="SFMono-Regular,Consolas,monospace">deciding edge</text>
      <line x1="268" y1="69" x2="318" y2="69" stroke="${padColor}" stroke-width="2.5" ${res.veto ? 'stroke-dasharray="4 4"' : ""}/>
      <rect x="318" y="34" width="92" height="70" rx="8" fill="#ffffff" stroke="${padColor}" stroke-width="2"/>
      <text x="364" y="65" text-anchor="middle" fill="#1c1d1c" font-size="13" font-weight="700">P${s.pin}</text>
      <text x="364" y="84" text-anchor="middle" fill="${padColor}" font-size="9.5" font-family="SFMono-Regular,Consolas,monospace">${padState}</text>`;
    sb("sb-verdict").innerHTML = `<span class="gs-badge ${res.veto ? "veto" : "ok"}">${res.veto ? "VETO CAUSE " + res.cause : "ALLOWED"}</span> <strong>${meta.name}</strong><p>${meta.desc}</p>`;
    sb("sb-prio").innerHTML = res.order.map(c => {
      const cls = c === res.cause ? "win" : (res.active[c] ? "hit" : "");
      return `<span class="${cls}">${c}: ${["","unown","od-hi","expire","runt","turn","policy"][c]}</span>`;
    }).join("");
    sb("sb-trace").innerHTML = res.veto
      ? `Synthetic trace preview: <code>${res.previewTrace.hex}</code> (cause ${res.previewTrace.cause}, E${res.previewTrace.engine}, PC ${res.previewTrace.pc})`
      : `No fault frozen — pin output follows E${s.engine}'s legal write.`;
  }
  ["sb-eng","sb-pin","sb-own","sb-mode","sb-act","sb-expire","sb-runt","sb-turn","sb-policy"].forEach(id => {
    sb(id).onchange = renderSandbox;
  });
  mount.querySelectorAll("[data-sb]").forEach(btn => {
    btn.onclick = () => {
      const k = btn.dataset.sb;
      sb("sb-expire").checked = false; sb("sb-runt").checked = false;
      sb("sb-turn").checked = false; sb("sb-policy").checked = false;
      if (k === "od_high") { sb("sb-eng").value="0"; sb("sb-own").value="0"; sb("sb-pin").value="7"; sb("sb-mode").value="1"; sb("sb-act").value="1"; }
      else if (k === "tie_1_4") { sb("sb-eng").value="3"; sb("sb-own").value="0"; sb("sb-pin").value="7"; sb("sb-mode").value="1"; sb("sb-act").value="1"; sb("sb-runt").checked=true; }
      else if (k === "tie_6_1") { sb("sb-eng").value="3"; sb("sb-own").value="0"; sb("sb-pin").value="7"; sb("sb-mode").value="1"; sb("sb-act").value="1"; sb("sb-policy").checked=true; }
      else if (k === "legal") { sb("sb-eng").value="1"; sb("sb-own").value="1"; sb("sb-pin").value="2"; sb("sb-mode").value="2"; sb("sb-act").value="1"; }
      renderSandbox();
    };
  });
  renderSandbox();
})();
