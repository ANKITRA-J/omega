# Open engineering issues

## Physical release blockers

1. The latest global-route estimate at the 60 MHz constraint has 484 failing setup endpoints in the slow corner. Worst slack is −0.497 ns. All three hold estimates are positive. At 56 MHz the same layout has positive setup and hold estimates, with the electrical violations still present. A fallback clock requires firmware timing review.
2. The slow critical path starts at E3 instruction argument bit 7 and ends at E0 period bit 6. Check the shared guard, arbitration and retirement control before changing the period arithmetic again. Examine paths under static ownership with formal checks. No false-path exception has been applied.
3. The latest global layout has 11 fanout violations per corner, up to five capacitance violations and four slow-corner slew violations. Some repair passes emitted EST-0026 missing-route warnings during updates. Subsequent per-corner STA read the updated global routes. Detailed routing and extraction are still needed.
4. OpenROAD flagged 49 VPWR-to-macro overlap boxes in a separate check after the power-stripe extension. There is no SRAM Metal4 drawing inside those specific boxes in the source GDS. This observation alone cannot establish electrical connectivity. Resolve the discrepancy, inspect the routed rails, run DRC and LVS and verify IR drop.
5. No completed detailed route, extracted timing, SDF replay, GDS, final antenna check, precheck, transistor-level LVS or hardware capture is claimed for Omega. The stock workflow and the staged timing experiment differ.

## Functional boundaries

- Each UART payload needs a same-rate 0x55 preamble, idle-high input at load and a gap for SPI output. Training measures the first pulse. Later transitions provide synchronization without validating every width. Malformed streams can desynchronize the two receivers. Recover with abort and reload. The pulse estimate has integer precision and cannot follow within-byte drift.
- A queue operation times out after 65,536 blocked clocks. The audit demonstration triggers P7 during the second transaction. An absent trigger eventually times out. The open-drain maximum-low counter is 12 bits. Longer limits require external policy or firmware.
- STUFF uses an explicit insertion slot. The CRC and PWM demonstrations exercise only part of the codec. A bit-step block is insufficient evidence for USB, CAN, Ethernet or electrical compliance. Differential pairs, fast clock recovery, QSPI DMA and breakpoint debugging remain outside this build.
- A trace word holds a single event. Simultaneous faults have separate status nibbles but can share only one trace record. Abort clears pointers, not SRAM contents. Treat unwritten trace entries as undefined.
- Formal results cover a stable pin rule set and one generic queue. Loader-to-pad behavior, full processor equivalence, all instruction timings and four-engine isolation are not proven. The C++ program checks captured bus behavior and is not an instruction-level reference model.
- The FPGA adapter assumes the top-level memory connections, transfers full words and omits BIST. No board-specific IO wrapper, bitstream or live measurements are included.
