"""Module-level equivalence, including all reset outputs. Guard rules are static."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import sys

from campaign import ROOT, make_edit
from equivalence import sat
from modules import candidates

# Add observations, never drivers. Each signature describes the exact state
# that can affect observations now or on a later transaction.
HOST = """
    // A new CS assertion reloads the full transmit word, count and CRC.
    // Counts >48 remain oversized until the next transaction.
    wire [5:0] oversize = count>48 ? 49 : count;
    assign signature={old_cs, valid, bad, packet, digest, miso,
                      old_cs ? 87'b0 : {tx, oversize, crc, old_sck}};
"""
CODEC = """
    // Pulse counters and the tail level become live only on a two-phase launch.
    assign signature={crc,busy,fault,emit,dest,action,decoded,stuffer,nrzi,prev,ones,
                      busy ? {left,tail,second} : 17'b0};
"""
GUARD = """
    wire [223:0] saved;
    wire [13:0] safe;
    genvar k;
    generate for(k=0;k<14;k=k+1) begin: observe
        assign saved[k*16+:16]={low_ticks[k],stable[k]};
        assign safe[k]=rules[k*24+2+:2]!=3 ||
                       (!oe[k] && !drive[k] && low_ticks[k]==0);
    end endgenerate
    assign invariant=&safe;
    assign signature={saved, drive, oe, veto, causes};
"""

# (input declarations, output widths, extra observations)
INFO = {
    'host': ({1:'cs_n sck mosi',32:'reply'},
             {1:'miso valid bad',48:'packet',32:'digest'}, HOST),
    'codec': ({1:'kill issue bit_in sample',3:'command limit',4:'pin',32:'poly seed shape'},
              {32:'crc',1:'busy fault emit decoded stuffer',4:'dest',2:'action'}, CODEC),
    'guard': ({336:'rules',4:'request release_lane policy_abort',16:'target',8:'action'},
              {14:'drive oe',4:'veto',16:'causes'}, GUARD),
}


def miter(module, gold, mutant):
    inputs, outputs, observe = INFO[module]
    text = []
    names = ['clk','reset']
    decl = ['(* anyseq *) reg reset;']
    for width, group in inputs.items():
        # The documented guard interface has static rule words across execution.
        tag = 'anyconst' if group=='rules' else 'anyseq'
        decl.append(f'(* {tag} *) reg [{width-1}:0] {group.replace(" ",",")};')
        names += group.split()
    ports = ','.join(f'.{n}({n})' for n in names)
    for side, source in [('a',gold),('b',mutant)]:
        unit, rest = source.split('endmodule',1)
        if module!='guard' and rest.strip():
            raise ValueError('Unexpected additional module')
        # The only guard survivor is in omega_guard. omega_policy is separate.
        unit = unit.replace('module omega_'+module+'(',f'module unit_{side}(')
        unit = unit.replace(');',',output wire [319:0] signature,output wire invariant);',1)
        text.append(unit+observe+('' if module=='guard' else 'assign invariant=1;')+'endmodule')
        for width,group in outputs.items():
            for n in group.split():
                if n not in observe:
                    raise ValueError(f'Missing output {n}')
        decl.append(f'wire [319:0] {side}; wire safe_{side};')
        decl.append(f'unit_{side} u_{side}({ports},.signature({side}),.invariant(safe_{side}));')
    text.extend(['module compare(input wire clk);', *decl, '''
    wire relation = a==b && safe_a && safe_b;
    reg past=0;
    (* anyconst *) reg base;
    always @(posedge clk) past<=1;
    always @* begin
        if(!past) begin
            if(base) assume(reset);
            else assume(relation);
        end else assert(relation);
    end
endmodule'''])
    return '\n'.join(text)


def prove(job):
    module, row, original, variant, negative = job
    sat(miter(module,original,variant),row,negative)
    return row['sha256'], module, 'PASS'


if __name__=='__main__':
    folder = Path(sys.argv[1])
    results = []
    for module in ('host','codec','guard'):
        original = (ROOT/'src'/f'{module}.v').read_text()
        with (folder/f'{module}.csv').open() as f:
            data = {r['sha256']:r for r in csv.DictReader(f)}
        jobs = []
        negative = None
        for site in candidates(module,original):
            row, variant = make_edit(module,original,site)
            result = data.pop(row['sha256'])
            if result['status']=='survived':
                jobs.append((module,row,original,variant,False))
            elif negative is None and result['status']=='killed':
                negative = (module,row,original,variant,True)
        if data or not jobs or negative is None:
            raise ValueError('Incomplete input or missing negative control')
        prove(negative)
        with ThreadPoolExecutor(3) as pool:
            results.extend(pool.map(prove,jobs))
        print(module, 'PASS',len(jobs),'inductive equivalences')
    with (folder/'module-equivalence.csv').open('x') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['sha256','relation','result'])
        writer.writerows(results)
