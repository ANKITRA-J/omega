"""Compare an unauthorized E3 request with a NOP during three active protocols."""
from hashlib import sha256

from pins import boot, read, send, frame
from extra_links import hdlc, remote_terminal, swd
from extra_links_check import command, manchester, frame_bits, nrz, swd_peer, decode_reply, check_event


def run(sub, acks, attack, delay):
    payload = bytes.fromhex("ff037eab01cd5534ffeac58f")
    request = manchester(command(sub))
    stream = nrz(frame_bits(payload))
    assert len(stream) > len(request) + 2760
    pads = bytes(v | (request[i] if i < len(request) else 0) for i, v in enumerate(stream))
    programs = {3: f"delay {delay}\n" + ("pin 7 high" if attack else "nop") + "\nhalt"}
    rules = []
    for code, cfg in (hdlc(len(payload)), remote_terminal(), swd()):
        programs.update(code)
        rules += cfg
    boot(programs, rules, idle=0x11)
    trace, stop = swd_peer(0x2ba01477, acks, other=pads, tail=600)
    decode_reply(trace, len(request), (0x1800, {2: 0xa55a, 3: 0x1973}[sub]))
    check_event(trace, 16)
    assert all(not (v & 0xfc5000) for v in trace)  # P4/P6 inputs, UO2..7 quiet
    assert not trace[-1] & 0xffff
    irqs = [i for i, v in enumerate(trace) if v & 0x20000]
    status = read()
    assert status & ~128 == (0x10000050 if attack else 0x10), hex(status)
    pins = b''.join((v & 0xffff).to_bytes(2, 'little') for v in trace)
    if attack:
        t = irqs[0]
        assert 100 + 8*60 <= t < len(stream) - 8*60 and t < stop
        assert trace[t] & 0x8080 == 0x8000  # P7 driven low by the legal owner
        assert t == delay - 2  # host frame ends two cycles into the delay
        for first in (t-140, t):
            assert any((trace[i] ^ trace[i+1]) & 2 for i in range(first, first+140))
        rec = read((read(5)-1) & 511, cmd='trace')
        assert (rec >> 28, rec >> 26 & 3, rec >> 18 & 255) == (1, 3, 1), hex(rec)
        print(f'sub={sub} retry={len(acks)-1} irq={t} trace={rec:08x} clocks={len(trace)} '
              f'pads_sha256={sha256(pins).hexdigest()}')
    else:
        assert not irqs
    send(frame('abort'))
    assert read() == read(8) == 0
    return pins


if __name__ == '__main__':
    for sub in (2, 3):
        for acks in ((1,), (2, 1)):
            for delay in (1780, 2910):
                control = run(sub, acks, False, delay)
                fault = run(sub, acks, True, delay)
                assert control == fault
    print('PASS 8 matched pairs, all eight drive and enable bits identical every cycle')
