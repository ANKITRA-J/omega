# Standalone Omega demonstration

The FPGA runs the four processors and the same burst image used by the ASIC pin tests. A small extra fixture supplies reset sequencing, the host SPI transactions, a UART stimulus and the readback comparison. The fixture and the FPGA RAM models are outside the ASIC.

## Simulate first

Run `make selftest` with Python 3 and Icarus Verilog. The generated ROM starts with ABORT, loads code and configuration, sends SEAL and RUN, and later reads status and both CRCs. The fixture drives a 0x55 training byte and eight contiguous 8N1 bytes with a 64-clock bit period. At a 25 MHz system clock this is 390,625 baud. The emitted SPI half-period is 32 clocks.

The SPI signal copies return through the core's UIO inputs. In fault mode a multiplexer flips the sampled copy of the 20th MOSI bit during its high clock phase. The output stream is unchanged. The simulation checks the stream, the expected corrupted checksum and recovery after reset. This is an internal digital loopback. It cannot reveal real board noise or pad faults.

## Build the board image

The optional target is a ULX3S v2.x or v3.0 with an ECP5-85F, CABGA381, speed grade 6. Check the part and board revision before using any image. The [reference pin table](https://github.com/emard/ulx3s/blob/master/doc/constraints/ulx3s_v20.lpf) supplies the clock, buttons and LED connections. This image targets only that configuration. It will not work on Shrike-FI.

Use a separate Python environment with Yosys on PATH. The local build used Yosys 0.71+post. Run from the repository root.

```sh
python -m pip install yowasp-nextpnr-ecp5==0.11.1.0.post826
make ulx3s
```

The target runs the testbench before synthesis. nextpnr checks a 25 MHz clock with seed 1 and ecppack writes `build/omega-ulx3s.bit`. The target has no programming or flash step. The [resource summary](../reports/ulx3s.json) records the digest of the locally built image. The deterministic test takes 55,945 fixture clocks after reset, about 2.24 ms at 25 MHz. The indicators remain latched.

| Action | LED0 done | LED1 pass | LED2 mismatch | LED3 error |
|---|---:|---:|---:|---:|
| Power up or release FIRE1 alone | 1 | 1 | 0 | 0 |
| Hold FIRE2, press and release FIRE1, then release FIRE2 after done | 1 | 0 | 1 | 0 |
| Press and release FIRE1 again without FIRE2 | 1 | 1 | 0 | 0 |

FIRE1 holds reset. FIRE2 selects the fault while reset is active. LED3 reports a bad response header, unexpected status, bad source CRC, unexpected transfer length, residual output enables or a core error. LED4 through LED7 mirror MOSI, clock, select and UART. Those signals are too fast to decode by eye. LED0 through LED3 are the result indicators.

The FPGA timing estimate describes this particular internal loopback and speed grade. It provides no ASIC timing guarantee or measurement on physical hardware.
