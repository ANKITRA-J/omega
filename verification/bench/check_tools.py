"""Software-side negative controls, resource limits and reproducible host images."""
from pins import ROOT, assemble, image
from stream import burst
from multibus import workload
from patterns import can_base
from wire import compile_lanes, Schedule
from waveform import render
from xml.etree import ElementTree


def rejected(callback):
    try:
        callback()
    except ValueError:
        return
    raise AssertionError('Expected rejection')


if __name__=='__main__':
    line=Schedule({2:'od'})
    line.hold(2,1,1)
    rejected(lambda:line.hold(0,1,20))
    rejected(lambda:line.hold(2,0,0))
    rejected(lambda:compile_lanes({0:line,2:line}))
    rejected(lambda:compile_lanes({4:line}))
    rejected(lambda:burst(257))
    rejected(lambda:burst(0))
    rejected(lambda:can_base(1,b'X'*9))
    too_long=Schedule({0:'pp'})
    for i in range(256):
        too_long.hold(0,i%2,1)
    rejected(too_long.assembly)
    print('PASS pin, deadline, duplicate owner, lane, burst, payload and memory bounds')
    for name,(programs,cfg) in [('normal',workload(False)),('veto',workload(True)),('256B',burst(256))]:
        stream=image(programs,cfg)
        print(name,'words',[len(assemble(programs[k])) for k in range(4)],'host frames',len(stream))
    io=ROOT/'build/competition'
    svg=render(io/'concurrent.csv')
    ElementTree.fromstring(svg)
    (io/'concurrent.svg').write_text(svg)
    print('PASS SVG generated from measured pin activity')
