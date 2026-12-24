# Physical measurements

The silicon target is the 8×4 IHP SG13CMOS5L Tiny Tapeout slot. The nominal 32-tile estimate in the competition brief is about 1 mm². The actual DEF supplied by TT for this run has a boundary of 1724.16 × 710.64 µm. The tool reports about 1.225 mm² of die area and 1.208 mm² of core area. The template defines the boundary. The RTL cannot use the entire rectangle for cells.

| Metric | Measured result | Where to check |
|---|---:|---|
| Yosys mapped cells | 8,995 including tie cells | [Synthesis report](synthesis.rpt) |
| Mapped area | 180,288.612 µm² | Same report |
| Sequential area | 89,796.470 µm², 49.81% | Same report |
| Routed standard cells excluding fill | 225,633 µm² | [OpenROAD metrics](postroute.json) |
| Utilization excluding fill | 18.68% | Same metrics |
| Clock | 20 ns / 50 MHz | Template src/config.json |
| Worst setup slack | +6.1662 ns | [Extracted timing](timing.rpt) |
| Worst hold slack | +0.1065 ns | Same report |
| Setup/hold violations | 0 / 0 | Same report |
| Max capacitance/slew violations | 0 / 0 | Same report |
| VPWR and VGND | All shapes connected | [Power grid](power-grid.rpt) |

| Nominal RC corner | Voltage | Temperature | Setup margin | Hold margin |
|---|---:|---:|---:|---:|
| Slow | 1.08 V | 125 °C | +6.1662 ns | +0.6250 ns |
| Typical | 1.20 V | 25 °C | +11.2009 ns | +0.2959 ns |
| Fast | 1.32 V | −40 °C | +13.6961 ns | +0.1065 ns |

**What changed after synthesis?** The [pre-layout report](prelayout.rpt) flagged 1,743 hold violations in the fast corner. A very short data path can change too soon for the receiving register. The flow inserted delay cells and built the clock tree. After routing and parasitic extraction the fast corner had positive hold slack. The extra cells and wiring help explain why the final standard-cell area is larger. A clock period increase alone would not repair a hold violation.

The standard SDC uses 4 ns input and output delays, 0.25 ns clock uncertainty, 0.15 ns clock transition and 5% derating. STA does not model the full shuttle, external device, metastability or board load. The power-grid report uses estimated switching and generic source positions. Its connectivity check is useful, but its absolute power and voltage drop are estimates.

Warnings to retain in context include the template's fallback SDC, large clock fanout before buffering, router support for some LEF58 enclosure syntax, absent long-wire threshold and generic source positions for IR analysis. Independent precheck matters even when the router reports zero violations. The relevant source commit for the physical build is 820bf51b06540924599ae51bccfc97620020715b. Further firmware, tests and documentation use identical RTL, pin metadata and constraints.
