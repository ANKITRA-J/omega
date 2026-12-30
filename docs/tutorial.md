# Write a four-bit protocol

**RTL simulation · 60 MHz nominal.** I want a sensor to reply `1010` on P0 when a requester raises P4. A pull-up holds P0 high. Engine 0 can pull it low or release it (`z`). This is an open-drain connection.

## 1. Define the message

Start with a 12-clock low and six clocks released. For each bit, pull low for seven clocks for a one or three for a zero, then release for four. End with a three-clock low and ten clocks released. The receiver knows to expect four bits.

Save these 15 lines as [firmware/tutorial.asm](../firmware/tutorial.asm), or use the included copy. The `@` duration includes the instruction's first clock. The wait times out after 1,024 unsuccessful samples.

```text
pin 0 z
wait 4 1 10
pin 0 low @12
pin 0 z @6
pin 0 low @7
pin 0 z @4
pin 0 low @3
pin 0 z @4
pin 0 low @7
pin 0 z @4
pin 0 low @3
pin 0 z @4
pin 0 low @3
pin 0 z @10
halt
```

## 2. Assemble and listen

Run from the repository root with Python 3.9+, Verilator 5.054+, Make and a C++20 compiler. The [assembler](../tools/omega.py) prints addresses `00` through `0e`. The [checker](../verification/tutorial.py) loads the program and P0 rule over simulated SPI, raises P4 and decodes the pin samples independently of the instruction listing. It also shortens a captured pulse by one clock to check that the decoder rejects it.

```sh
python3 tools/omega.py firmware/tutorial.asm
sh verification/bench/build.sh
python3 verification/tutorial.py --trace
```

Expect `bits=1010`, status `0x00000010` and 14 trace words. The checker reads the [trace SRAM](architecture.md#token-queues-and-trace) through SPI. Compare slots 1 and 2. The pin drove low for **12 clocks** but the recorder saw **14**. After release, the pull-up passes through two input registers. The delta column includes both clocks. Ignore engine and PC on ordinary level changes.

## 3. Trigger the guard

```sh
python3 verification/tutorial.py --veto --trace
```

This run replaces the release at address `07` with `pin 0 high @4` in memory. Driving high breaks the open-drain rule. After bits `10`, the guard releases P0 and raises IRQ. Status is `0x00020050`. Trace slot 6 freezes at `0x201c0110`, identifying cause 2, engine 0 and PC 7. Its low P0 sample precedes the release. The pin checker confirms that the forbidden high drive never appeared.

[ISA](architecture.md#execution) · [More programs](../firmware/) · [Agent assistance](../AI_USE.md)

*Replay, 2026-12-30.* I tested both cases against `898d7ce` (core `554737d`) with Python 3.9.6 and 3.11.18, Verilator 5.055 devel and Apple clang 21.0.0. My first checker missed the two-clock feedback delay in both runs. After correcting the trace prediction, 2/2 passed and both damaged pulses were rejected.
