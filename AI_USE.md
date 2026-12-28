# Development disclosure

I led Omega's architecture decisions, set the verification targets and retained responsibility for release decisions. I co-authored the design with agents. I supplied the architecture brief, reviewed the implementation and tracked failures through revisions. Agents generated and revised RTL, firmware, models, tests, proofs, board tooling and documentation. The RTL, models and checkers share that development history. I do not claim independent human verification.

I used separate examiner and implementation agents for a red-team and blue-team exercise on the frozen RTL. I monitored the [Blind-30 results](reports/blind30/README.md) and reviewed discrepancies between the public specifications and the examiner's timing windows. For example, the examiner's Manchester reference accumulated 27 clocks of drift and accepted the wrong command. I kept the original **15/30** score. After disclosure, I had the same sealed firmware checked against the public contracts. It passed **30/30**, and the checker rejected **39/39** broken variants. This second review used disclosed synthetic cases.

I reviewed the [pi3 wire trials](reports/board/README.md), including rejections, recovery and the `omega_arty_veto` wrapper. Agents helped implement the wrapper, run the experiments and verify the logs. The Pi used physical SPI and UART connections. The concurrent I²C and SPI peers ran on the FPGA. I also reviewed the [timing audit](reports/board/sta_derate_check/README.md) and kept the original hold margin separate from the reduced-uncertainty comparison.

I asked for stronger CAN, USB and Ethernet demonstrations. An agent implemented the [firmware, digital peers and board adapter](docs/links.md) and ran the local tests. These simulations share that development history. The new adapter still needs physical testing.

I used the Tiny Tapeout template and SRAM example, Ken Pettit's power-distribution work and IHP behavioral models. See [NOTICE](NOTICE) and the source headers for attribution.
