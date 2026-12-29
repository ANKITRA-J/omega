# Omega in four minutes

**Target runtime 4 min 15 s.** Record a local terminal and a PDF or SVG viewer at 1080p. Use a large prompt with the username and machine name hidden. Put a persistent source label in the upper corner of each shot. Use **RTL simulation**, **pi3 archive**, **formal proof** or **extracted ASIC analysis**. Keep the clock and unit visible when zooming.

## Before recording

Start in the repository root. Follow the [tool setup](competition.md), [proof instructions](../formal/bounds/) and [paper build](../paper/). Prebuild the simulator and run the slow checks off camera. Run each command to completion. Stop if a check fails.

```sh
git status --short --branch
git diff --exit-code 554737d -- src spec reports/final-checks.json
sh verification/bench/build.sh
python3 verification/bench/extra_links_check.py > build/competition/individual.txt
diff -u reports/extensions/peers.txt build/competition/individual.txt
sh formal/bounds/run.sh > build/competition/proof.txt 2>&1
shasum -a 256 -c reports/extensions/evidence.sha256
(cd reports/board_60mhz && shasum -a 256 -c evidence.sha256)
make -C paper check
```

Open the [layout](../reports/final-layout.png), [paper](../paper/Omega.pdf), [five board figures](figures/) and [hardware results table](../README.md#60-mhz-on-pi3). Set the terminal to at least 110 columns. Rehearse the commands in the next section with the same environment.

## Recording cues

### 0:00–0:25 · Can one program corrupt another transfer?

Show the layout, then the architecture on page 3. Follow one output through the guard. Label the layout **extracted ASIC analysis**.

> Omega has four programmable engines. Suppose one tries to drive a wire that another engine owns. Can the chip block that write, tell us which instruction caused it, and finish the transfers already in progress? I’ll test that on the same RTL used for the 60 MHz layout.

### 0:25–1:08 · A controlled fault

Switch to **RTL simulation**. Run the commands live. Show the first two lines with matching hashes, then the last line. Highlight the PC and cause fields in the [test](../verification/bench/extra_concurrent.py).

```sh
cat build/competition/individual.txt
python3 verification/bench/extra_concurrent.py
```

> One engine checks an HDLC frame. Another answers a Manchester command. A third reads a simulated SWD target. During the reply, engine three tries to drive P7 high while its owner drives low. The trace identifies engine three, instruction one. We repeat with a no-op, then compare every output value and enable for 8,680 clocks. All eight pairs match. The interrupt is the intended difference. The test also checks the replies, so two equally broken runs would fail.

### 1:08–1:42 · What the FPGA recorded

Label **pi3 archive · 60 MHz**. Run the offline check, show [veto.svg](figures/veto.svg) and point out the two activity flags. Keep the label visible for the next three shots.

```sh
python3 docs/figures/pi3.py --check
```

> The five plots come from 182 recorded Arty cases. This is a different workload. A Raspberry Pi drove real UART and host SPI wires. The I²C and SPI peers and the P7 monitor ran in the FPGA. Across six rates, each injected violation triggered an interrupt while both transfers were active. The counter reads 82 from I²C activity. The offending instruction’s issue time wasn’t captured.

### 1:42–2:04 · Follow the CAN signal

Open [can.svg](figures/can.svg). Point to the ACK interval and the resolved bus level.

> At 500 kilobits per second, the CAN logic level left JA3 and returned through BCM9 to JB3. The receiver acknowledged sixteen frames for 120 clocks each, starting four clocks into the nominal slot. It stayed silent in twenty-three cases, including every single CRC-bit flip. This was single-ended copper loopback. Differential CAN remains untested.

### 2:04–2:36 · Two digital peers

Show [usb.svg](figures/usb.svg) for 16 seconds and [arp.svg](figures/arp.svg) for 16 seconds. Label both **on-FPGA peer**.

> The USB host peer exercised interrupt IN, retries and negative cases. Turnaround ranged from 141 to 143 clocks. The Ethernet peer requested addresses at ten megabits per second. Six responses passed the frame checksum and seventeen cases stayed silent. These tests stop at the digital interface. PC enumeration and a physical Ethernet link still need external hardware.

### 2:36–2:56 · A rate boundary

Open [uart.svg](figures/uart.svg) and highlight the axis label.

> The predicted UART limit is 1.25 megabaud. The 1.260 request passed and 1.275 was rejected. Those numbers are software requests. Without measuring the wire, we can’t attribute that difference to the USB-to-serial adapter.

### 2:56–3:35 · What the proof covers

Switch to **formal proof**, show the recorded output from this checkout, then the mutation table and the two grades on paper page 9.

```sh
tail -n 8 build/competition/proof.txt
python3 verification/priority3/results.py | head -n 7
tail -n 1 reports/meta-check.txt
```

> The guard proof establishes release on the deciding edge. The queue proof requires equal traffic to the selected destination. Simulation detected 2,725 selected mutations. The other 148 were proved equivalent under the stated assumptions. Eight forced-pass probes were caught. We also kept a grading failure. The sealed synthetic exam scored fifteen out of thirty. After disclosure, a corrected contract audit passed the same firmware on all thirty.

### 3:35–4:15 · Physical limits and reproduction

Switch to **extracted ASIC analysis**. Show page 11 and the [timing table](../README.md#asic-timing-and-layout). Show the references on page 20, then end on page 19 and the [reproduction commands](../README.md#reproduction).

> Extracted timing passed at 60 MHz across three corners with five percent derating and 250 picoseconds of clock uncertainty. The smallest hold margin was about seventeen picoseconds. Routing and antenna checks were clean. Strict device LVS failed at the SRAM comparison, VPWR still failed its grid check, and IR drop is unverified. The archive preserves the measurements and scripts. The 60 MHz bitstream list lacks full digests, so it cannot authenticate the programmed binaries. You can rerun these digital tests and rebuild the figures and paper locally.

Leave the final frame visible for three seconds. Identify the local revision in the description and label archived board captures separately from simulations and proofs.
