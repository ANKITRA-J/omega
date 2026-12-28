"""Two-run induction over the flattened omega_fabric transition function."""
from pathlib import Path
from subprocess import run

DIR = Path("build/bounds")
RTL = (DIR / "fabric.smt2").read_text()


def net(s, name):
    return f"(|omega_fabric_n {name}| {s})"


def part(s, name, i, bits=1):
    return f"((_ extract {(i+1)*bits-1} {i*bits}) {net(s,name)})"


def dest(s, d, name):
    return net(s, f"dest[{d}].fifo.{name}")


def equal(a, b):
    return f"(= {a} {b})"


def both(terms):
    return "(and " + " ".join(terms) + ")"


def related(d, a, b):
    """Counters agree and only occupied memory words must agree."""
    rd,used = dest(a,d,"rd"),dest(a,d,"used")
    relation = [equal(dest(a,d,k), dest(b,d,k)) for k in ("first","rd","wr","used")]
    relation += [f"(bvule {used} #b100)",
                 equal(dest(a,d,"wr"),f"(bvadd {rd} ((_ extract 1 0) {used}))")]
    for i in range(4):
        distance = f"((_ zero_extend 1) (bvsub (_ bv{i} 2) {rd}))"
        same = equal(dest(a,d,f"mem[{i}]"),dest(b,d,f"mem[{i}]"))
        relation.append(f"(=> (bvult {distance} {used}) {same})")
    return both(relation)


def service(d):
    conditions = [equal(part("a","pop",d),part("b","pop",d))]
    observations = [equal(dest("a",d,"grants"),dest("b",d,"grants")),
                    equal(part("a","fill",d,3),part("b","fill",d,3)),
                    equal(part("a","valid",d),part("b","valid",d))]
    valid = equal(part("a","valid",d),"#b1")
    head = equal(part("a","heads",d,32),part("b","heads",d,32))
    observations.append(f"(=> {valid} {head})")
    for i in range(4):
        def routed(s):
            return both([equal(part(s,"push",i),"#b1"),
                         equal(part(s,"destinations",i,2),f"(_ bv{d} 2)")])
        hit = routed("a")
        word = equal(part("a","words",i,32),part("b","words",i,32))
        grant = equal(part("a","granted",i),part("b","granted",i))
        conditions += [equal(hit,routed("b")),f"(=> {hit} {word})"]
        observations.append(f"(=> {hit} {grant})")
    return both(conditions),both(observations)


def prove(d):
    lines = [RTL] + [f"(declare-const {s} |omega_fabric_s|)" for s in "abxy"]
    for old,new in (("a","x"),("b","y")):
        lines.append(f"(assert (|omega_fabric_t| {old} {new}))")
    expected = []

    def query(facts, claim=None):
        lines.append("(push 1)")
        lines.extend(f"(assert {f})" for f in facts)
        lines.append("(check-sat)")
        expected.append("sat")
        if claim is not None:
            lines.extend([f"(assert (not {claim}))","(check-sat)"])
            expected.append("unsat")
        lines.append("(pop 1)")

    reset = [net(s,"reset") for s in "ab"]
    query(reset,related(d,"x","y"))
    inputs,outputs = service(d)
    step = [f"(not {r})" for r in reset]+[related(d,"a","b"),inputs]
    query(step,both([outputs,related(d,"x","y")]))
    # A different push can change a different queue while serving d.
    q=(d+1)%4
    query(step+[f"(distinct {dest('a',q,'grants')} {dest('b',q,'grants')})",
                f"(distinct {dest('a',d,'grants')} #b0000)"])
    # Remove the equal-request premise. The solver should find a difference.
    query(step[:-1]+[f"(not {outputs})"])
    path=DIR/f"destination-{d}.smt2"
    path.write_text("\n".join(lines)+"\n")
    result=run(["z3","-smt2",str(path)],capture_output=True,text=True,timeout=120)
    if result.returncode or result.stdout.split()!=expected:
        raise RuntimeError(result.stdout[:1000]+result.stderr[:500])
    print(f"destination {d}: reset and step SAT/UNSAT, unrelated divergence SAT, "
          "relaxed-premise counterexample SAT")


if __name__ == "__main__":
    for i in range(4):
        prove(i)
