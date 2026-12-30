(() => {
  "use strict";
  const source = path => "https://github.com/ANKITRA-J/omega/" +
    (/\.[a-z0-9]+$/i.test(path) ? "blob" : "tree") + "/main/" + path;

  // Accurate architectural map matching src/project.v, src/guard.v, and archived reports.
  const BLOCKS = [
    {
      id: "host",
      title: "Host Port",
      sub: "48-bit SPI",
      tag: "CONTROL PLANE",
      desc: "The host writes programs, pin rules and codec assignments over SPI. A CRC-32 seals the image. Status reads can run alongside the engines. Trace reads require a frozen recorder or stopped engines.",
      stats: [
        ["7.682 ns", "Slow-corner modeled host SPI budget (SDF)"],
        ["0 clocks", "Active-lane jitter during register reads (RTL)"]
      ],
      scopes: ["Gate-level SDF", "RTL simulation"],
      links: [
        ["Host & loader", "src/host.v"],
        ["SPI delay sweep", "reports/tt_mux_timing"],
        ["VM replay", "reports/tt_bringup_mpy"]
      ]
    },
    {
      id: "vault",
      title: "Instruction Vaults",
      sub: "4 × 256 words",
      tag: "HARD MACROS",
      desc: "Each engine has a private 256-word instruction bank. The ARP responder spans all four banks, using 194, 148, 158 and 211 words. The programs can change without editing the RTL.",
      stats: [
        ["2 KB", "Four private 256×16 instruction banks"],
        ["1,422 B", "ARP responder across four banks (711 words)"]
      ],
      scopes: ["60 MHz FPGA", "36 MHz external"],
      links: [
        ["ARP responder", "tools/arp10.py"],
        ["Macro audit", "reports/sram-contacts.csv"]
      ]
    },
    {
      id: "core",
      title: "Quad Engine Array",
      sub: "E0 – E3",
      tag: "EXECUTION",
      desc: "Each engine runs its own program. In the board replay, E0 receives UART traffic, E1 sends I²C, E2 replies on SPI and E3 attempts an illegal drive. The feed benchmark is a separate simulation.",
      stats: [
        ["182 / 182", "60 MHz Arty A7-35T cases (Vivado, pi3)"],
        ["305 clk", "Feed-to-order latency, 0 jitter (60 MHz RTL)"]
      ],
      scopes: ["60 MHz FPGA", "60 MHz RTL"],
      links: [
        ["60 MHz archive", "reports/board_60mhz"],
        ["Feed benchmark", "reports/feed_bench"],
        ["Concurrency matrix", "reports/concurrency"]
      ]
    },
    {
      id: "fabric",
      title: "Interval Fabric",
      sub: "4 queues",
      tag: "DATA & TIMING",
      desc: "A token carries a byte, timing information, flags and a type. A full destination can stall a writer. In 32 shared-queue trials this extended a low interval by up to eight clocks.",
      stats: [
        ["416 / 448", "Concurrent comparisons exact vs solo (RTL)"],
        ["+8 clocks", "Max stretch in 32 shared-queue runs (133.3 ns)"]
      ],
      scopes: ["RTL simulation", "Formal"],
      links: [
        ["Concurrency report", "reports/concurrency"],
        ["Queue proofs", "formal/bounds"]
      ]
    },
    {
      id: "codec",
      title: "Shared Codecs",
      sub: "2 units",
      tag: "ACCELERATORS",
      desc: "Two programmable units support CRC, bit stuffing, NRZI and Manchester operations. The Ethernet firmware emits data and phase separately. The FPGA wrapper performs the Manchester XOR outside Omega.",
      stats: [
        ["2 units", "Statically assigned per sealed image"],
        ["CRC-32", "Computed live inside Omega for ARP FCS"]
      ],
      scopes: ["60 MHz FPGA peer", "36 MHz external"],
      links: [
        ["Codec RTL", "src/codec.v"],
        ["Link protocols", "docs/links.md"]
      ]
    },
    {
      id: "guard",
      title: "Safety Firewall",
      sub: "6 veto causes",
      tag: "PIN ISOLATION",
      desc: "The guard checks ownership, drive mode and timing before a write reaches the pin. A veto clears only the offending engine’s outputs. In the Arty trials, the I²C target, SPI controller and P7 monitor were FPGA peers.",
      stats: [
        ["6,000 / 6,000", "Paired 6-cause RTL trials, 0/24,000 disturbed"],
        ["18 / 18", "60 MHz Arty clean, veto & recovery cases"]
      ],
      scopes: ["60 MHz FPGA peer", "RTL simulation", "Formal"],
      links: [
        ["Guard RTL", "src/guard.v"],
        ["6-cause sweep", "reports/veto6"],
        ["60 MHz veto log", "reports/board_60mhz/pi3-veto-60mhz.jsonl"]
      ]
    },
    {
      id: "policy",
      title: "Policy Monitor",
      sub: "16 states",
      tag: "CAUSE 6",
      desc: "Each policy row tests synchronized inputs and registered outputs. A match can freeze the recorder or halt selected engines. In the cause 6 sweep, P2 was low for one clock before the policy released it.",
      stats: [
        ["1 clock", "Observed low pulse before cause-6 abort"],
        ["1,000 / 1,000", "Paired policy-abort RTL trials passed"]
      ],
      scopes: ["RTL simulation", "Formal"],
      links: [
        ["Policy RTL", "src/guard.v"],
        ["Six-cause sweep", "reports/veto6"]
      ]
    },
    {
      id: "trace",
      title: "Flight Recorder",
      sub: "512 × 32 bits",
      tag: "OBSERVABILITY",
      desc: "The trace SRAM stores transitions, elapsed time and fault context. During the blind copper test Omega captured the edges on P4 and P5. A host classified the traces offline before the answer key was unsealed.",
      stats: [
        ["30 / 30", "Sealed blind copper capture (36 MHz openXC7)"],
        ["27.78 ns", "Edge timestamp resolution at 36 MHz"]
      ],
      scopes: ["36 MHz copper", "FPGA capture"],
      links: [
        ["Blind copper test", "reports/board_blind"],
        ["Trace interface", "src/project.v"]
      ]
    },
    {
      id: "pads",
      title: "Signal Pads",
      sub: "8 bidirectional",
      tag: "EXTERNAL I/O",
      desc: "The guard drives P0–P7 and six dedicated outputs. Separate 36 MHz FPGA tests used a physical Ethernet PHY and an onboard Micron flash chip. The Ethernet wrapper buffered transfers between Omega and the PHY.",
      stats: [
        ["10 / 10", "Real RJ45 ARP + arping + kernel REACHABLE"],
        ["4 / 4", "Read-only Micron N25Q128_3V checks (SFDP)"]
      ],
      scopes: ["36 MHz external"],
      links: [
        ["Ethernet & flash", "reports/board_phy"],
        ["Pinout datasheet", "docs/info.md"]
      ]
    },
    {
      id: "macro",
      title: "Physical Macro",
      sub: "8 × 4 tiles",
      tag: "SIGNOFF & LIMITS",
      desc: "The filled layout met 60 MHz at three extracted corners with ±5% derating and 0.250 ns clock uncertainty. All ten prechecks passed. With the original abstracts VPWR fails, and strict device LVS fails inside both SRAMs. No fabricated silicon yet.",
      stats: [
        ["+16.9 ps", "Fast-corner hold slack, zero slew violations"],
        ["23.7 mW", "Diagnostic CI estimate (trimmed OBS copies)"]
      ],
      scopes: ["Extracted timing", "Diagnostic power"],
      links: [
        ["Timing", "reports/extracted.csv"],
        ["CI replay", "docs/ci-replay.md"],
        ["Open issues", "BUGS.md"]
      ]
    }
  ];

  // Logical connections, not placement coordinates. Endpoints use the grid below.
  const routes = {
    "host-vault":"M292 108H374", "host-core":"M202 172V204H447V236",
    "host-guard":"M252 172V188H770V236", "host-policy":"M120 172V215H322V500H374",
    "host-trace":"M166 44V21H834V44", "vault-core":"M500 172V236",
    "core-fabric":"M374 300H292", "core-codec":"M444 364V400H190V428",
    "core-guard":"M626 300H708", "codec-guard":"M292 462H347V385H763V364",
    "policy-guard":"M626 462H665V332H708", "guard-trace":"M834 236V172",
    "policy-trace":"M562 428V413H690V148H708", "guard-pads":"M834 364V428",
    "pads-core":"M708 532H649V332H626", "pads-policy":"M708 492H626"
  };
  const cells = ["host","vault","trace","fabric","core","guard","codec","policy","pads","macro"]
    .map(id => BLOCKS.find(b => b.id === id));
  const mount = document.getElementById("silicon-root");
  const tile = (b,i) => `<button type="button" role="tab" class="sil-tile"
      id="sil-tab-${b.id}" aria-controls="sil-panel"
      style="left:${4+33.4*(i%3)}%;top:${(44+192*Math.floor(i/3))/6}%">
      <span class="sil-dot" aria-hidden="true"></span>
      <strong>${b.title}</strong><small>${b.sub}</small></button>`;
  mount.innerHTML = `
    <div class="sil-shell">
      <div class="sil-die-card">
        <div class="sil-topbar">
          <span class="sil-meta">IHP SG13CMOS5L · 8 × 4</span>
          <div class="sil-mode" role="group" aria-label="Die view">
            <button id="sil-mode-sch" aria-pressed="true">Schematic</button>
            <button id="sil-mode-lay" aria-pressed="false">Filled layout</button>
          </div>
        </div>
        <div class="sil-enclosure" id="sil-enclosure">
          <div id="sil-map" role="tablist" aria-label="Omega hardware blocks">
            <div class="sil-grid">
              <svg class="sil-wires" aria-hidden="true" viewBox="0 0 1000 600" preserveAspectRatio="none">
                ${Object.entries(routes).map(([key,path])=>`<path data-edge="${key}" d="${path}"/>`).join("")}
              </svg>
              ${cells.slice(0,9).map(tile).join("")}
            </div>
            <button type="button" role="tab" id="sil-tab-macro" class="sil-tile" aria-controls="sil-panel">
              <strong>Physical Macro</strong><small>8 × 4 tiles</small>
            </button>
          </div>
          <a id="sil-filled" hidden href="../reports/final-layout.png" title="Open the full layout image">
            <img src="../reports/final-layout.png" alt="Archived layout with four instruction memories and one trace memory">
            <span>Archived GDS · 70f155b9 ↗</span>
          </a>
        </div>
      </div>
      <aside class="sil-inspector" id="sil-panel" role="tabpanel" aria-live="polite"></aside>
    </div>`;

  const tiles = Array.from(mount.querySelectorAll(".sil-tile"));
  const panel = document.getElementById("sil-panel");
  const map = document.getElementById("sil-map");
  const filled = document.getElementById("sil-filled");
  const schematic = document.getElementById("sil-mode-sch");
  const layout = document.getElementById("sil-mode-lay");
  let active = cells.findIndex(b=>b.id==="guard");

  function highlight(id) {
    for (const p of mount.querySelectorAll("[data-edge]")) {
      p.classList.toggle("lit", id==="macro" || p.dataset.edge.split("-").includes(id));
    }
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
        ${b.links.map(([label, rel]) => `<a href="${source(rel)}">${label} ↗</a>`).join("")}
      </div>`;
  }

  function select(i, focus = false) {
    active = (i + cells.length) % cells.length;
    const b = cells[active];
    tiles.forEach((t, j) => {
      t.setAttribute("aria-selected", String(j === active));
      t.tabIndex = j === active ? 0 : -1;
    });
    if (focus) tiles[active].focus({ preventScroll: true });
    highlight(b.id);
    renderPanel(b);
  }

  tiles.forEach((t, i) => {
    t.onclick = () => select(i);
    t.onmouseenter = () => highlight(cells[i].id);
    t.onmouseleave = () => highlight(cells[active].id);
    t.onkeydown = e => {
      if (e.key === "ArrowDown") { e.preventDefault(); select(i===9?0:Math.min(9,i+3),true); }
      else if (e.key === "ArrowUp") { e.preventDefault(); select(i===9?7:i<3?9:i-3,true); }
      else if (e.key === "ArrowRight") { e.preventDefault(); select(active + 1, true); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); select(active - 1, true); }
      else if (e.key === "Home") { e.preventDefault(); select(0, true); }
      else if (e.key === "End") { e.preventDefault(); select(cells.length - 1, true); }
    };
  });

  function switchView(showLayout) {
    map.hidden = showLayout;
    filled.hidden = !showLayout;
    schematic.setAttribute("aria-pressed",String(!showLayout));
    layout.setAttribute("aria-pressed",String(showLayout));
    if (showLayout) {
      renderPanel(cells[9]);
      panel.setAttribute("aria-labelledby",layout.id);
      panel.setAttribute("role","region");
    } else {
      panel.setAttribute("role","tabpanel");
      select(active);
    }
  }
  schematic.onclick = () => switchView(false);
  layout.onclick = () => switchView(true);
  select(active);
})();
