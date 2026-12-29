# Omega on an Arty A7-35T

For the separate 36 MHz CAN and USB adapter, see [its wiring and tests](links.md#arty-a7-35t-test-adapter). Its JD assignments differ from the 25 MHz link image.

The two targets below use the XC7A35T-CSG324-1, the board's 100 MHz E3 oscillator, one PLLE2_BASE with a 1 GHz VCO and a BUFG supplying 25 MHz. Reset release waits for PLL lock. The design has one logic clock. Both builds check the clock rates reported by nextpnr before packing. The timing numbers are openXC7 estimates. The router warns that it has no measured clock delays for the underlying xc7a50t clock tree. This matters when interpreting either estimate.

The older 25 MHz probe in build/arty_a7 applied a 40 ns constraint directly to E3. Keep that probe for comparison only. **Do not program it.** The targets here use separate build directories and a 10 ns input constraint.

## Additional board builds

See the [timing and results tables](../README.md#hardware-experiments). The [36 MHz archive](../reports/board_links/) includes build summaries, scripts, wrappers and captures. Use `python3 tools/arty_build.py arty_can` for the 36 MHz [CAN fixture](../fpga/arty_can.v). With JA8 low before arming, the sender and ACK merge on JA3 and return on JB3 through BCM9. Keep BCM9 configured as an input. The [60 MHz wrappers](../reports/board_60mhz/wrappers/) instead use the 100 MHz source multiplied by nine and divided by 15. Vivado 2026.1 Enterprise ran under a 60-day evaluation license. All five workloads in this campaign ran with the PLL set to 60.0 MHz. The USB estimate of 62.21 MHz follows from setup slack. JD was unconnected on pi3, so the generic bus build has timing evidence only.

All six [timing summaries](../reports/board_60mhz/timing/) meet setup and hold. Each reports zero missing or constant clocks, pulse-width clock findings, unconstrained internal endpoints, combinational loops and latch loops. The [per-build counts](../reports/board_60mhz/#timing) show 5–10 inputs and 5–9 outputs without external delay constraints. These are Pmod, A9 UART and LED ports where fitted. The [core](../src/project.v) samples host and data inputs through two flip-flops. Some [wrapper enables](../reports/board_60mhz/wrappers/arty_link_60.v) also use raw arm and chip-select signals. External connector timing remains unverified.

For link and veto, the Pi used physical JA1–4 SPI and `/dev/ttyUSB1`. The veto I²C target, SPI controller and P7 monitor resided on the FPGA. At 60 MHz the configured lower bound gives 60 MHz / 48 = 1.25 Mbaud. The highest accepted request was 1.26 Mbaud and the lowest rejected request was 1.275 Mbaud. The [high-speed FT2232H divisor model](figures/) does not explain the crossing by itself. The actual UART baud was not independently scoped.

The [link script](../reports/board_60mhz/scripts/pi3_link_60.py) allowed either valid CRCs or status `0x9bbd0050` for the five requests above 1.25 Mbaud. The observed transition describes these particular requests. The concurrent test disarmed and re-armed the wrapper between trials. Only the bytes delivered during the fault demonstrate uninterrupted work.

## Hardware replay limits

The 36 MHz build summaries include file hashes. The [60 MHz inventory](../reports/board_60mhz/bitstreams.sha256) contains all six full SHA-256 digests. The approximately 2.1 MB images remain outside Git. Use the [archive verification commands](../reports/board_60mhz/#archive-and-replay) to match local copies before hardware use.

The [five input files](../reports/board_60mhz/inputs/) are `arp_cases.json`, `can_cases_60.json`, `link60_frames.json`, `usb_cases_60.json` and `veto60_frames.json`. The [runners](../reports/board_60mhz/scripts/) read and write relative to the working directory. Copy the JSON files to a new run directory on the configured Pi so new captures stay separate from archived logs. The [offline audit](../paper/AUDIT.md) checks the inputs and recorded results without board access.

## Recorded hardware runs at 25 MHz

The [pi3 archive](../reports/board/README.md) records successful programming of both images and a third concurrent-veto image. The Pi exercised the Arty over real JA and USB-UART connections. The link run recorded 1,309/1,309 valid bursts and 27/27 expected rejections. The [sweep](../reports/board/pi3-cliff.svg) brackets the transition between 520,000 and 525,000 requested baud. On pi3 there was no kernel SPI device. The [archived runners](../reports/board/scripts/) used gpiozero or lgpio for userspace mode 0 transfers. The spidev examples below apply to a host that exposes SPI0.

The [concurrent wrapper](../reports/board/veto_wrapper/arty_veto.v) used the same 25 MHz clock and unmodified core. Its estimated maximum frequency was 44.42 MHz. The Pi sent the UART data and read the peer capture. The I²C target, SPI controller and P7 monitor operated in the same FPGA fabric. All [12 clean, veto and recovery cases](../reports/board/pi3-concurrent-veto.jsonl) passed. IRQ was sampled at count 82 on all four vetoes. The wrapper increments the counter while I²C is active. The two ACK fields contain sampled line levels, so zero means both bytes were acknowledged. No HLS camera, JD analyzer or commercial IC supplied a separate measurement.

## Reproduce locally

Run from the project root. The simulations need Icarus and Python 3. Board builds need the Apio openxc7 and oss-cad-suite packages. The tested installation used Apio 1.7.0 with both packages dated 2026.11.28. The script locates the executables directly under the Apio packages directory. It does not change the shell environment or connect to a board.

```sh
make arty-sim
make arty
make arty-link
```

The last two targets rerun the simulation before building. To use another packages directory, pass `--packages` to `python tools/arty_build.py arty` or `python tools/arty_build.py arty_link`. Images are hardware specific. Verify the board part, wiring and directions before use.

| Image | Purpose | Router estimate |
|---|---|---:|
| `build/arty/omega-arty.bit` | Autonomous four-engine demonstration with no Pmod connections | 43.96 MHz |
| `build/arty_link/omega-arty-link.bit` | SPI host, USB UART input and SPI output on physical JD pins | 50.05 MHz |

The standalone target reuses the ULX3S fixture. BTN0 holds reset and BTN1 selects the return-bit inversion during reset. LD4 through LD7 show done, pass, mismatch and error respectively. After a clean run LD4 and LD5 light. With the injected error LD4 and LD6 light. The four blue channels mirror the protocol signals. No user firmware is required on the host.

## External link

The second target runs the original ASIC RTL behind the FPGA memory adapter. It boots over the real host SPI, accepts bytes on the USB UART and uses JD pins for the emulated SPI output. JD is separate from the host SPI. Its bidirectional buffers return actual input levels to the chip. Injection inverts the sampled copy of bit 19. It never drives against an output. In simulation the bench independently captured all 64 outgoing bits.

| Board pin | Direction at FPGA | Connection |
|---|---|---|
| JA1, JA2, JA3, JA4 | In, in, tri-state out, in | SPI0 CE0, MOSI, MISO, SCLK on BCM 8, 10, 9, 11 |
| JA7 | In, pulled down | BCM 19 enables operation. Low gates off external outputs and holds reset after synchronization |
| JA8 | In, pulled down | BCM 21 enables return-bit inversion |
| A9 | In | USB serial from host to P4, 8N1 at the requested rate |
| JD1, JD2, JD3, JD4 | Bidirectional | P0 MOSI, P1 SCLK, P2 unused in this image, P3 active-low select |
| LD4, LD5, LD6, LD7 | Out | Stable clock, live, injection enabled, core IRQ |

The pin table assumes the [Digilent master constraints](https://github.com/Digilent/digilent-xdc/blob/master/Arty-A7-35-Master.xdc) and the lab's [documented Pi connection](https://docs.fpgas.online/en/latest/boards/arty-a7/setup/wiring.html). In that configuration JA and JB share SPI data and clock. The design leaves JB and JC unused. Check the assigned host wiring first. Keep JD unloaded or use high-impedance logic analyzer inputs for the initial test. A peripheral on JD needs a pull-up on active-low select. Avoid any second driver on MISO.

After the correct image is loaded on a compatible, verified setup, the host needs SPI0 CE0 enabled, GPIO access, Python 3, gpiozero, pyserial and spidev. Run this on that host with its UART device path.

```sh
python tools/arty_link.py --pi-uart /dev/ttyUSB1 --data 0123456789abcdef
```

This command actively drives BCM 19 and 21, sends SPI frames and writes the serial port. With no arguments the tool only prepares local simulation files. The driver runs clean, fault and recovery cases, reads status and both CRCs, compares each to a zlib-based reference, then disarms. The default payload is 00 FF 55 AA 81 01 FD 73.

The wire demo prefixes the burst firmware on each lane with a slow timeout for the first 0x55 wake byte. This gives the host about 2.68 seconds to switch links. A second 0x55 supplies the actual baud training, followed immediately by the eight bytes. The simulation inserts a 3.1 ms gap before wake, longer than the normal unscaled timeout. No change to the chip or the original burst image is needed.

## Verification limits

The [original simulation](../reports/arty-sim.txt) models the PLL ratio and lock delay functionally. It checks the SPI signature, data, both CRCs, output releases, status and button recovery. The distinct [board evidence](../reports/board/README.md) covers the Pi link and same-FPGA peers. Neither source measures signal integrity.

### Replay the archived concurrent wrapper

Run these commands from the repository root with Icarus Verilog. The simulator resolves `veto_clean.hex` and `veto_fault.hex` relative to its working directory. The subshell runs it beside both images and leaves the caller in the repository root.

```sh
w=reports/board/veto_wrapper
d=$(mktemp -d)
iverilog -g2012 -Isrc -DSIM -s arty_veto_tb -o "$d/test.vvp" src/*.v fpga/sram.v fpga/arty_clock.v "$w/arty_veto.v" "$w/arty_veto_tb.v"
(cd "$w" && vvp "$d/test.vvp")
```

Expect CLN1, VETO and REC2 to pass. The archived simulation reports IRQ count 81 and veto status `0x20000055`. The [live runner](../reports/board/veto_wrapper/pi3_veto_run.py) extends waits for host turnaround and halts E0 after one byte. Live veto status is `0x20000054` and count 82. Use `python3 verification/board_audit.py` to check the recorded captures offline. The [Blind-30 results](../reports/blind30/README.md) are separate digital simulations.

## Record a Pi endurance test

Run the standalone LED check first. Confirm exact board assignment, wiring, pin directions and serial device. Then load the verified external-link image. On the Pi keep the repository, the matching link bitstream and a fresh directory for logs. The following planning command opens no device.

```sh
python3 tools/endurance.py --groups 1
```

Only on the verified, programmed Pi/Arty connection, set BOARD to the assigned node and PORT to its confirmed UART path. For example, use /dev/ttyUSB1 only if it is the mapped device.

```sh
mkdir -p build/board
python3 tools/endurance.py --board "${BOARD:?set assigned node}" --pi-uart "${PORT:?set confirmed port}" \
  --bitstream build/arty_link/omega-arty-link.bit --groups 1 --bauds 115200 \
  --log build/board/first.jsonl
```

The runner checks the supplied file against [the link report](../reports/arty-link.json). It cannot read back which image the FPGA actually runs. Save the programmer output separately. One group sends the same eight bytes three times, first clean, then with sampled return bit 19 inverted, then clean again. Each burst re-arms and reloads. A successful group contains three burst transactions and 24 payload bytes. A failed exchange stops the run. Preserve the log and use a new filename on retry.

After the single-rate check, vary `--bauds` and `--groups` to cycle rates between groups. These are requested host settings until independently measured. Archive UTC timestamps, bitstream and boot hashes, actual completed and failed counts, the node ID and a separate waveform or camera record when available. A Pi journal records what the host sent and the status it read. Only an independent JD capture can confirm the outbound waveform. The [runner tests](../reports/competition/host_check.log) use simulated I/O.
