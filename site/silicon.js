(() => {
  "use strict";
  const GH = "https://github.com/ANKITRA-J/omega/tree/main/";

  // Accurate architectural map matching src/project.v, src/guard.v, and archived reports.
  const BLOCKS = [
    {
      id: "host",
      title: "Host Port",
      sub: "48-bit SPI · 0x4f4d · CRC-32 seal",
      area: "host",
      tag: "CONTROL PLANE",
      desc: "A 48-bit SPI mode 0 slave loads engine programs, pin ownership rules, codec assignments, and policy rows before sealing with a running CRC-32 digest. After seal, host reads inspect status, timing bounds, and frozen trace words without disturbing active lanes.",
      stats: [
        ["7.682 ns", "Slow-corner modeled host SPI budget (SDF)"],
        ["0 clocks", "Active-lane jitter during register reads (RTL)"]
      ],
      scopes: ["60 MHz ASIC", "Gate-level SDF", "RTL Sim"],
      links: [
        ["Host & loader", "src/host.v"],
        ["SPI delay sweep", "reports/tt_mux_timing"],
        ["Bring-up script", "bringup"]
      ],
      edges: ["host-vault", "host-core", "host-guard", "host-policy", "host-trace"]
    },
    {
      id: "vault",
      title: "Instruction Vaults",
      sub: "4 × 256×16 SRAM · 2 KB total",
      area: "vault",
      tag: "HARD MACROS",
      desc: "Four private single-port IHP SG13CMOS5L SRAM macros store up to 256 16-bit instructions per engine with zero cross-engine fetch stalls. The frozen Ethernet ARP responder spans 711 words (1,422 B) across all four banks without changing RTL.",
      stats: [
        ["2 KB", "Four private 256×16 instruction banks"],
        ["1,422 B", "Largest verified app: 4-engine ARP (711 words)"]
      ],
      scopes: ["60 MHz ASIC", "60 MHz Arty", "36 MHz Ext HW"],
      links: [
        ["ARP responder", "tools/arp10.py"],
        ["Macro audit", "reports/sram-contacts.csv"]
      ],
      edges: ["host-vault", "vault-core"]
    },
    {
      id: "core",
      title: "Quad Engine Array",
      sub: "E0–E3 · 4 × 16-bit engines",
      area: "core",
      tag: "EXECUTION",
      core: true,
      desc: "Four independent deterministic 16-bit engines run concurrently on private instruction streams with cycle-counted delays, hardware loops, and timed waits. New protocols—including CAN RX/ACK, USB low-speed IN, Ethernet ARP, HDLC, MIL-STD-1553B, and SWD—load purely as firmware on the frozen core.",
      stats: [
        ["182 / 182", "60 MHz Arty A7-35T cases (Vivado, pi3)"],
        ["305 clk", "Feed-to-order latency, 0 jitter (60 MHz RTL)"]
      ],
      scopes: ["60 MHz Arty", "60 MHz RTL", "36 MHz Ext HW"],
      links: [
        ["60 MHz archive", "reports/board_60mhz"],
        ["Feed benchmark", "reports/feed_bench"],
        ["Concurrency matrix", "reports/concurrency"]
      ],
      edges: ["host-core", "vault-core", "core-fabric", "core-codec", "core-guard", "pads-core"]
    },
    {
      id: "fabric",
      title: "Interval Fabric",
      sub: "Q0–Q3 · byte + measured timing",
      area: "fabric",
      tag: "DATA & TIMING",
      desc: "Four inter-engine queues carry measured interval metadata alongside every byte token, letting one engine adapt its clock period to another engine's wire rate in three instructions (get, adapt 1, reject). Concurrent writers to the same full destination queue can backpressure and stretch intervals by up to 8 clocks.",
      stats: [
        ["416 / 448", "Concurrent comparisons exact vs solo (RTL)"],
        ["+8 clocks", "Max stretch in 32 shared-queue runs (133.3 ns)"]
      ],
      scopes: ["60 MHz RTL", "Formal"],
      links: [
        ["Concurrency report", "reports/concurrency"],
        ["Queue proofs", "formal/bounds"]
      ],
      edges: ["core-fabric"]
    },
    {
      id: "codec",
      title: "Shared Codecs",
      sub: "2 units · CRC, stuff, NRZI, Manch.",
      area: "codec",
      tag: "ACCELERATORS",
      desc: "Two assignable hardware codec blocks execute CRC-16/CRC-32 updates, bit stuffing/unstuffing, NRZI, and Manchester framing in lockstep with their bound engine. Static load-time assignment prevents run-time codec contention; duplicate assignment fails SEAL with status 0x20.",
      stats: [
        ["2 units", "Statically assigned per sealed image"],
        ["CRC-32", "Computed live inside Omega for ARP FCS"]
      ],
      scopes: ["60 MHz Arty", "36 MHz Ext HW", "RTL Sim"],
      links: [
        ["Codec RTL", "src/codec.v"],
        ["Link protocols", "docs/links.md"]
      ],
      edges: ["core-codec", "codec-guard"]
    },
    {
      id: "guard",
      title: "Safety Firewall",
      sub: "Hardware pin guard · 6 veto causes",
      area: "guard",
      tag: "PIN ISOLATION",
      accent: true,
      desc: "Only the guard drives protocol output pads. It enforces static owner, open-drain/push-pull class, low-hold limit, minimum active width, and idle turnaround on every write, releasing all of an offending engine's pins on the deciding clock edge while healthy engines keep running.",
      stats: [
        ["6,000 / 6,000", "Paired 6-cause RTL trials, 0/24,000 disturbed"],
        ["18 / 18", "60 MHz Arty clean, veto & recovery cases"]
      ],
      scopes: ["60 MHz Arty", "RTL Sim", "Formal"],
      links: [
        ["Guard RTL", "src/guard.v"],
        ["6-cause sweep", "reports/veto6"],
        ["60 MHz veto log", "reports/board_60mhz"]
      ],
      edges: ["host-guard", "core-guard", "codec-guard", "policy-guard", "guard-pads", "guard-trace"]
    },
    {
      id: "policy",
      title: "Policy Monitor",
      sub: "Autonomous contract watchdog",
      area: "policy",
      tag: "CAUSE 6",
      desc: "A 16-row state table inspects post-guard registered outputs and synchronized inputs each clock tick, asserting policy_abort (veto cause 6) and freezing the trace SRAM when a forbidden bus pattern appears. Because it watches registered outputs, a matched pulse drives low for one clock before release.",
      stats: [
        ["1 clock", "Observed low pulse before cause-6 abort"],
        ["1,000 / 1,000", "Paired policy-abort RTL trials passed"]
      ],
      scopes: ["RTL Sim", "Formal"],
      links: [
        ["Policy RTL", "src/guard.v"],
        ["Veto6 evidence", "reports/veto6"]
      ],
      edges: ["host-policy", "policy-guard", "policy-trace", "pads-policy"]
    },
    {
      id: "trace",
      title: "Flight Recorder",
      sub: "512×32 trace SRAM · delta edges",
      area: "trace",
      tag: "OBSERVABILITY",
      desc: "A dedicated 512×32 hard SRAM macro records pin transitions, 10-bit inter-edge delta timestamps, engine ID, PC, and fault cause autonomously while engines run. It froze the exact hardware edge stream behind the 30/30 sealed blind copper test and read back real Micron N25Q128_3V flash ID and SFDP bytes.",
      stats: [
        ["30 / 30", "Sealed blind copper capture (36 MHz openXC7)"],
        ["27.78 ns", "Edge timestamp resolution at 36 MHz"]
      ],
      scopes: ["60 MHz ASIC", "36 MHz Ext HW", "RTL Sim"],
      links: [
        ["Blind copper test", "reports/board_blind"],
        ["Micron flash log", "reports/board_phy"]
      ],
      edges: ["guard-trace", "policy-trace", "host-trace"]
    },
    {
      id: "pads",
      title: "Signal Pads",
      sub: "ui_in / uo_out / uio · typed in HW",
      area: "pads",
      tag: "EXTERNAL I/O",
      desc: "All external pins enter through two-flip-flop synchronizers and exit strictly through the guard's per-pad enable and drive registers. Tested with real copper loops, an onboard Micron N25Q128_3V flash chip, and a TI DP83848J 10BASE-T Ethernet PHY bridged to a Linux NIC.",
      stats: [
        ["10 / 10", "Real RJ45 ARP + arping + kernel REACHABLE"],
        ["4 / 4", "Read-only Micron N25Q128_3V checks (SFDP)"]
      ],
      scopes: ["60 MHz Arty", "36 MHz Ext HW"],
      links: [
        ["Ethernet & flash", "reports/board_phy"],
        ["Pinout datasheet", "docs/info.md"]
      ],
      edges: ["guard-pads", "pads-core", "pads-policy"]
    },
    {
      id: "macro",
      title: "Physical Macro",
      sub: "8×4 tiles · 60 MHz · 0 max-slew",
      area: "macro",
      tag: "SIGNOFF & LIMITS",
      desc: "Closed at 60 MHz across slow, typical, and fast extracted corners (±5% derate, 0.250 ns uncertainty) with zero routing DRC, zero antenna errors, and 10/10 Tiny Tapeout prechecks. Hosted CI passed 6/6 jobs at 11d9c75. VPWR grid and strict SRAM device LVS remain open against the unmodified PDK.",
      stats: [
        ["+16.9 ps", "Minimum fast-corner hold slack (0 max-slew)"],
        ["23.7 mW", "Diagnostic CI estimate (trimmed OBS copies)"]
      ],
      scopes: ["60 MHz ASIC", "Open limits"],
      links: [
        ["CI replay", "docs/ci-replay.md"],
        ["Open issues", "BUGS.md"]
      ],
      edges: []
    }
  ];

  // Dynamic orthogonal wiring pairs computed from rendered tile bounds.
  const EDGES = [
    ["host-vault",   "host",   "vault",  "bottom", "top"],
    ["host-core",    "host",   "core",   "right",  "top"],
    ["host-guard",   "host",   "guard",  "right",  "top"],
    ["host-policy",  "host",   "policy", "right",  "top"],
    ["host-trace",   "host",   "trace",  "left",   "left"],
    ["vault-core",   "vault",  "core",   "right",  "left"],
    ["core-fabric",  "core",   "fabric", "bottom", "top"],
    ["core-codec",   "core",   "codec",  "bottom", "top"],
    ["core-guard",   "core",   "guard",  "right",  "left"],
    ["codec-guard",  "codec",  "guard",  "right",  "bottom"],
    ["policy-guard", "policy", "guard",  "left",   "right"],
    ["guard-trace",  "guard",  "trace",  "bottom", "top"],
    ["policy-trace", "policy", "trace",  "bottom", "right"],
    ["guard-pads",   "guard",  "pads",   "right",  "top"],
    ["pads-core",    "pads",   "core",   "left",   "bottom"],
    ["pads-policy",  "pads",   "policy", "top",    "bottom"]
  ];

  const mount = document.getElementById("silicon-root");
  if (!mount) return;

  mount.innerHTML = `
    <div class="sil-shell">
      <div class="sil-die-card">
        <div class="sil-topbar">
          <span class="sil-meta">tt_um_ankitraj_interval &nbsp;·&nbsp; 8 × 4 tiles &nbsp;·&nbsp; IHP SG13CMOS5L</span>
          <div class="sil-mode" role="group" aria-label="Die view mode">
            <button type="button" id="sil-mode-sch" aria-pressed="true">Schematic</button>
            <button type="button" id="sil-mode-lay" aria-pressed="false">Filled layout</button>
          </div>
        </div>
        <div class="sil-enclosure" id="sil-enclosure">
          <img class="sil-layout-bg" src="../reports/final-layout.png" alt="" aria-hidden="true">
          <div class="sil-rail sil-rail-l" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>
          <div class="sil-rail sil-rail-r" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>
          <svg class="sil-wires" aria-hidden="true">
            ${EDGES.map(([id]) => `<path data-edge="${id}" d=""/>`).join("")}
          </svg>
          <div class="sil-grid" role="tablist" aria-label="Omega hardware blocks">
            ${BLOCKS.map((b, i) => `
              <button type="button" role="tab" class="sil-tile ${b.core ? "is-core" : ""} ${b.accent ? "is-accent" : ""}"
                      data-area="${b.area}" data-idx="${i}" id="sil-tab-${b.id}" aria-controls="sil-panel"
                      aria-selected="${b.id === "guard" ? "true" : "false"}">
                <span class="sil-dot" aria-hidden="true"></span>
                <strong>${b.title}</strong>
                <small>${b.sub}</small>
              </button>`).join("")}
          </div>
          <div class="sil-pins-note" aria-hidden="true">
            <span>ui_in[7:0] · host SPI</span>
            <span>uio[7:0] · protocol I/O</span>
            <span>uo_out[7:0] · IRQ / status</span>
          </div>
        </div>
      </div>
      <aside class="sil-inspector" id="sil-panel" role="tabpanel" aria-live="polite"></aside>
    </div>`;

  const tiles = Array.from(mount.querySelectorAll(".sil-tile"));
  const paths = Array.from(mount.querySelectorAll("[data-edge]"));
  const wiresSvg = mount.querySelector(".sil-wires");
  const panel = mount.querySelector("#sil-panel");
  const enc = mount.querySelector("#sil-enclosure");
  let active = BLOCKS.findIndex(b => b.id === "guard");

  function anchor(rect, base, side) {
    const x = rect.left - base.left;
    const y = rect.top - base.top;
    if (side === "left") return [x, y + rect.height / 2];
    if (side === "right") return [x + rect.width, y + rect.height / 2];
    if (side === "top") return [x + rect.width / 2, y];
    return [x + rect.width / 2, y + rect.height];
  }

  function layoutWires() {
    const base = enc.getBoundingClientRect();
    if (base.width < 10 || base.height < 10) return;
    wiresSvg.setAttribute("viewBox", `0 0 ${Math.round(base.width)} ${Math.round(base.height)}`);
    const rects = {};
    BLOCKS.forEach((b, i) => { rects[b.id] = tiles[i].getBoundingClientRect(); });
    EDGES.forEach(([id, from, to, fs, ts], idx) => {
      const a = rects[from], b = rects[to];
      if (!a || !b) return;
      const [x1, y1] = anchor(a, base, fs);
      const [x2, y2] = anchor(b, base, ts);
      let d;
      if (id === "host-trace") {
        const railX = Math.max(8, Math.min(x1, x2) - 10);
        d = `M${x1} ${y1} L${railX} ${y1} L${railX} ${y2} L${x2} ${y2}`;
      } else if ((fs === "left" || fs === "right") && (ts === "left" || ts === "right")) {
        const mx = (x1 + x2) / 2;
        d = `M${x1} ${y1} L${mx} ${y1} L${mx} ${y2} L${x2} ${y2}`;
      } else if ((fs === "top" || fs === "bottom") && (ts === "top" || ts === "bottom")) {
        const my = (y1 + y2) / 2;
        d = `M${x1} ${y1} L${x1} ${my} L${x2} ${my} L${x2} ${y2}`;
      } else if (fs === "left" || fs === "right") {
        d = `M${x1} ${y1} L${x2} ${y1} L${x2} ${y2}`;
      } else {
        d = `M${x1} ${y1} L${x1} ${y2} L${x2} ${y2}`;
      }
      paths[idx].setAttribute("d", d);
    });
  }

  function highlight(block) {
    const on = new Set(block.edges);
    paths.forEach(p => p.classList.toggle("lit", on.has(p.dataset.edge)));
  }

  function renderPanel(b) {
    panel.setAttribute("aria-labelledby", "sil-tab-" + b.id);
    panel.innerHTML = `
      <div class="sil-ins-head">
        <span class="sil-tag">${b.tag}</span>
        <div class="sil-scopes">${b.scopes.map(s => `<span>${s}</span>`).join("")}</div>
      </div>
      <h3>${b.title}</h3>
      <p>${b.desc}</p>
      <dl class="sil-stats">
        ${b.stats.map(([num, lbl]) => `<div><dt>${num}</dt><dd>${lbl}</dd></div>`).join("")}
      </dl>
      <div class="links">
        ${b.links.map(([label, rel]) => `<a href="${GH}${rel}">${label} ↗</a>`).join("")}
      </div>`;
  }

  function select(i, focus = false) {
    active = (i + BLOCKS.length) % BLOCKS.length;
    const b = BLOCKS[active];
    tiles.forEach((t, j) => {
      t.setAttribute("aria-selected", String(j === active));
      t.tabIndex = j === active ? 0 : -1;
    });
    if (focus) tiles[active].focus({ preventScroll: true });
    highlight(b);
    renderPanel(b);
  }

  tiles.forEach((t, i) => {
    t.onclick = () => select(i);
    t.onmouseenter = () => highlight(BLOCKS[i]);
    t.onmouseleave = () => highlight(BLOCKS[active]);
    t.onkeydown = e => {
      if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); select(active + 1, true); }
      else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); select(active - 1, true); }
      else if (e.key === "Home") { e.preventDefault(); select(0, true); }
      else if (e.key === "End") { e.preventDefault(); select(BLOCKS.length - 1, true); }
    };
  });

  const btnSch = mount.querySelector("#sil-mode-sch");
  const btnLay = mount.querySelector("#sil-mode-lay");
  btnSch.onclick = () => {
    enc.classList.remove("show-layout");
    btnSch.setAttribute("aria-pressed", "true");
    btnLay.setAttribute("aria-pressed", "false");
  };
  btnLay.onclick = () => {
    enc.classList.add("show-layout");
    btnLay.setAttribute("aria-pressed", "true");
    btnSch.setAttribute("aria-pressed", "false");
  };

  select(active);
  layoutWires();
  if (typeof ResizeObserver !== "undefined") new ResizeObserver(layoutWires).observe(enc);
  window.addEventListener("resize", layoutWires, { passive: true });
})();
