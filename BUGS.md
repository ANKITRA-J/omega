# Open engineering issues

## Physical release blockers

1. All three 60 MHz timing corners pass on the repaired global layout. The narrowest setup and hold estimates are +0.236 ns and +0.129 ns. The worst setup path runs from the P1 drive register to E3 cached instruction bit 7. No false paths were added. The 0.75 ns internal setup repair goal was more aggressive than the final margin. Only extracted timing can establish the routed result.
2. Earlier repair steps emitted EST-0026 and RSZ-0062 warnings. The last incremental step and separate per-corner estimates were free of timing and electrical violations. The detailed router reported 96 initial off-grid pin warnings on imem1 and imem2. Check the final disconnected pin and routing reports.
3. OpenROAD reports 49 VPWR overlaps in SRAM obstruction boxes and fails the power-grid check. A separate geometry extraction connects every declared supply port to a contacted macro rail and finds no Metal4 drawing in those 49 boxes. Full-chip electrical connectivity, IR drop and independent physical verification remain open.
4. Detailed routing, extracted timing, SDF replay, final antenna, GDS, precheck, full DRC and transistor-level LVS need separate results. The SRAM template bypasses several checks. A successful global step is insufficient for release.

## Functional boundaries

- The bridge image needs a same-rate 0x55 preamble for each byte, idle-high input at load and a gap for output. The burst image handles eight 8N1 payloads per preamble. It stops after eight, uses fixed timing within the burst and relies on the host to compare CRCs. Training measures the first pulse. Later transitions provide synchronization without validating every width. Malformed streams can desynchronize the two receivers. Recover with abort and reload. The pulse estimate has integer precision and cannot follow within-byte drift.
- A queue operation times out after 65,536 blocked clocks. The audit demonstration triggers P7 during the second transaction. An absent trigger eventually times out. The open-drain maximum-low counter is 12 bits. Longer limits require external policy or firmware.
- STUFF uses an explicit insertion slot. The CRC and PWM demonstrations exercise only part of the codec. A bit-step block is insufficient evidence for USB, CAN, Ethernet or electrical compliance. Differential pairs, fast clock recovery, QSPI DMA and breakpoint debugging remain outside this build.
- A trace word holds a single event. Simultaneous faults have separate status nibbles but can share only one trace record. Abort clears pointers, not SRAM contents. Treat unwritten trace entries as undefined.
- Formal results cover a stable pin rule set, synchronous loader framing and one generic queue. Loader-to-pad behavior, full processor equivalence, all instruction timings and four-engine isolation are not proven. The C++ program checks captured bus behavior and is not an instruction-level reference model.
- The FPGA adapter assumes the top-level memory connections, transfers full words and omits BIST. The ULX3S image uses internal loopback with diagnostic LEDs. No physical FPGA capture or Shrike-FI port is claimed.
