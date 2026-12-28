## How it works

Omega runs four independent 16-bit instruction streams. Each engine has 256 words of SRAM. The four queues carry bytes, timing intervals and flags. A 512-word circular trace buffer can freeze on a fault. Pin checks enforce ownership, open-drain drive restrictions and optional timing limits. Only the eight bidirectional pads can release an external wire.

## How to test

Select the project. Hold host CS high, SCLK and abort low. Hold reset low for at least five rising clock edges, release reset and allow six clocks. Run the following from the repository root.

```sh
python3 tools/demo.py uart
```

Send each printed line as a separate 48-bit SPI mode 0 transaction, most significant bit first. Allow at least three system clocks for each SCLK half-cycle, at least three clocks between asserting CS and the first rising edge, and at least eight idle clocks between frames. The image aborts any previous session, loads configuration and code, verifies the transmitted CRC and starts E0. P0 transmits 0xA6, 8N1, least significant bit first, with 521 system clocks per bit. This corresponds to about 115200 baud at the 60 MHz design target. P0 releases after the stop bit.

For the adaptive bridge, use `python3 tools/demo.py bridge`. Idle P4 high, then send 0x55 and one payload byte at the same UART rate. Watch P3 select the target, P1 clock and P0 transmit the byte most significant bit first. Wait until P3 returns high before sending the next pair. P5 toggles independently. A new session requires abort or reset. Output 1 signals a fault or trace freeze.

For an eight-byte transfer, run `python3 tools/demo.py burst` and load the printed frames the same way. Pull P3 high. Idle P4 high during loading. Send 0x55 followed by 00 FF 55 AA 81 01 FD 73 at 64 system clocks per bit, 8N1. Watch eight SPI transactions on P3, P1 and P0. After the last transfer, issue READ index 7 for E2, READ index 7 for E3, then NOP. The low 32 bits returned on the last two transactions should both equal D1F173D7. E3 samples P0, P1 and P3 through the pad input path. Do not drive those wires from a second device.

## External hardware

Use a clock source and SPI host for the loader. A digital logic analyzer can observe the protocol pins. Open-drain experiments need external pull-ups. Disconnect devices that could drive a pin before changing ownership. The simulation tests run without external hardware.

## Validation scope

The 60 MHz result is extracted ASIC timing. The [Arty experiments](arty.md) used a 25 MHz FPGA core. The Pi supplied physical host SPI and UART traffic. A separate wrapper ran the concurrent I²C and SPI peers inside the FPGA. The board link prepends a wake byte to the training byte described above. See the [hardware records](../reports/board/README.md) for 1,309 valid bursts, 27 expected rejections and 12 concurrent cases.

The separate [Blind-30 simulation](../reports/blind30/README.md) used synthetic tasks. The original sealed score was 15/30. The post-disclosure public-contract audit passed 30/30 on unchanged firmware and rejected 39 broken controls.
