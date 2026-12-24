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

## Layout versus schematic

A separate LibreLane extraction and Netgen comparison on the routed DEF returned a unique match with 11,885 devices and 11,883 nets in each circuit. The default IHP flow uses abstract standard-cell views. This checks the connectivity between instances. The comparison treats library cells as black boxes and does not reverify their internal transistor designs. The [Netgen report](lvs.rpt) lists the exact cells and comparison result.

## Final physical checks

The local TT flow finished. The [manufacturability report](manufacturability.rpt) passed antenna, LVS and DRC. [Magic](magic.rpt) counted zero violations. The template disables its internal KLayout DRC and XOR steps. The separate [TT precheck](precheck.md) ran the actual foundry KLayout rules and passed all ten applicable checks. The template did not run EQY equivalence. Functional gate-level tests are documented separately.

Precheck operated on the KLayout GDS, matching LEF and unpowered netlist while Magic was running. All three files were compared byte for byte with the final local TT package. Use `shasum -a 256 -c reports/design.sha256` from the project root with that package present. The manifest covers RTL, configuration, pin metadata, GDS, OAS, LEF, Verilog and parasitics. Generated package files stay outside source control.

The [routing summary](routing.md) reads 16.067% utilization from global placement, before later clock and timing repair. [Final OpenROAD metrics](metrics.csv) give 18.6756% after those additions. Total routed wire length was 668,189 µm.

### One remaining fanout marker

All three extracted corners report the same [clock root](fanout.rpt), clkbuf_0_clk/X, driving 16 loads against a fanout limit of 8. This is one physical output with a large number of receivers. It is distinct from the pre-clock-tree fanout warning. The final STA checks found no setup, hold, capacitance or slew failures. The template's acceptance checks do not reject this fanout marker. It remains an engineering review item. A future revision could adjust clock-tree branching, then repeat the full physical flow. The measured build keeps the original constraints.
