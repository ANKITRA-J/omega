## How it works

Interval is a field-programmable pin sequencer. One 64-word instruction store drives eight bidirectional pins. A program can set or release pins, send and sample individual bits, repeat a loop, wait for a level with a deadline, or branch on a measured interval. Every ordinary instruction has a 1 to 4096 clock duration. The default clock is 50 MHz.

The host controls the dedicated inputs. Bits 6 through 4 select a command and bits 3 through 0 carry a nibble. Set these bits up, toggle input 7, then hold everything until output 7 echoes the new bit. Output 6 means running, output 5 means fault, output 4 means an incomplete instruction. Outputs 3 through 0 hold the last read result.

## How to test

Start with request low. Select the project and assert active-low reset over at least two rising edges. Release reset and allow three clocks. Assemble the UART example with Python 3.

```sh
python3 tools/asm.py programs/uart.asm --host --data 0xa6
```

Send each printed byte to the dedicated inputs using the handshake. The stream clears old state, appends the program six nibbles per word, writes register zero, then starts execution. Look for 0xA6 at 115200 baud, 8N1, on bidirectional pin 0. Each bit lasts 434 clocks. On success, running goes low and the transmitter holds the idle level. Command 5 can run it again. Clear and reload after a fault. Reselecting the design requires a fresh reset and reload.

The repository includes a full instruction reference, pin-level tests, a receiver that distinguishes two baud rates, four SPI modes and single-byte I²C programs.

## External hardware

A digital host provides the clock, reset and command handshake. An oscilloscope or logic analyzer is optional. I²C uses external pull-ups on P0 (SDA) and P1 (SCL). SPI uses P0 (MOSI), P1 (SCK), P2 (MISO) and P3 (active-low select). UART uses P0 for transmit and P2 for receive. Use compatible 3.3 V logic at the demo board and a common ground. Disconnect devices that might drive a pin before loading a different pin assignment. Simulation needs no board.
