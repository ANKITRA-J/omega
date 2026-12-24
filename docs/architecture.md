# Inside Interval

A bit on a wire has a value and a duration. A receiver also has to discover when the other end changed the wire. Interval treats these two kinds of time separately. An ordinary instruction says how many clocks to spend. A WAIT instruction measures how many clocks it actually spent looking for an input level.

## Follow one bit through the engine

```mermaid
flowchart TD
    host["8 host inputs"] --> sync["2 input stages + delayed request"]
    sync --> loader["6 nibbles per instruction"]
    loader --> code["64 × 24 program store"]
    sync --> regs["16 × 8 data registers"]
    code --> issue["Decode and issue"]
    issue --> pc["PC and counted loop"]
    pc --> code
    issue --> time["Delay and wait counters"]
    time -->|elapsed, timeout| pc
    regs --> tx["TX shifter"]
    tx --> out["Registered value and enable"]
    issue --> out
    out --> pins["P0 to P7"]
    pins --> sample["Two sampling flops per pin"]
    sample --> time
    sample -->|branch| pc
    sample --> rx["RX shifter"]
    rx --> regs
    time --> status["Fault, PC, timing and data readback"]
    pc --> status
    regs --> status
    status --> reply["8 host outputs"]
```

The top level synchronizes external signals and implements the host commands. The store assembles six nibbles into a word and appends it. The engine fetches a word combinationally and updates registers on a rising edge. No instruction uses a generated clock. The enable and value of each pin are registered separately. All of this logic is shared across every program.

The program counter (PC) is the index of the instruction being fetched. It advances on issue, even while the instruction's extra cycles are still counting down. It has seven bits so advancing past the last of 64 words produces 64, which raises a fault. Only six bits address memory. Reset sets the valid length to zero. It is safe to leave the memory bits themselves unreset because the PC must be below that length before an instruction can affect pins.

## Worked example 1 · UART data

At 50 MHz, a clock takes 20 ns. A 115200 baud bit should take 434.028 clocks. Rounding to 434 gives 8.680 µs and 115207.37 baud, about +0.0064% before oscillator error.

```text
load 0
count 8
pin 0 0 @434
bit: out 0 lsb pp @433
loop bit
pin 0 1 @434
halt
```

The complete example sets an idle level before this fragment. With byte 0xA6 in register 0, LOAD copies 10100110 into TX. The low start bit lasts 434 clocks. OUT takes the rightmost bit, a zero, drives it on P0 and shifts TX right. The next OUT sends a one. The eight values in time order are 0, 1, 1, 0, 0, 1, 0, 1.

OUT occupies 433 clocks including its issue edge. LOOP consumes one more clock whether it jumps or falls through. Both the next data bit and the stop bit therefore begin exactly 434 clocks after the preceding bit. Removing that one-clock allowance is a real error the regression detects.

## Worked example 2 · Measure a pulse

```text
wait 5 1 4096
wait 5 0 4096
late 31 long
```

Suppose the first synchronized high sample is at clock 100. The first WAIT succeeds at 100. The second starts at 101. If the first low sample arrives at 132, the high pulse lasted 32 clocks. The second wait saw 31 mismatches followed by a match. ELAPSED holds 31. LATE branches because 31 is at least 31. A 31-clock pulse instead records 30 and falls through.

In the example, P6 lights for a short pulse and P7 for a long one. A pulse still high on the last allowed sample leaves fault 4, its WAIT address and offset 4095. All eight output enables drop. This same mechanism handles I²C clock stretching. A missing clock is distinguishable from a remote device that merely needed more time.

WAIT observes a level. Arm it while the input is in its idle state to measure a complete pulse. A pulse already in progress measures only the remaining time. Asynchronous transitions are quantized by the clock. Two synchronizing flops reduce metastability risk but cannot guarantee capture of narrow pulses or exact analog timing.

## Instruction set, revision 1

A word has 24 bits. The top four bits select an operation. Usually bits 19 through 8 hold the duration minus one. Bits 7 through 0 are the operand. The optional suffix `@N` means **N clocks total**, from 1 through 4096, default 1. For instance `pin 0 1 @434` packs opcode 1, extra clocks 433 (hex 1B1) and operand 08 into **11B108**. The loader receives nibbles 1, 1, B, 1, 0, 8.

| Hex | Syntax | Result |
|---|---|---|
| 0 | `halt` | Stop, leave drive and enable unchanged, PC stays here. Whole word zero. |
| 1 | `pin P V` | P is 0–7. V is 0, 1 or z (release). Mode in bits 4–3, pin in bits 2–0. |
| 2 | `out P ORDER STYLE` | Output TX end bit, shift in zero. Bit 3 selects msb over lsb. Bit 4 selects od over pp. |
| 3 | `in P ORDER` | Sample synchronized pin into RX. For msb, shift left and insert at bit 0. For lsb, shift right and insert at bit 7. |
| 4 | `imm B` | Put literal byte B in TX. |
| 5 | `count N` | Set loop counter to 1–255. |
| 6 | `loop A` | Decrement counter. Jump to A if result is nonzero. Zero on entry faults. |
| 7 | `jmp A` | Jump unconditionally. |
| 8 | `if P V A` | Jump if sampled pin equals V, one clock. V in bit 9, P in bits 8–6 and A in bits 5–0. |
| 9 | `wait P V N` | Examine up to N consecutive samples. Store the zero-based offset of the match or final failed sample. V in bit 3, P in bits 2–0, N minus one in bits 19–8. |
| A | `load R` | Copy register R (0–15) to TX. |
| B | `save R` | Copy RX to register R. RX retains its contents. |
| C | `delay` | Spend the specified clocks without changing pins. |
| D | `bus B` | Set all eight output values together. Enables stay as they were. |
| E | `late T A` | Jump if ELAPSED ≥ T. One clock. T in bits 19–8, range 0–4095. |
| F | reserved | Fault. |

A is a six-bit word address or a label. Unused bits must be zero. HALT, IF, WAIT and LATE take no duration suffix. Labels are case-insensitive. Numbers use Python integer notation, including 0x and 0b. A hash begins a comment. The assembler checks syntax, ranges and branch addresses. It cannot prove termination or that every loop is initialized. An accidental infinite jump can be interrupted with CLEAR.

Push-pull (pp) drives both logic values. Open drain (od) drives zero or turns off the output driver for one. Use external pull-ups on both I²C lines. Open drain is an instruction choice. Keep BUS and push-pull highs off shared wires. Review every program before connecting a device.

## Host interface

Drive ui[7] low during reset. With ena high, hold rst_n low over at least two rising clock edges, then deassert and allow three clocks. The synchronous reset also runs on a deselected clock edge. Actual deselection loses power. Reload the program and data after reselection.

| Bus | Meaning |
|---|---|
| ui[7] | Request toggle |
| ui[6:4] | Command |
| ui[3:0] | Nibble, most significant first for code |
| uo[7] | Acknowledged toggle |
| uo[6] | Running |
| uo[5] | Fault latched |
| uo[4] | Incomplete word |
| uo[3:0] | Most recent READ result |
| uio[7:0] | Eight protocol pins, numbered P7 through P0 |

Set up the seven command bits before changing the request bit. Toggle request once per command. Hold the bus stable until the returned acknowledge matches the requested level. Allow readback to settle before sampling. The command passes through two input stages and the request through one additional stage. In synchronous simulation the acknowledgement changes on the fourth rising edge after setup. An asynchronous host should poll, with its own timeout. The host should also poll running and fault after START. An acknowledge means the request was seen, even for a write ignored while busy.

| Command | Operation |
|---|---|
| 0 | CLEAR or abort, release pins and erase logical length, register values and faults. The toggle handshake continues. |
| 1 | Append one nibble. The sixth commits a word. |
| 2 | Select a data register by index. |
| 3, 4 | Write selected low, then high nibble. |
| 5 | START at word zero. Clear transient state, retain data and pin outputs. |
| 6 | READ a selector, returning a nibble. |
| 7 | Reserved. Fault if idle and healthy. |

While running, only CLEAR, SELECT and READ take effect. A fault requires CLEAR or reset before a restart. Read multi-nibble values after halt or fault for a stable snapshot. READ selectors 0–1 give the selected byte, 2–3 the PC, 4 the fault code, 5–7 ELAPSED, 8–9 RX, 10–11 synchronized pins, 12–13 program length. Groups read low nibble first. Selectors 14 and 15 return zero.

Fault 1 means malformed load, overflow, reserved command or starting an empty/partial program. Fault 2 means the PC went outside the valid image. Fault 3 means a bad instruction or exhausted loop. Fault 4 is a WAIT timeout. Every fault stops execution and releases all protocol pins.

For a raw loader example after reset, send 80 (CLEAR), then 11, 91, 1B, 91, 10, 98 to append the word 11B108. All numbers here are hexadecimal bytes. Wait for acknowledgement after each. Continue loading the remaining words before START. The assembler's `--host` command emits this alternating request pattern for a full image.

## Worked example 3 · One receiver, two bit rates

The 40-word autobaud program listens to P2. Send 0x55 immediately followed by one data byte. In 8N1 the start bit is low, then the low bit of 0x55 is high. Those transitions expose exactly one bit interval. The first two WAITs measure it. At 50 MHz, 115200 baud produces an offset near 433 and 57600 baud near 867.

The four LATE instructions partition that measurement. An offset of 380–499 chooses the fast loop. An offset of 800–949 chooses the slow loop. Other offsets set P4. These are classifier thresholds, not guaranteed UART tolerances. Each path counts four more low/high pairs to get through the training byte's stop bit, then samples the following byte near each bit center. A valid byte goes to register 1. P6 reports the slower selection. Check both the fault bit and P4 before using the byte, since an error can leave an older value in the register.

The PC chooses a different instruction sequence in the same memory. There is no baud-rate divider register or UART opcode in the RTL. The example expects a clean training pattern and a prompt payload. It does not validate each training interval or track a continuously varying rate.
