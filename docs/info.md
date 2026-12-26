## How it works

Interval Omega runs four independent 16-bit instruction streams. Each engine has 256 words of SRAM. The four queues carry bytes, timing intervals and flags. A 512-word circular trace buffer can freeze on a fault. Pin checks enforce ownership, open-drain drive restrictions and optional timing limits. Only the eight bidirectional pads can release an external wire.

## How to test

Select the project. Hold host CS high, SCLK and abort low. Hold reset low for at least five rising clock edges, release reset and allow six clocks. Run the following from the repository root.

```sh
python3 tools/demo.py uart
```

Send each printed line as a separate 48-bit SPI mode 0 transaction, most significant bit first. Allow at least three system clocks for each SCLK half-cycle, at least three clocks between asserting CS and the first rising edge, and at least eight idle clocks between frames. The image aborts any previous session, loads configuration and code, verifies the transmitted CRC and starts E0. P0 transmits 0xA6, 8N1, least significant bit first, with 521 system clocks per bit. This corresponds to about 115200 baud at the 60 MHz design target. P0 releases after the stop bit.

For the adaptive bridge, use `python3 tools/demo.py bridge`. Idle P4 high, then send 0x55 and one payload byte at the same UART rate. Watch P3 select the target, P1 clock and P0 transmit the byte most significant bit first. Wait until P3 returns high before sending the next pair. P5 toggles independently. A new session requires abort or reset. Output 1 signals a fault or trace freeze.

## External hardware

Use a clock source and SPI host for the loader. A digital logic analyzer can observe the protocol pins. Open-drain experiments need external pull-ups. Disconnect devices that could drive a pin before changing ownership. The simulation tests run without external hardware.
