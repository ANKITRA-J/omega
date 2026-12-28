# Guard edge and independent-destination proofs

Run `sh formal/bounds/run.sh` from the repository root with Yosys, yosys-smtbmc, Z3 and Python. The [recorded transcript](results.txt) gives the tool versions. SMT files and reachable waveform witnesses go to `build/bounds/`. This proof operates on the original [guard](../../src/guard.v) and [fabric](../../src/fabric.v). All additional logic belongs to the verification harness.

## Exact local bound

A request stable before edge n produces a combinational veto on that cycle for a denied selector, disallowed owner, open-drain high or policy abort. Independently of how a veto was produced, every selector belonging to the vetoed lane has registered drive and output enable zero immediately **after edge n**. In sampled-state notation a veto in state t implies release in state t+1. There is no further enabled cycle after the deciding edge.

[edge.sv](edge.sv) proves the bound by induction with symbolic fixed rules and arbitrary inputs. It also requires six distinct reachable cause witnesses. For each, output 0 starts enabled, owner 0 has no separate release request, and output 1 of owner 1 stays enabled. Output 0 changes to released. Thus zero state transitions cannot suffice in general. This is a one-edge bound from a guard decision. It excludes input synchronization, instruction fetch, delayed policy predicates, the time to a low-duration threshold, IRQ delivery and electrical settling. The board's IRQ count of 82 has a different origin.

## Conditional non-interference

The [existing guard relation](../temporal.sv) compares two executions with the same static ownership rules. One arbitrary lane receives identical requests, actions, targets, abort and release inputs. Other lanes can differ. Induction preserves equality of that lane's owned pads, duration counters, veto and cause. A cover witness requires observable divergence elsewhere.

[fabric.py](fabric.py) runs four two-copy proofs on the flattened fabric transition function. For each destination, project source traffic onto requests routed there. The copies agree on the resulting requester set, the offered words of those requesters and that destination's pop. All other traffic may vary. Reset establishes equal pointers, occupancy and rotation priority. The induction relation compares only occupied slots, leaving stale memory arbitrary. Each step checks equal destination grants, source grants for requests to this destination, fill, validity, valid head data and the next relation. The result is zero divergence for any number of steps under the stated premises.

Each base and step query checks satisfiability before asking whether its guarantee can fail. Two extra SAT checks allow activity to differ elsewhere while the protected destination grants, then demonstrate that dropping the equal-traffic premise admits divergence. The result is intentionally local. Sharing a queue, changing a shared policy predicate or waiting on a failed producer can affect another engine. There is no unconditional delivery-time bound if a destination stays full.
