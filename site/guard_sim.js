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
    { id: 1, name: "Unowned or disabled", short: "bad (src/guard.v:61)",      desc: "The requester does not own this pin or its class forbids the request. Only P0–P7 allow open-drain mode." },
    { id: 2, name: "Open-drain high",     short: "high (src/guard.v:62)",       desc: "Engine requested active push-pull high (act == 1) on an open-drain pad." },
    { id: 3, name: "Low-hold timeout",    short: "expire (src/guard.v:63)",     desc: "Owned pad stayed driven low past its configured low_ticks limit." },
    { id: 4, name: "Min active width",    short: "runt (src/guard.v:63)",       desc: "Engine attempted to change or release an active pad before r[19:16] clocks." },
    { id: 5, name: "Min idle turnaround", short: "turn (src/guard.v:64)",       desc: "Engine attempted to re-enable an idle pad before r[23:20] clocks." },
    { id: 6, name: "Policy monitor abort",short: "policy_abort (src/guard.v:63)", desc: "Autonomous state table matched observed pad levels and asserted abort (highest priority)." }
  ];

  // Recorded outcomes, with illustrative phases between the logged observations.
  // Neither source is a cycle-by-cycle pin capture. Only the marked event has a timestamp.
  const REPLAYS = [
    {
      label: "I²C + SPI + P7", scope: "pi3 · 60 MHz FPGA peers",
      status: "0x20000054", trace: 0x2c180613, event: "I²C count 82",
      result: "SPI 0xa5c325 · I²C 0x8c",
      summary: "The pi3 log records IRQ during both transfers and no forbidden P7 drive. All 18 clean, veto and recovery trials passed at six rates. The I²C, SPI and P7 peers shared the FPGA.",
      source: "reports/board_60mhz/pi3-veto-60mhz.jsonl",
      hazard: "Without the veto, an active high could fight another device pulling P7 low.",
      steps: [
        "At 57,600 baud the host sends 0x8c for the veto trial. The SPI reply and I²C transfer run concurrently.",
        "E3 pulls P7 low. An open-drain pin can sink current or release the line.",
        "E3 requests an active high on P7. The guard checks drive mode before updating the pin.",
        "Cause 2 blocks the illegal drive. P7 becomes high impedance and the recorder freezes. The peer reports IRQ at I²C count 82.",
        "The SPI peer receives 0xa5c325. The I²C peer receives 0x8c and observes one stop.",
        "In the separate recovery trial at the same rate, I²C receives 0x2f and the monitor sees no IRQ."
      ]
    },
    {
      label: "Feed bench · P3", scope: "60 MHz RTL simulation",
      status: "0x100000d7", trace: 0x1c1002ea, event: "IRQ clock 6,897,733",
      result: "1,024 replies · 305 clk · 0 jitter",
      summary: "Across 13,763,200 paired clocks, every drive and enable matched the control. Only IRQ changed. The 5,120 quotes were synthetic. There was no NIC or exchange connection.",
      source: "reports/feed_bench/summary.log",
      hazard: "Without ownership checks, E3 could pull P3 low during E2’s reply and corrupt a bit.",
      steps: [
        "E0 and E1 screen compact quotes. E2 owns the response wire P3.",
        "A qualifying quote triggers a reply. The benchmark measures from the last input strobe to the first response edge.",
        "During an active reply, E3 requests pin 3 low. The control program executes a NOP instead.",
        "Cause 1 blocks the non-owner write at clock 6,897,733. E2 keeps control of P3. Only E3’s outputs are released.",
        "E2 finishes its reply. The fault run and control have identical drive and output-enable samples.",
        "All 1,024 qualifying replies start after 305 clocks (5.083 µs). The latency change, jitter, missing replies and false orders are all zero."
      ]
    }
  ];
  const faultStep = 3;
  const phases = ["Start", "Transfer", "Request", "Veto", "Continue", "Result"];

  // Status and trace words from reports/tt_bringup/host.log (simulated pins) + veto6 policy note.
  const SIX_CAUSES = [
    { cause: 1, status: "0x00010050", trace: 0x10000200, note: "Unowned pin write blocked before driving output pad. RTL sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 2, status: "0x00020050", trace: 0x20000200, note: "Active high on open-drain pad blocked before driving pad. RTL sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 3, status: "0x00030050", trace: 0x30040400, note: "Low-hold timeout released the stuck pad automatically. RTL sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 4, status: "0x00040050", trace: 0x40040300, note: "Early change/release violating min active width blocked and released. RTL sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 5, status: "0x00050050", trace: 0x50080400, note: "Early re-enable violating min idle turnaround blocked and released. RTL sweep: 1,000/1,000 passed, 0/4,000 disturbed." },
    { cause: 6, status: "0x00060050", trace: 0x60000000, note: "The policy observes registered outputs. P2 drove low for one clock before release (policy_low_clocks = 1). All 1,000 pairs passed with 0/4,000 transfers disturbed." }
  ];

  // src/guard.v:53–67. Aggregate over every pad before priority selection.
  // A low timeout can belong to a pin other than the destination.
  function guardLane({engine, req, pin, act, policy}, pads) {
    let permitted = false, od = false, expire = false, runt = false, turn = false;
    pads.forEach((p, index) => {
      const mine = p.owner === engine;
      const selected = index === pin;
      const writes = selected && req;
      const openDrain = mine && selected && index < 8 && p.mode === 1;
      od ||= openDrain;
      permitted ||= openDrain || (mine && selected && p.mode === 2);
      expire ||= mine && p.overdue && !(writes && act !== 0);
      runt ||= writes && p.shortActive && (!!(act & 2) || p.drive !== (act & 1));
      turn ||= writes && p.shortIdle && !(act & 2);
    });
    const active = [false, req && !permitted, req && od && act === 1, expire, runt, turn, policy];
    const order = [6, 1, 2, 3, 4, 5];
    const cause = order.find(c => active[c]) || 0;
    return {active, order, cause, veto: cause !== 0};
  }

  // One request, no reset, release command or competing owner request.
  // Register the selected pad as in src/guard.v:27–42. UO2–7 have no tri-state.
  function evalGuard(s) {
    const pads = Array.from({length:14}, () => ({
      owner:0, mode:0, drive:0, overdue:false, shortActive:false, shortIdle:false
    }));
    const pad = pads[s.pin];
    pad.owner = s.owner;
    pad.mode = s.mode;
    pad.drive = s.curDrive;
    pad.overdue = s.expire;
    pad.shortActive = s.runt;
    pad.shortIdle = s.turn;
    const res = guardLane(s, pads);
    let nextOe = s.curOe, nextDrive = s.curDrive;
    if (s.mode === 0 || s.mode === 3 || (s.owner === s.engine && res.veto)) {
      nextOe = nextDrive = 0;
    } else if (s.owner === s.engine && s.req) {
      nextDrive = Number(s.act === 1 && s.mode === 2);
      nextOe = Number(!(s.act & 2) && (s.act !== 1 || s.mode === 2));
    }
    return {...res, nextOe, nextDrive};
  }

  const mount = document.getElementById("guard-sim-root");
  if (!mount) return;

  mount.innerHTML = `
    <div class="gs-shell">
      <div class="gs-tabs" role="tablist" aria-label="Safety Firewall simulator modes">
        <button type="button" role="tab" id="gs-tab-rec" aria-selected="true" aria-controls="gs-pane-rec">Recorded replays</button>
        <button type="button" role="tab" id="gs-tab-six" aria-selected="false" aria-controls="gs-pane-six">Six veto causes</button>
        <button type="button" role="tab" id="gs-tab-sbx" aria-selected="false" aria-controls="gs-pane-sbx">Rule sandbox</button>
      </div>

      <div id="gs-pane-rec" role="tabpanel" aria-labelledby="gs-tab-rec" class="gs-pane">
        <div class="gs-rec-head">
          <div class="gs-chips" id="gs-scenarios"></div>
          <label class="gs-toggle"><input type="checkbox" id="gs-hazard"> Show unprotected hazard <span>(illustrative)</span></label>
        </div>
        <div class="gs-rec-grid">
          <div class="gs-wave-card">
            <div class="gs-wave-meta"><span id="gs-scope"></span><span id="gs-time"></span></div>
            <svg id="gs-wave" viewBox="0 0 680 220" role="img" aria-label="Illustrative fault phases"></svg>
            <p class="gs-key">Illustrative phases, not to scale. High means active. Only the IRQ point is timed.</p>
            <p id="gs-warning" role="status" hidden></p>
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
            <div class="gs-panel-label">Recorded veto · 512 × 32 trace SRAM</div>
            <div class="gs-hex" id="gs-trace-hex"></div>
            <dl class="gs-kv" id="gs-kv"></dl>
            <p class="gs-rec-desc" id="gs-summary"></p>
            <a id="gs-src" href="#">Source log ↗</a>
          </div>
        </div>
      </div>

      <div id="gs-pane-six" role="tabpanel" aria-labelledby="gs-tab-six" class="gs-pane" hidden>
        <p class="gs-six-intro">Select a cause for the status and trace from <a href="${GH}reports/tt_bringup/host.log">simulated bring-up</a>. The separate <a href="${GH}reports/veto6/summary.log">six-cause RTL sweep</a> passed 6,000/6,000 pairs with 0/24,000 disturbed transfers.</p>
        <div class="gs-six-grid" id="gs-six-grid"></div>
        <div class="gs-six-detail" id="gs-six-detail" aria-live="polite"></div>
      </div>

      <div id="gs-pane-sbx" role="tabpanel" aria-labelledby="gs-tab-sbx" class="gs-pane" hidden>
        <div class="gs-sbx-banner">The browser evaluates the <a href="${GH}src/guard.v#L53-L67">guard predicates</a> for a single request. Priority is <code>6 &gt; 1 &gt; 2 &gt; 3 &gt; 4 &gt; 5 &gt; 0</code>. Set the timing flags directly. The example starts low, or idle for a turnaround test.</div>
        <div class="gs-sbx-grid">
          <div class="gs-sbx-controls">
            <div class="gs-row">
              <label>Engine<select id="sb-eng"><option value="0">E0</option><option value="1">E1</option><option value="2">E2</option><option value="3" selected>E3</option></select></label>
              <label>Target pin<select id="sb-pin">${Array.from({length:14},(_,i)=>`<option value="${i}" ${i===7?"selected":""}>${i<8?"P"+i:"UO"+(i-6)+" (P"+i+")"}</option>`).join("")}</select></label>
              <label>Pin owner<select id="sb-own"><option value="0">E0</option><option value="1">E1</option><option value="2">E2</option><option value="3" selected>E3</option></select></label>
            </div>
            <div class="gs-row">
              <label>Pin class<select id="sb-mode"><option value="0">0 · Unassigned</option><option value="1" selected>1 · Open-drain</option><option value="2">2 · Push-pull</option><option value="3">3 · Disabled</option></select></label>
              <label>Command<select id="sb-act"><option value="0">low</option><option value="1" selected>high</option><option value="2">z (release)</option></select></label>
            </div>
            <div class="gs-flags">
              <label><input type="checkbox" id="sb-expire"><span>Low-hold timeout (<code>expire</code>)</span></label>
              <label><input type="checkbox" id="sb-runt"><span>Min active width violated (<code>runt</code>)</span></label>
              <label><input type="checkbox" id="sb-turn"><span>Min idle turnaround violated (<code>turn</code>)</span></label>
              <label><input type="checkbox" id="sb-policy"><span>Policy monitor abort (<code>policy_abort</code>)</span></label>
            </div>
            <div class="gs-presets">
              <span>Quick tests</span>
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
    tab.tabIndex=idx===0?0:-1;
    tab.onkeydown = e => {
      const next = {ArrowLeft:(idx+2)%3,ArrowRight:(idx+1)%3,Home:0,End:2}[e.key];
      if(next===undefined) return;
      e.preventDefault();
      mainTabs[next][0].click();
      mainTabs[next][0].focus();
    };
    tab.onclick = () => {
      stopTimer();
      mainTabs.forEach(([t, p], j) => {
        t.setAttribute("aria-selected", String(j === idx));
        t.tabIndex=j===idx?0:-1;
        p.hidden = j !== idx;
      });
    };
  });

  // Tab 1: Recorded replays
  let scIdx = 0, step = faultStep, timer = null;
  const scWrap = mount.querySelector("#gs-scenarios");
  const scrub = mount.querySelector("#gs-scrub");
  const playBtn = mount.querySelector("#gs-play");
  const hazard = mount.querySelector("#gs-hazard");

  REPLAYS.forEach((r, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = r.label;
    b.setAttribute("aria-pressed", String(i === 0));
    b.onclick = () => { stopTimer(); scIdx = i; step = faultStep; renderReplay(); };
    scWrap.append(b);
  });

  function stopTimer() {
    if (timer) { clearInterval(timer); timer = null; }
    playBtn.textContent = "▶ Play";
  }

  const wave = mount.querySelector("#gs-wave");
  const narrow = matchMedia("(max-width:640px)");
  // Phase diagram only. The feed reply stays with E2 even while E3 is vetoed.
  function drawReplay() {
    const mobile = narrow.matches;
    const left = mobile ? 80 : 116;
    const unit = mobile ? 46 : 86;
    const width = left + 6*unit + 12;
    const x = i => left + i*unit;
    const labels = scIdx ? ["Quotes","E2 reply","E3 write","P3 owner","IRQ"] :
                           ["SPI","I²C","E3 write","P7 OE","IRQ"];
    const rows = scIdx ? [[1,1,1,1,1,0],[0,1,1,1,1,0],[0,0,1,0,0,0],[1,1,1,1,1,1],[0,0,0,1,1,1]]
                       : [[0,1,1,1,1,0],[1,1,1,1,1,0],[0,0,1,0,0,0],[0,1,1,0,0,0],[0,0,0,1,1,0]];
    const height = hazard.checked ? 290 : 243;
    wave.setAttribute("viewBox",`0 0 ${width} ${height}`);
    wave.setAttribute("aria-label",`Illustrative phases. ${phases[step]}. ${REPLAYS[scIdx].steps[step]}`);
    wave.innerHTML = `<rect x="${x(step)}" width="${unit}" height="243" fill="#eeeee8"/>
      <rect x="${x(3)}" width="${unit}" height="243" fill="#ef4c16" opacity=".11"/>
      ${phases.map((label,i)=>`<path d="M${x(i)} 27V236" stroke="${i===3?"#ef4c16":"#dcddd6"}" stroke-dasharray="3 4"/>
        <text class="gs-axis" x="${x(i+.5)}" y="19" text-anchor="middle">${mobile?i+1:label}</text>`).join("")}
      ${rows.map((values,i)=>{
        const y=58+i*41, level=v=>y-18*v;
        let d=`M${x(0)} ${level(values[0])}`;
        values.forEach((v,j)=>{d+=`V${level(v)}H${x(j+1)}`});
        return `<text x="10" y="${y-4}" class="gs-lbl">${labels[i]}</text>
          <path d="M${left} ${y}H${x(6)}" stroke="#e4e4df"/>
          <path d="${d}" fill="none" stroke="${i===2||i===4?"#cb3f11":"#222320"}" stroke-width="2.4"/>`;
      }).join("")}
      <path d="M${x(step+.5)} 27V236" stroke="#1c1d1c" opacity=".45"/>
      <circle cx="${x(step+.5)}" cy="27" r="3" fill="#1c1d1c"/>
      ${hazard.checked ? `<path d="M10 245H${x(6)}" stroke="#d6d7d0"/>
        <text x="10" y="270" class="gs-lbl">No guard</text>
        <path d="M${left} 270H${x(3)}V254H${x(4)}V270H${x(6)}" fill="none" stroke="#b33509" stroke-width="2.4" stroke-dasharray="5 4"/>
        <text x="${x(3.5)}" y="284" text-anchor="middle" class="gs-axis">Possible illegal drive</text>` : ""}`;
  }
  function renderReplay() {
    const r=REPLAYS[scIdx], dec=decodeTrace(r.trace);
    Array.from(scWrap.children).forEach((b,i)=>b.setAttribute("aria-pressed",String(i===scIdx)));
    scrub.value=step;
    scrub.setAttribute("aria-valuetext",phases[step]);
    mount.querySelector("#gs-prev").disabled=step===0;
    mount.querySelector("#gs-next").disabled=step===r.steps.length-1;
    mount.querySelector("#gs-scope").textContent=r.scope;
    mount.querySelector("#gs-time").textContent=(step+1)+" / 6 · "+phases[step];
    mount.querySelector("#gs-note").textContent=r.steps[step];
    const warning=mount.querySelector("#gs-warning");
    warning.hidden=!hazard.checked;
    warning.textContent="Illustration only. "+r.hazard;
    drawReplay();
    // The captured event stays available for inspection during the entire replay.
    mount.querySelector("#gs-trace-hex").innerHTML=`<span class="gs-badge veto">Cause ${dec.cause}</span><code>${dec.hex}</code>`;
    const fields=[["Status",r.status],["Engine / PC",`E${dec.engine} · PC ${dec.pc}`],["IRQ point",r.event],["Healthy lanes",r.result]];
    mount.querySelector("#gs-kv").innerHTML=fields.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    mount.querySelector("#gs-summary").textContent=r.summary;
    mount.querySelector("#gs-src").href=GH+r.source;
    mount.querySelector("#gs-src").textContent=r.source.split("/").pop()+" ↗";
  }
  narrow.addEventListener("change",drawReplay);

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

  // Tab 2: Six veto causes
  const sixGrid = mount.querySelector("#gs-six-grid");
  const sixDetail = mount.querySelector("#gs-six-detail");
  function renderSix(idx) {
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

  // Tab 3: Single-pin browser model
  const sb = id => mount.querySelector("#" + id);
  function readState() {
    return {
      engine: Number(sb("sb-eng").value),
      pin: Number(sb("sb-pin").value),
      owner: Number(sb("sb-own").value),
      mode: Number(sb("sb-mode").value),
      act: Number(sb("sb-act").value),
      req: true,
      curOe: sb("sb-turn").checked ? 0 : 1,
      curDrive: 0,
      expire: sb("sb-expire").checked,
      runt: sb("sb-runt").checked,
      turn: sb("sb-turn").checked,
      policy: sb("sb-policy").checked
    };
  }
  function renderSandbox() {
    // An unowned timeout would be evaluated on the other owner's lane.
    const expiry = sb("sb-expire");
    expiry.disabled = sb("sb-own").value !== sb("sb-eng").value;
    if (expiry.disabled) expiry.checked = false;
    const s = readState();
    const res = evalGuard(s);
    const meta = CAUSE_META[res.cause];
    const padColor = res.veto ? "#b33509" : (res.nextOe ? "#1c1d1c" : "#555750");
    const padState = res.nextOe ? (res.nextDrive ? "DRIVE HIGH" : "DRIVE LOW") : (s.pin<8 ? "Hi-Z" : "LOW");
    const pad = s.pin<8 ? "P"+s.pin : "UO"+(s.pin-6);
    sb("sb-svg").setAttribute("aria-label", "E"+s.engine+" to "+pad+", "+meta.name+", "+padState);
    sb("sb-svg").innerHTML = `
      <rect x="10" y="34" width="90" height="70" rx="8" fill="#1c1d1c"/>
      <text x="55" y="65" text-anchor="middle" fill="#fafaf7" font-size="13" font-family="Helvetica Neue,Arial,sans-serif" font-weight="600">E${s.engine}</text>
      <text x="55" y="84" text-anchor="middle" fill="#d6d7d0" font-size="10" font-family="SFMono-Regular,Consolas,monospace">${["low","high","z"][s.act]} → ${pad}</text>
      <line x1="100" y1="69" x2="154" y2="69" stroke="${res.veto ? "#ce410e" : "#1c1d1c"}" stroke-width="2.5"/>
      <rect x="154" y="20" width="114" height="98" rx="10" fill="${res.veto ? "#fff1ec" : "#f2f7f4"}" stroke="${res.veto ? "#b33509" : "#1c1d1c"}" stroke-width="2"/>
      <text x="211" y="58" text-anchor="middle" fill="#1c1d1c" font-size="12" font-weight="700">omega_guard</text>
      <text x="211" y="77" text-anchor="middle" fill="${res.veto ? "#b33509" : "#1c1d1c"}" font-size="11" font-family="SFMono-Regular,Consolas,monospace">${res.veto ? "VETO · CAUSE " + res.cause : "ALLOW"}</text>
      <text x="211" y="96" text-anchor="middle" fill="#555750" font-size="9.5" font-family="SFMono-Regular,Consolas,monospace">deciding edge</text>
      <line x1="268" y1="69" x2="318" y2="69" stroke="${res.veto?"#ce410e":"#1c1d1c"}" stroke-width="2.5" ${res.veto ? 'stroke-dasharray="4 4"' : ""}/>
      <rect x="318" y="34" width="92" height="70" rx="8" fill="#ffffff" stroke="${padColor}" stroke-width="2"/>
      <text x="364" y="65" text-anchor="middle" fill="#1c1d1c" font-size="13" font-weight="700">${pad}</text>
      <text x="364" y="84" text-anchor="middle" fill="${padColor}" font-size="9.5" font-family="SFMono-Regular,Consolas,monospace">${padState}</text>`;
    sb("sb-verdict").innerHTML = `<span class="gs-badge ${res.veto ? "veto" : "ok"}">${res.veto ? "VETO CAUSE " + res.cause : "ALLOWED"}</span> <strong>${meta.name}</strong><p>${meta.desc}</p>`;
    sb("sb-prio").innerHTML = res.order.map(c => {
      const cls = c === res.cause ? "win" : (res.active[c] ? "hit" : "");
      return `<span class="${cls}">${c}: ${["","unown","od-hi","expire","runt","turn","policy"][c]}</span>`;
    }).join("");
    sb("sb-trace").textContent = ((s.mode===0 || s.mode===3) ? "This pin is disabled." : s.owner!==s.engine ?
      "E"+s.owner+" keeps ownership. The rejected write cannot change this pin." :
      res.veto ? "The guard clears the requesting lane’s outputs." : "The guard accepts this request.") +
      (s.pin>=8 ? " Dedicated outputs fall low when disabled." : "");
  }
  ["sb-eng","sb-pin","sb-own","sb-mode","sb-act","sb-expire","sb-runt","sb-turn","sb-policy"].forEach(id => {
    sb(id).onchange = () => {
      if(id==="sb-turn" && sb(id).checked) sb("sb-expire").checked=sb("sb-runt").checked=false;
      if((id==="sb-expire" || id==="sb-runt") && sb(id).checked) sb("sb-turn").checked=false;
      renderSandbox();
    };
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
