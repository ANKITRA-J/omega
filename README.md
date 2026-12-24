# Interval · programmable I/O for Tiny Tapeout

**One engine, thirteen programs.** Load an eight-word program to transmit a UART byte. Replace the contents of the same memory to read an I²C target, exchange a byte over SPI or measure a pulse. No hardware mode selects a protocol.

The defining pair of instructions is **WAIT + LATE**. WAIT records how many samples missed before a level matched. LATE lets the program branch on that measurement. In [autobaud.asm](programs/autobaud.asm), the first bit of a 0x55 training byte tells the receiver which timing loop to run. The same image receives a following byte at 57600 or 115200 baud. In I²C, WAIT instead keeps the engine from sampling data while a target holds the clock low. A timeout releases the bus and preserves the failing instruction address.

## First experiment

On the configured Mac, run [Verify-Interval.command](Verify-Interval.command) to repeat the simulations, negative controls and formal checks. The launcher also runs the local packaged netlist when the IHP models are available. It installs nothing.

For a fresh checkout, use Python 3.11, Icarus Verilog and make. No hardware is needed.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r test/requirements.txt
python tools/asm.py programs/uart.asm --host --data 0xa6
make test
make mutations
```

The assembler prints one host byte per line. The simulation performs the handshakes for you. To read the program, start with [one bit through the engine](docs/architecture.md). For the physical flow, see [reproduction instructions](docs/build.md). The negative tests deliberately produce three failed assertions in temporary copies and check the reasons.

![UART, SPI and I²C samples from simulation](docs/waveforms.svg)

## Example programs

| Program | Words | Host contract at 50 MHz |
|---|---:|---|
| [UART TX](programs/uart.asm) | 8 | Register 0 to P0, 115200 baud 8N1 |
| [UART pair](programs/uart_pair.asm) | 14 | Registers 0 and 1 to P0, one stop bit between frames |
| [UART RX](programs/uart_rx.asm) | 13 | P2 to register 1, P4 flags a framing error |
| [Two-rate UART](programs/autobaud.asm) | 40 | Send 0x55 then a byte on P2. Read register 1. P6 indicates 57600, P4 indicates rejection. |
| [SPI 0](programs/spi0.asm) · [1](programs/spi1.asm) · [2](programs/spi2.asm) · [3](programs/spi3.asm) | 13 each | Controller, full duplex, 1.5625 MHz, MSB first. Register 0 out, register 1 in. |
| I²C [100 read](programs/i2c_100_read.asm) · [write](programs/i2c_100_write.asm) · [400 read](programs/i2c_400_read.asm) · [write](programs/i2c_400_write.asm) | 43 each | Nominal kHz. Register 0 holds address shifted left with R/W in bit 0. Register 1 holds write data, register 2 address NACK, register 3 read data or data NACK. |
| [Pulse classifier](programs/pulse.asm) | 9 | P5 high for fewer than 32 clocks selects P6, otherwise P7. Read measured offset through the host. |

For an I²C read of address 0x52, use register 0 = 0xA5. Use 0xA4 for a write. Choose the corresponding program. Always check fault and address NACK before interpreting register 3. P0 and P1 are SDA and SCL and need pull-ups. For SPI, P0–P3 are MOSI, SCK, MISO and active-low select. All the pin assignments come from software.

## Evidence

The footprint is the 8×4 IHP CMOS5L template. The core uses 64 writable 24-bit instructions, 16 byte registers and one execution thread. It runs one program at a time. Examples perform bounded transactions. No continuous host FIFO, arbitration, USB or Ethernet is claimed.

- [Architecture, encoding and host interface](docs/architecture.md)
- [Design alternatives and decision log](docs/plan.md)
- [Verification results and AI disclosure](docs/verification.md)
- [Physical measurements](reports/README.md) and [entry checklist](docs/checklist.md)
- [Tiny Tapeout datasheet](docs/info.md)

Nine pin-level tests passed on RTL, the synthesized netlist and the routed netlist. With a 20 ns clock, post-route worst slack is +6.1662 ns setup and +0.1065 ns hold across the three analyzed corners. The local TT GDS flow completed and [precheck passed 10/10](reports/precheck.md). One clock-buffer fanout marker remains detailed in the [physical report](reports/README.md). These are local EDA results. Silicon performance remains unmeasured.

![KLayout render of the routed 8 by 4 layout](docs/layout.png)

Apache-2.0. Based on the [Tiny Tapeout IHP template](https://github.com/TinyTapeout/ttihp-verilog-template). See [NOTICE](NOTICE) for provenance. Developed with substantial OpenAI Codex assistance.
