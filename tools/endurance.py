"""Log framed traffic on an explicitly selected, already programmed Pi/Arty link."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from random import Random
from time import monotonic
from arty_link import open_link, validate, frames

ROOT=Path(__file__).resolve().parents[1]
BAUDS=(9600,19200,38400,57600,115200,230400,460800)


def run(exchange,log,groups,bauds,seed,metadata):
    if groups<1 or not bauds or any(b not in BAUDS for b in bauds):
        raise ValueError('Provide positive groups and supported rates')
    rng=Random(seed)
    def record(kind,**kw):
        stamp=datetime.now(timezone.utc).isoformat(timespec='milliseconds')
        print(json.dumps(dict(event=kind,utc=stamp,**kw)),file=log,flush=True)
    start=monotonic()
    record('start',groups=groups,bauds=bauds,seed=seed,**metadata)
    done=0
    for group in range(groups):
        data=rng.randbytes(8)
        baud=bauds[group%len(bauds)]
        for mode in ('clean','flip19','recovery'):
            inject=mode=='flip19'
            row=dict(group=group,mode=mode,data=data.hex(),baud=baud)
            try:
                reply=exchange(data,inject,baud)
                row.update(status=reply[0],source_crc=reply[1],readback_crc=reply[2])
                validate(data,inject,reply)
            except Exception as exc:
                record('failed',**row,completed_bursts=done,error=str(exc))
                raise
            record('pass',**row)
            done+=1
    record('complete',completed_bursts=done,bytes_transferred=8*done,
           seconds=round(monotonic()-start,3))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pi-uart',help='Actively drive GPIO, SPI and this UART')
    ap.add_argument('--groups',type=int,default=1,help='One clean/flip/recovery sequence per group')
    ap.add_argument('--bauds',nargs='+',type=int,choices=BAUDS,default=[115200])
    ap.add_argument('--seed',type=int,default=271828)
    ap.add_argument('--bitstream',type=Path)
    ap.add_argument('--board')
    ap.add_argument('--log',type=Path)
    args=ap.parse_args()
    if args.groups<1:
        ap.error('Use at least one group')
    if not args.pi_uart:
        print(f'PLAN ONLY, no hardware opened. {args.groups} groups, {3*args.groups} eight-byte bursts, rates {args.bauds}')
        return
    if not (args.log and args.bitstream and args.board):
        ap.error('Live runs also require --board, --bitstream and --log')
    digest=hashlib.sha256(args.bitstream.read_bytes()).hexdigest()
    if digest!=json.loads((ROOT/'reports/arty-link.json').read_text())['sha256']:
        ap.error('Expected the verified Arty external-link bitstream')
    stream=b''.join(w.to_bytes(6,'big') for w in frames())
    meta=dict(board=args.board,port=args.pi_uart,supplied_bitstream_sha256=digest,
              boot_stream_sha256=hashlib.sha256(stream).hexdigest())
    with args.log.open('x') as log, open_link(args.pi_uart) as exchange:
        run(exchange,log,args.groups,args.bauds,args.seed,meta)


if __name__=='__main__':
    main()
