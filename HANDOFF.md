# Omega handoff for the next agent

Start here, then read the [full plan](COMPETITION.md), [measured results](reports/competition/README.md), [reproduction guide](docs/competition.md) and [release issues](BUGS.md). The plan has no deadline. Keep the work local until the owner asks to publish.

## Protect the working design

Work on `interval-omega` in `js-tp-omega`. Leave the sibling `js-tp` alone. Keep `src/`, `spec/`, configuration, physical archive and sign-off inputs frozen at `554737d548d1ce9f98073ccb86909ce1a8aa3d44`. The 60 MHz filled GDS digest is `70f155b9db61f9bfaaff4f85eb8ef000f6ba2a178b6bdfa9de901a5ba5338ce2`. Do not clean the ignored build tree. It holds the GDS, SDF, FPGA images and local run logs.

```sh
git status --short --branch
# Original campaigns through the 329 timer-suite survivors
python3 verification/bench/audit_results.py
# New cumulative results after directed tests and equivalence proofs
python3 verification/priority3/results.py
git diff --exit-code 554737d -- src spec reports/final-checks.json
shasum -a 256 -c reports/design.sha256
shasum -a 256 -c reports/competition/evidence.sha256
shasum -a 256 -c reports/blind30/evidence.sha256
# Original workstation with the ignored archive
python3 verification/bench/freeze.py
# Also works in an ordinary checkout with the simulation tools
make competition
python3 verification/blind30/replay_raw.py
python3 verification/blind30/spec_audit.py
```

## What is ready to show

- Run the [four-engine example](reports/competition/concurrent.svg). Explain what happens at cycle 2197, read the trace and compare the benign and vetoed executions. [Source](verification/bench/concurrency.py) and [capture](reports/competition/concurrent.csv).
- The [25 applications](reports/competition/README.md) include interactive responders, finite transmitters and precomputed replay. The strongest demos are concurrent UART to stretched I²C with live SPI, PS/2 to SPI, single-register I²C target, LIN response, and a trained 256-byte burst with two CRCs.
- Keep distinct the 100,000 SPI exchanges, 10,000 paired fault trials, 10,049 instruction cases, fabric run and 257 SPI frames per extracted corner. Model-based queue checks and single-lane program checks are separate. All 329 original engine survivors are accounted for in [Priority 3](reports/competition/priority3/README.md).
- Keep the saved runs immutable. Use a new named folder for additional evidence. Record revision and local changes, commands, seeds, tool versions, complete denominators and failed attempts. Update the manifests when adding evidence.

## Next work in priority order

1. **Blind-30 archived.** [Original grading and audit](reports/blind30/README.md) cover the same 30 locked replies. The sealed result is 15/30 tasks (89/123 cases). The post-disclosure public-contract audit passes 30/30 (123/123), with 39/39 broken programs rejected. These are agent-authored synthetic tasks in RTL simulation. Keep both grades and all failures together. Treat these inputs as public from now on. Use the [commitment procedure](docs/competition.md#blind-protocol-procedure) with new cases and check the oracle before sealing a future exam.
2. **Next up is live Arty A7-35T testing on `ps1.fpgas.online`.** Use the owner's assigned node only after confirming board, JA/JD/A9 wiring and the exact images in [arty.md](docs/arty.md). Record the LED sanity run, then a single clean, flipped and recovered group. Save raw Pi logs and an independent JD capture with SCLK, CS and MOSI. Sweep rates and scale after the short run passes. The link wrapper exposes the burst workload. The full concurrent demo needs a separate verified wrapper with external P5–P7 and an input for the SPI controller. No board was programmed here.
3. **Mutation and formal gaps · completed for the selected pools.** The [recheck](reports/competition/priority3/recheck.log) reproduced the original 2,002 engine variants. New directed tests caught 286 of the 329 survivors, including every age, RX, fetch and divider variant. The other 43 passed inductive equivalence. Across five files, 2,725 of 2,873 variants were detected and 148 proved equivalent under the [documented assumptions](reports/competition/priority3/README.md). No timeout, invalid or unresolved cases. The [queue and WAIT proof](reports/competition/priority3/timeout.log) passed, including a restart cover. Reproduce with `sh verification/priority3/run.sh`. Future testing can target integration across engines, queues, codecs and the loader. Do not extrapolate the selected pools to full-chip coverage.
4. **Deepen useful roles.** Test an adaptive SPI to UART path and sustained multi-register I²C exchanges. Explore a genuine conditional reply under an external peer. Scope where the host must rearm, what happens during drift and how long recovery takes. Use independent waveform decoders. The present trials cover program violations, not all external stuck lines, glitches or contention.
5. **Increase delay coverage.** Prioritize the simultaneous veto workload, I²C stretch, timeout and CRC recovery on all three corners. The 257-frame sweep is one scenario per corner. Do not inflate it into a 250-scenario campaign.
6. **Release checks.** Resolve VPWR and strict device LVS with PDK maintainers before a release claim. IR drop is unverified. The [stock GDS workflow](.github/workflows/gds.yaml) rebuilds the design. Verify its actual artifact and hash before claiming it reproduces the local route. Local test and formal runs passed. Remote Actions, public release and submission have not run. No push without owner approval.

## How to compete on evidence

The following are author reports from public README snapshots. We did not reproduce their hardware runs. Different clock assumptions, wrappers and tasks prevent a direct score. Use the comparison to choose experiments.

| Source pinned to its revision | Reported strength | What to test on Omega |
|---|---|---|
| [MarcosAsh](https://github.com/MarcosAsh/protocol-emulator/blob/c78e5417ae3473abd44fbd64c5d9238e17cc6516/README.md) | 11 of 14 unfamiliar protocols passed on the board first time. A separate author-organized test reports 24 timed exchanges. | Have an outside evaluator define and score challenges, then port a subset to the board unchanged. |
| [Four-Hart](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/597a62fea024bb32492882014d2c39c264e68189/README.md) | Reports 1,236,000 error-free board SPI trials with sampling-window search. | Capture a phase and rate sweep with a real controller. Publish the first failing point, recovery latency and error counts. |
| [Tessera](https://github.com/Het-Bhavsar/tessera/blob/5663eba4023c6fd2fb923684b845d41b16a65d7f/README.md) | Reports physical logic-analyzer runs and Ethernet traffic, including a receive run with detected errors. | Capture unrelated SPI and I²C activity during a real veto. Compare edge timings to a control and retain both raw captures. |
| [PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism/blob/68813dc522ed5ebc8d444b954d896bddd7d337a5/README.md) | Reports USB enumeration, bidirectional Ethernet and a 45 MHz all-corner specification with 5% derating. | Omega's 60 MHz STA uses different assumptions. Its USB and Ethernet examples show symbols only. Prioritize complete peer transactions and evidence of fault containment. |
| [Wirelingo](https://github.com/josusanmartin/wirelingo/blob/1979e4cb94c25347b3cf7331208c77603f3f3281/README.md) | Browser-based assembler, simulator, analyzer and pulse training. | Time a new user's first working firmware from the Python example and record compile errors and words per engine. |

The proposed Chronium comparison still needs a verified project identity. Avoid attributing a result to an unrelated repository. The best new demonstration would let an evaluator choose an input and a fault, verify both unaffected buses independently, then see the offending instruction and measure recovery.
