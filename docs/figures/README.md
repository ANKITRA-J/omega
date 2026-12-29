# Recorded 60 MHz Arty transactions

Run `python3 docs/figures/pi3.py --check` at the root. Omit the flag to regenerate. The script checks each JSONL digest against the [board archive](../../reports/board_60mhz/evidence.sha256), verifies selected numerical invariants and compares the output bytes. It only needs the standard library. The [six bitstream hashes](../../reports/board_60mhz/bitstreams.sha256) identify the external images. The [runner inputs](../../reports/board_60mhz/inputs/) are archived separately from the recorded transactions.

![CAN sender, ACK and copper loopback](can.svg)

The receiver asserts ACK four clocks into the nominal slot and holds it for 120 clocks. Lines join one sample per cell. DEL denotes a delimiter. A single-ended signal returns through the HAT.

![USB NRZI cells and measured turnaround counts](usb.svg)

The Pi received packed cell states from a digital host peer. Each row has its own origin at the first response cell. The decoder checks stuffing, PID and DATA residue.

![ARP and Ethernet byte ranges](arp.svg)

The byte map is the first netA exchange. The packet fields are identical in the two clock campaigns. The reported bit rates rely on the corresponding clock builds.

![UART boundary](uart.svg)

The rate axis shows requests. Divisor rounding alone does not explain the observed transition. The [Linux high-speed FTDI driver](https://github.com/torvalds/linux/blob/master/drivers/usb/serial/ftdi_sio.c) uses a 120 MHz base with tenfold sampling and eighth-step divisors. Under that model 1.260 and 1.275 Mbaud map to approximately 1.263 and 1.280 Mbaud. Neither value is below 1.25 Mbaud. Driver version, sample rounding and wire rate must be measured before assigning a cause.

![IRQ counter and overlap flags](veto.svg)

The timer starts with I²C activity. The peer records overlap flags at IRQ and a maximum SCL gap, without timestamps for the individual SPI edges or the offending instruction. These observations cannot determine request-to-veto latency.
