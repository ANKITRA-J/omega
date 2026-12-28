"""Prove residual engine equivalences by reset and inductive step, on the actual mutants."""
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from campaign import ROOT, engine_cases, mutations

# Couple the unreset pipeline and return array at power-up. All architectural
# outputs must agree at every post-reset observation, including inactive buses.
UNRESET = ['ir', 'cached'] + [f'returns[{i}]' for i in range(4)]
SHARED = [name for name in mutations.WIDTH if name not in ('sum', 'prime', 'ir', 'cached')]
SHARED += [f'regs[{i}]' for i in range(8)]
OUTPUTS = ('push pop dest token write_pin pin action codec_issue codec_cmd serial sample '
           'fetch pc running fault dt period dt_min dt_max rx tx flags kind margin').split()
MONITORS = ['unreset','common','phase','partial','pending','depth']
INPUTS = ('clk reset start pause step program_write program_addr length instr pins lower '
          'upper slew bias stop veto accepted available incoming has_codec codec_busy '
          'codec_emit codec_fault decoded stuffed crc').split()


def instrument(src, name):
    if src.count('margin);') != 1 or src.count('endmodule') != 1:
        raise ValueError('Unexpected engine interface')
    # Explicitly sized for the complete state. Padding in common is constant.
    decl = '''margin, output wire [63:0] unreset, output wire [511:0] common,
        output wire [1:0] phase, output wire [17:0] partial,
        output wire pending, output wire [2:0] depth);'''
    tail = f'''
    assign unreset={{{','.join(UNRESET)}}};
    assign common={{{','.join(SHARED)}}};
    assign phase=prime;
    assign partial=sum;
    assign pending=adjusting;
    assign depth=sp;
endmodule'''
    return src.replace('omega_engine(', name+'(').replace('margin);', decl).replace('endmodule', tail)


def miter(xor_prime):
    # Inputs are unconstrained at both time steps, including program data,
    # pause, stalls, codec feedback, reset, stop and the step permission.
    ports = {1: 'reset start pause step program_write stop accepted available has_codec '
                'codec_busy codec_emit codec_fault decoded stuffed',
             4: 'veto', 8: 'program_addr bias', 9: 'length', 16: 'instr pins lower upper slew',
             32: 'incoming crc'}
    declarations = [f'(* anyseq *) reg [{w-1}:0] {names.replace(" ",",")};'
                    for w,names in ports.items()]
    out_widths = dict(push=1,pop=1,dest=2,token=32,write_pin=1,pin=4,action=2,
                      codec_issue=1,codec_cmd=3,serial=1,sample=1,unreset=64,
                      common=512,phase=2,partial=18,pending=1,depth=3)
    devices = []
    for tag in ('a','b'):
        for name in OUTPUTS+MONITORS:
            w = out_widths[name] if name in out_widths else mutations.WIDTH[name]
            declarations.append(f'wire [{w-1}:0] {tag}_{name};')
        connections = [f'.{n}({n})' for n in INPUTS]
        connections += [f'.{n}({tag}_{n})' for n in OUTPUTS+MONITORS]
        devices.append(f'engine_{tag} {tag}({",".join(connections)});')
    outputs_equal = ' && '.join(f'a_{n}==b_{n}' for n in OUTPUTS)
    phase = '(a_phase==1 ? 3 : a_phase)' if xor_prime else 'a_phase'
    return f'''
module compare(input wire clk);
    {chr(10).join(declarations)}
    {chr(10).join(devices)}
    wire relation = a_common==b_common && a_unreset==b_unreset && a_depth<=4
        && a_phase<=2 && b_phase=={phase}
        && (!a_pending || a_partial==b_partial);
    reg past=0;
    (* anyconst *) reg base;
    always @(posedge clk) past<=1;
    always @* begin
        if (!past) begin
            if (base) assume(reset && a_unreset==b_unreset);
            else assume(relation);
        end else begin
            assert(relation);
            assert({outputs_equal});
        end
    end
endmodule
'''


def prove(case, negative=False):
    row, source = case
    special = row['signal']=='prime' and row['operator']=='^'
    if special and row['bit'] != 1:
        raise ValueError('Unexpected prime relation')
    design = (instrument(mutations.SOURCE, 'engine_a') +
              instrument(source, 'engine_b') + miter(special))
    sat(design,row,negative)
    return (row['sha256'], 'prime-recode' if special else 'shared-state', 'PASS')


def sat(design,row,negative):
    with TemporaryDirectory(prefix='omega-induction-') as tmp:
        d = Path(tmp)
        (d/'isa.vh').write_bytes((ROOT/'src/isa.vh').read_bytes())
        (d/'compare.sv').write_text(design)
        # First check that the reset and induction premises are separately satisfiable.
        script = '''read_verilog -sv -formal compare.sv
prep -top compare -flatten
memory_map
opt
async2sync
dffunmap
chformal -lower
sat -seq 2 -set-assumes -set base 1
sat -seq 2 -set-assumes -set base 0
sat -seq 2 -set-assumes -prove-asserts -verify
'''
        r = subprocess.run(['yosys','-p',script], cwd=d, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=90)
        hits = r.stdout.count('SAT solving finished - model found:')
        if negative:
            if not (r.returncode and hits==2 and 'proof did fail' in r.stdout):
                raise RuntimeError(f"Expected failing proof for {row}\n{r.stdout[-900:]}")
            print("Negative control rejected",row["signal"],row["bit"],row["sha256"])
            return
        if r.returncode or hits != 2 or 'no model found: SUCCESS' not in r.stdout:
            raise RuntimeError(f"{row['sha256']} premises={hits}\n{r.stdout[-1600:]}")


if __name__ == '__main__':
    path = Path(sys.argv[1])
    with (path/'engine.csv').open() as f:
        todo = {r['sha256'] for r in csv.DictReader(f) if r['status']=='survived'}
    cases = [pair for pair in engine_cases(path) if pair[0]['sha256'] in todo]
    if not todo or len(cases)!=len(todo):
        raise ValueError('Missing proof inputs')
    print('Engine miter. Satisfiable reset and arbitrary step. Relation and all outputs checked.')
    negatives = {('margin', 204, 14, '&'), ('age', 121, 0, '^')}
    for row, source in engine_cases(path):
        key = (row['signal'], row['line'], row['bit'], row['operator'])
        if key in negatives:
            prove((row, source), negative=True)
            negatives.remove(key)
    if negatives:
        raise ValueError('Missing negative controls')
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(prove,cases))
    with (path/'equivalence.csv').open('x') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['sha256','relation','result'])
        writer.writerows(results)
    print(f'PASS {len(results)} inductive equivalence checks')
