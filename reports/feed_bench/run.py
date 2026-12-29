"""Execute both firmware images through chip.cpp on frozen, unmodified RTL."""
import csv
from collections import Counter
import hashlib
import sys

from feed import quotes, firmware, ROOT
from peer import verify, stimulus, FRAME, LEAD

sys.path.insert(0,str(ROOT/"verification/bench"))
import pins

SEED, COUNT = 0x51a7, 5120
OUT = ROOT/"build/feed_bench"


def execute(fault,wire):
    programs, cfg = firmware(fault)
    pins.boot(programs,cfg)
    capture = pins.sample(wire)
    status = pins.read()
    trace = None
    if fault:
        trace = pins.read((pins.read(5)-1)&511,cmd="trace")
    print("fault" if fault else "control", hex(status),hex(trace or 0),flush=True)
    return capture,status,trace


def challenge_peer(wire, capture, rows):
    # Replay a short prefix with one deliberate fault at a time. None
    # of these synthetic errors is counted in the firmware statistics.
    good = next(r[5] for r in rows[:10] if r[5])
    extra = next(r[4]+300 for r in rows[:10] if not r[5])
    # Keep only 10 complete frames, with 600 more clocks to drain E2.
    end = LEAD+10*FRAME
    stimulus_prefix = wire[:end] + bytes(600)
    sample = capture[:end+600]
    verify(stimulus_prefix,sample)
    for name in ("unsolicited", "missing", "payload", "glitch"):
        edited = sample.copy()
        if name=="unsolicited":
            edited[extra:extra+80] = sample[good:good+80]
        if name=="missing":
            for i in range(good,good+80):
                edited[i] &= ~0x800
        if name in ("payload","glitch"):
            for i in range(good,good+(5 if name=="payload" else 1)):
                edited[i] ^= 8
        try:
            verify(stimulus_prefix,edited)
        except AssertionError:
            continue
        raise RuntimeError("peer accepted "+name)


def main():
    if not __debug__:
        raise RuntimeError("Run without -O")
    wire = stimulus(list(quotes(SEED,COUNT)))
    OUT.mkdir(parents=True,exist_ok=True)
    control,ok,_ = execute(False,wire)
    fault,bad,trace = execute(True,wire)
    assert ok==0x97 and bad==0x100000d7
    irq = next(i for i,x in enumerate(fault) if x & 0x20000)
    print("first IRQ",irq,hex(fault[irq]),"trace",hex(trace),flush=True)
    assert irq>LEAD+(COUNT//2)*FRAME and fault[irq]&0x808 == 0x808
    assert trace == 0x1c1002ea  # cause 1, E3, PC 4, elapsed 2, pads 0xea
    assert len(control)==len(fault)==len(wire)
    for i,(a,b) in enumerate(zip(control,fault)):
        # Identical drive, output enable and external stimulus imply
        # identical resolved pads. Only the dedicated fault pin may differ.
        assert a>>17==0 and (a^b)==(int(i>=irq)<<17), ("divergence",i,a,b)
    groups, rows = verify(wire,control)
    groups2, rows2 = verify(wire,fault)
    assert groups==groups2 and rows==rows2 and len(rows)==COUNT
    assert len(groups)==10 and set(groups.values())=={COUNT//10}
    assert any(r[5] and r[5]<=irq<r[5]+80 for r in rows)
    latencies = sorted(r[-1] for r in rows if r[-1] is not None)
    assert len(latencies)==1024
    assert all(r[5]-r[3]==r[7]+55*48 for r in rows if r[5])
    challenge_peer(wire,control,rows)
    dist = Counter(latencies)
    for name, data in [
        ("quotes.csv", [["slot","frame_hex","class","first_strobe","last_strobe","reply_start","reply_hex","latency_clocks"],*rows]),
        ("latency.csv", [["latency_clocks","latency_ns","responses"]]+[[d,f"{d*1000/60:.3f}",n] for d,n in sorted(dist.items())])]:
        with (OUT/name).open("w", newline="") as f:
            csv.writer(f,lineterminator="\n").writerows(data)
    programs,cfg=firmware(False)
    with (OUT/"summary.log").open("w") as f:
        def log(*args):
            print(*args,file=f)
            print(*args)
        log("E3 RTL simulation | 60 MHz nominal | seed",hex(SEED))
        log("quotes",COUNT,"cycles compared",len(wire),"stimulus SHA-256",hashlib.sha256(wire).hexdigest())
        log("words",*(len(pins.assemble(p)) for p in programs.values()))
        for name in sorted(groups):
            log(name,groups[name])
        log("matched responses",len(latencies),"false 0 dropped 0 wrong 0")
        log("control",hex(ok),"veto",hex(bad),"IRQ",irq,"trace",hex(trace))
        log("drive/enable differences 0, latency delta 0 clocks, UO1 only difference")
        for label,offset in (("last strobe to first reply bit",0),("first strobe to first reply bit",55*48)):
            log(label)
            for name,k in [("min",0),("p50",500),("p99",990),("p99.9",999),("max",1000),("jitter",-1)]:
                d = (latencies[-1]-latencies[0] if k<0 else
                     latencies[max(0,(len(latencies)*k+999)//1000-1)]+offset)
                log(name,d,"clocks",f"{d*1000/60:.3f} ns")
        log("peer rejected 4/4 controls (extra, missing, payload, glitch)")
        log("PASS")
    from plot import plot
    plot(OUT)


if __name__=="__main__":
    main()
