# Local release verification

## Local CI replay through `2f61b1e`

The [replay record](../docs/ci-replay.md) separates hosted results, local reruns and checks on the archived layout. The Icarus 12 exit fix (`30b8c79`) passed the digital workflow. Applying a 12.5% Metal3 reserve in CI (`2f61b1e`) cleared the three units of overflow in the runner database. Neither change modifies the frozen core.

**Strict device LVS and VPWR still fail.** Matching resistor classes in scratch exposed a further width difference in both SRAMs (0.20 versus 0.26 µm). The four reference-only cells are instantiated. Magic's 134 overlaps reproduce the same 49 VPWR regions (842.6628 µm²). A static estimate with edited obstruction abstracts leaves IR drop unverified. The official precheck and gate tests passed locally on the frozen layout. A fresh hosted build remains unverified.

A follow-up CI-only change in `librelane_plugin_placement.py` and `.github/workflows/gds.yaml` trims only bridged `VDD!`/`VDDARRAY!` `Metal4` `OBS` gap spans (`16` cuts / `275.1552 µm²` on `256×16`, `32` cuts / `550.3104 µm²` on `512×32`) in copied SRAM LEFs so `OpenROAD.IRDropReport` executes instead of halting on `PSM-0043`; native defaults, PDK files, `src/`, `spec/`, and the frozen GDS stay unchanged, and hosted CI confirmation awaits push.

## Historical digital checkout

A detached local checkout at `eb93fda` supplied the source for the digital suites below. The checkout had no generated simulator, FPGA images, original GDS or lab connection. The [recording script](../docs/video_script.md) uses the same programs. No new board run or physical implementation was performed.

| Check | Result |
|---|---|
| `make competition` | Passed the [standard suite](../verification/bench/run.sh), including the interactive link peers, 1,000 SPI trials and 20 paired fault trials. The larger archived campaigns were audited separately. |
| `make arty-sim` | Link and button simulations passed in Icarus, including injected errors and recovery. |
| [Three firmware peers](extensions/peers.txt) and [concurrent comparison](extensions/concurrent.txt) | Verilator reproduced both logs byte for byte. 269 individual sessions and eight matched pairs. |
| [Guard and fabric](../formal/bounds/results.txt) | Yosys and Z3 reproduced the transcript byte for byte, including the six veto witnesses and the four queue checks. |
| [Blind-30](blind30/) | Sealed scorer reproduced 15/30 and 89/123 cases. Post-disclosure checker reproduced 30/30 and 123/123 cases with 39 broken controls rejected. |
| [Archived campaign audit](../verification/bench/audit_results.py) and [follow-up](../verification/priority3/results.py) | The early 329 survivors are historical. The later result across five modules is 2,725 killed and 148 classified equivalent out of 2,873. No new mutation sweep was performed. |
| [Checker controls](meta-check.txt) | Eight forced passes detected in isolated copies, zero escapes or infrastructure errors. |
| [25 MHz board audit](../verification/board_audit.py) | 1,309 accepted bursts, 27 rejected, 12 concurrent packets. Three accepts and one rejection have status only. |
| [60 MHz figures](../docs/figures/) | All 182 records checked and five SVGs reproduced. See the restored archive below for the six image hashes and runner inputs. |

## Cross-directory PDF check

The initial rebuild in a different directory failed byte comparison. The PDF renderer used the absolute layout filename in an image identifier. At `a58a048`, the [build entry point](../paper/render.py) supplied a stable relative filename. Both directories then produced the same 19-page paper, SHA-256 `d1f8a697ebaf102bfd4111d102bb8328cda8cde1c7aa3aa63ade5b7e724342c2`. Poppler rendered the original and corrected versions at 100 dpi. All 19 page rasters were byte-identical. That edition described evidence through `f58524c`. The current 20-page edition incorporates the subsequent proof and firmware records. Run `make -C paper check` to verify the current PDF against a temporary rebuild.

## Additional 36 MHz check

Run `python3 verification/board_links_audit.py` from the root with Python 3.11 and Icarus. The [audit](../verification/board_links_audit.py) verifies the 22 archive entries and checks 42 CAN records (16 ACKs), 72 USB records (28 responses) and 23 ARP records (six reply FCS values). The USB check uses recorded decode classifications and validates timing, silence and flags. It does not repeat the raw USB decoder.

The same command reconstructs the transmitted bits of two archived CAN frames, loads a fresh sender and receiver through the host port and runs the archived wrapper bench. No recorded ACK or returned bus level enters the programs. For `valid_hello`, simulated ACK starts at counter 5617 and the board reports 5618. Both are in the same bit cell and last 72 clocks. The source of the one-clock difference is unresolved. Both stay silent for `bad_crc_bit0`. The bench models the loopback as a digital connection.

## Restored 60 MHz archive

Commit `550ac78` restored the [full SHA-256 digests](board_60mhz/bitstreams.sha256) of six external images and [all five JSON inputs](board_60mhz/inputs/) for the [board runners](board_60mhz/scripts/). The archive has 52 entries. The [offline audit](../paper/audit.py) checks input filenames, 69 firmware CRCs, CAN transmissions, USB polls and ARP requests and replies against the saved records. The `.bit` binaries remain outside Git. See the [optional image check](board_60mhz/#archive-and-replay).

All six [post-route timing summaries](board_60mhz/#timing) satisfy the internal 60.0 MHz constraints, with zero unconstrained internal endpoints. External Pmod, UART and LED port delays remain unspecified. Five wrappers ran on pi3. JD was unconnected and the generic bus wrapper has timing evidence only.

## Integrity and scope

The [root commands](../README.md#reproduction) cover ten evidence inventories with 536 entries including the three additional experiments. The separate [paper inventory](../paper/sources.sha256) overlaps with these sources. The publication check validates the [current report](../paper/Omega.pdf), its citations and a deterministic rebuild.

In the original workspace, `python3 verification/bench/freeze.py` separately confirmed the filled GDS digest beginning `70f155b9`. The file itself remains outside Git. See the [open checks](../README.md#limitations-and-open-issues) for the failed strict LVS and VPWR checks and the unresolved IR drop.
