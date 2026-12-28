"""Score a fixed firmware image against a committed set of digital pin vectors.

Load JSON data only. The reviewer controls this runner, the compiled RTL and
the test vectors. Digest comparison alone cannot attest who knew the cases.
"""
import argparse
import hashlib
import json
from pathlib import Path
from pins import assemble, boot, image, read, sample, ROOT

PRACTICE=ROOT/'verification/practice'


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def load_file(path,expected):
    blob=path.read_bytes()
    if digest(blob)!=expected:
        raise ValueError(f'Uncommitted input {path.name}')
    return json.loads(blob)


def vector(code,cfg,case):
    inputs=case['inputs']
    if (not inputs or any(type(n)!=int or type(v)!=int or not 0<n<=2000000 or
                          not 0<=v<256 for n,v in inputs) or sum(n for n,v in inputs)>2000000):
        raise ValueError('Invalid duration or external level')
    stim=b''.join(bytes([v])*n for n,v in inputs)
    edges=case['edges']
    for lo,hi,oe,value in edges:
        if not (all(type(n)==int for n in (lo,hi,oe,value)) and
                0<=lo<=hi<len(stim) and 0<=oe<256 and 0<=value<256 and value&~oe==0):
            raise ValueError('Invalid expectation')
    boot(code,cfg,stim[0])
    samples=sample(stim)
    last=(0,0)
    i=0
    for t,word in enumerate(samples):
        if word&0xfe0000:
            return f'unexpected IRQ or dedicated output at {t}'
        oe=word>>8&255
        current=(oe,word&oe)
        if current!=last:
            if i==len(edges):
                return f'extra output edge at {t}'
            lo,hi,mask,value=edges[i]
            if not lo<=t<=hi or current!=(mask,value):
                return f'wrong edge {i} at {t}, got {current}'
            i+=1
            last=current
    if i!=len(edges) or last!=(0,0):
        return 'missing edge or output left enabled'
    status=read()
    if status&~128!=16:
        return f'unexpected final status {status:08x}'
    return 'pass'


def score(spec,tests):
    if not spec.get('id') or spec['id']!=tests.get('id'):
        raise ValueError('Mismatched challenge ID')
    codes=spec['programs']
    if not codes or not set(codes).issubset({'0','1','2','3'}):
        raise ValueError('Provide one or more engines')
    code={int(key):src for key,src in codes.items()}
    cfg=spec['configuration']
    words=image(code,cfg)
    cases=tests['cases']
    if not cases or len({c['name'] for c in cases})!=len(cases):
        raise ValueError('Missing or duplicate cases')
    results={c['name']:vector(code,cfg,c) for c in cases}
    return {'id':spec['id'], 'words':{k:len(assemble(v)) for k,v in code.items()},
            'boot_sha256':digest(b''.join(x.to_bytes(6,'big') for x in words)),
            'results':results, 'passed':all(v=='pass' for v in results.values())}


def practice():
    spec=json.loads((PRACTICE/'reply.json').read_bytes())
    vectors=json.loads((PRACTICE/'vectors.json').read_bytes())
    result=score(spec,vectors)
    assert result['passed']
    print(json.dumps(result))
    for old,new in [('after 80','after 81'),('@9','@8'),('pin 2 low','pin 2 high')]:
        changed={'0':spec['programs']['0'].replace(old,new)}
        assert not score(dict(spec,programs=changed),vectors)['passed']
    try:
        load_file(PRACTICE/'reply.json','0'*64)
    except ValueError:
        pass
    else:
        raise AssertionError('Modified file accepted')
    print('PASS practice only: five examples, three broken programs and one digest mismatch rejected')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--practice',action='store_true')
    parser.add_argument('--firmware',type=Path)
    parser.add_argument('--vectors',type=Path)
    parser.add_argument('--firmware-sha256')
    parser.add_argument('--vectors-sha256')
    parser.add_argument('--output',type=Path)
    a=parser.parse_args()
    actual=(a.firmware,a.vectors,a.firmware_sha256,a.vectors_sha256,a.output)
    if a.practice and not any(actual):
        practice()
    elif all(actual) and not a.practice:
        # Refuse to overwrite an earlier scored attempt.
        with a.output.open('x') as f:
            result={'firmware_sha256':a.firmware_sha256,'vectors_sha256':a.vectors_sha256}
            try:
                result.update(score(load_file(a.firmware,a.firmware_sha256),
                                    load_file(a.vectors,a.vectors_sha256)))
            except Exception as exc:
                result.update(passed=False,error=str(exc))
            json.dump(result,f,indent=2)
            print(json.dumps(result))
            if not result['passed']:
                raise SystemExit(1)
    else:
        parser.error('Use --practice alone or supply both files, their committed hashes and a fresh output')
