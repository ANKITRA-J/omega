"""Compile finite digital pin schedules into ordinary Omega assembly.

Times are integer clocks from the first pin write after a 16-cycle guard. This compiler
owns the loop counter. It has no waits on input levels or data-dependent
branches, and makes no timing claims for arbitrary user assembly.
"""
from dataclasses import dataclass
from collections import Counter
from omega import assemble, pin


@dataclass(frozen=True)
class PulseCode:
    zero: int
    one: int
    period: int

    def __post_init__(self):
        if not 0 < self.zero < self.one < self.period:
            raise ValueError('Expected two distinct widths inside one symbol period')

    @classmethod
    def learn(cls, edges):
        """Infer an exact two-width, constant-period pulse code from rise/fall pairs."""
        if len(edges)<3 or any(a>=b for a,b in edges):
            raise ValueError('Missing training edges')
        widths=sorted({b-a for a,b in edges})
        periods={c-a for (a,_),(c,_) in zip(edges,edges[1:])}
        if len(widths)!=2 or len(periods)!=1:
            raise ValueError('Ambiguous alphabet or varying period')
        return cls(*widths,periods.pop())

    def encode(self,bits):
        events=Schedule({0:'pp'})
        for b in bits:
            if b not in (0,1):
                raise ValueError('Expected bits')
            high=self.one if b else self.zero
            events.hold(0,1,high)
            events.hold(0,0,self.period-high)
        return events


class Schedule:
    def __init__(self,pins):
        self.pins=dict(pins)
        if any(p not in range(8) or m not in ('pp','od') for p,m in pins.items()):
            raise ValueError('Use bidirectional pads 0 through 7, pp or od')
        self.events=[]
        self.cycles=0

    def hold(self,p,value,duration):
        if p not in self.pins or type(duration)!=int or duration<1:
            raise ValueError('Undeclared pad or impossible deadline')
        if value not in (0,1):
            raise ValueError('Use binary levels')
        act='low' if value==0 else ('z' if self.pins[p]=='od' else 'high')
        self.events.append((p,act,duration))
        self.cycles+=duration

    def assembly(self):
        if not self.events:
            raise ValueError('No events')
        rows=['delay 16']  # host CS release guard before schedule time zero
        # Pay six issue/refill cycles for CALL plus RET to share long gaps.
        counts=Counter(n-64 for _,_,n in self.events if n>8256)
        shared={n:f'wait_{n}' for n,c in counts.items() if c>=2}
        for p,act,n in self.events:
            first=min(n,64)
            rows.append(f'pin {p} {act} @{first}')
            n-=first
            if n in shared:
                rows.append(f'call {shared[n]}')
            else:
                self._delay(rows,n)
        # HALT releases the following clock. A single-pad schedule can
        # explicitly release at the exact end of its last symbol.
        if len(self.pins)==1:
            rows.append(f'pin {next(iter(self.pins))} z')
        rows.append('halt')
        for n,name in shared.items():
            rows.append(f'{name}:')
            self._delay(rows,n-6)
            rows.append('ret')
        text='\n'.join(rows)+'\n'
        assemble(text)
        return text

    @staticmethod
    def _delay(rows,n):
        # COUNT costs one issue. Each taken LOOP costs three cycles,
        # the last LOOP costs one. Total = k*(4096+3)-1.
        while n>4*4096:
            k=min(255,(n+1)//4099)
            label=f'hold{len(rows)}'
            rows.extend((f'count {k}',f'{label}: delay 4096',f'loop {label}'))
            n-=k*4099-1
        while n:
            rows.append(f'delay {min(4096,n)}')
            n-=min(4096,n)


def compile_lanes(lanes):
    programs,config,owners={},{},{}
    for lane,schedule in lanes.items():
        if lane not in range(4):
            raise ValueError('Invalid engine')
        programs[lane]=schedule.assembly()
        for p,mode in schedule.pins.items():
            if p in owners:
                raise ValueError(f'P{p} claimed by both E{owners[p]} and E{lane}')
            owners[p]=lane
            config[p]=(0,p,pin(lane,mode))
    if not programs:
        raise ValueError('Empty image')
    return programs,list(config.values())
