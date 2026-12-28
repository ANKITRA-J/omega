# Interval Omega blind exam · attempt 1

Exam interval-omega-blind-30-v1 targets frozen 554737d hardware. Public manifest SHA-256 is e239e5f30d674ba6f2a5c55ea0aa19bf362c10ef07c3df8e1a3425eee4cf62c5. All 30 public brief digests matched. The only exam materials used were the public manifest and briefs. No sealed vectors, reference answers or evaluator results were accessed.

## Effort and commitment

Work began at 2026-12-28 13:19:13 UTC with the public manifest. Replies were ready for commitment at 2026-12-28 13:26:39 UTC. Elapsed wall time was 7 minutes and 26 seconds including development and local simulation. This is a single unscored submission. Draft revisions used only the public requirements and my own sanity cases.

The manifest commits the exact UTF-8 JSON bytes with trailing newline. Its 30 names are relative to this directory. Verify from here with \`shasum -a 256 -c manifest.sha256\` before scoring. The notes are outside the firmware hash set.

## Local checks

I assembled the programs, built host images and used the existing digital pin simulator as a black box with my own stimuli. I reran the checks on the parsed JSON bytes before writing them. All 2,664 local examples ended released with no IRQ or UO1–7 and final status 0x10 ignoring bit 7. These are development checks only. They do not establish the hidden timing windows or the exam score.

Checks included threshold neighbors, short gaps, single-bit errors, malformed symbols, all 256 payloads for b09 and b23, all 16 nibbles for b13, overlapping triggers, both queue arrival orders and all b29 slot masks. For clocked replies I checked bit order and transitions against my interpretation below. Word counts below are in ascending engine order.

| Task | Program words | Own checks |
|---|---|---:|
| b01-window-discriminator | E0 11 | 261 |
| b02-double-glitch-reject | E0 54 | 144 |
| b03-three-level-reply | E0 14 | 136 |
| b04-duty-alarm | E0 12 | 35 |
| b05-timeout-watchdog | E0 7 | 12 |
| b06-7e1-odd-ack | E0 25 | 138 |
| b07-9bit-wakeup | E0 27 | 267 |
| b08-manchester-preamble-ack | E0 25 | 26 |
| b09-nrz-byte-echo-invert | E0 46 | 262 |
| b10-trit-symbol-decoder | E0 35 | 144 |
| b11-req-ack-four-phase | E0 14 | 4 |
| b12-open-drain-presence-id | E0 34 | 15 |
| b13-strobed-nibble-reply | E0 29 | 48 |
| b14-clock-stretch-responder | E0 33 | 6 |
| b15-multi-reg-mux | E0 40 | 12 |
| b16-half-rate-repeater | E0 8 | 7 |
| b17-double-rate-echo | E0 14 | 5 |
| b18-rate-band-gate | E0 11 | 261 |
| b19-adaptive-uart-relay | E0 60 | 54 |
| b20-jittered-start-sync | E0 13 | 20 |
| b21-dual-lane-tag-forward | E0 4, E1 11 | 5 |
| b22-dual-independent-dividers | E0 4, E1 4 | 83 |
| b23-three-stage-pipeline | E0 15, E1 4, E2 13 | 256 |
| b24-priority-arbiter | E0 4, E1 4, E2 9 | 24 |
| b25-split-tx-rx-echo | E0 29, E1 26 | 75 |
| b26-key-sequence-lock | E0 29 | 166 |
| b27-sync-break-header | E0 33 | 76 |
| b28-morse-sos-check | E0 61 | 83 |
| b29-edge-toggle-counter | E0 20 | 16 |
| b30-crc-assisted-frame | E0 19 | 23 |

## Timing choices and ambiguities

- I used the specified idle levels and an initial idle interval. Each case supplies the described triggers, completes its input transactions within the hardware WAIT/SEEK limits and allows time for final release and halt. A missing trigger is different from a supplied frame with a wrong value. In particular, b23 and b25 assume complete 8N1 frames so downstream engines receive their tokens.
- b02 samples each of the 40 permitted gap clocks. b26 uses SEEK to retain the second width through the next falling edge. Both compensate for elapsed instruction time before measuring the final low.
- b04 interprets the final 16 clocks as the duration of the last input low. If observation itself ends after exactly those 16 clocks, the synchronization and decision latency plus the 14-clock output may exceed that horizon.
- b05 samples at the synchronized fall plus 200. A return exactly then counts as high. b06 follows the stated odd parity and parity bit 0 despite the filename. b30 checks the explicit parity rule.
- Framed receivers sample near bit centers. Replies may begin after sampling the stop bit. Several briefs give relative tolerances without an absolute first-output cycle. b08 checks the center of every half-bit.
- b11 actively drives the last ACK low for one clock before release. b12 advances the open-drain ID on rising shift-clock edges and waits for falling edges between bits.
- b13, b14 and b15 drive data first. P1 is initially released at idle low until its first rising pulse, then driven low between pulses. The final data release precedes the clock release by one instruction. b13 uses the upper RX nibble after four LSB-first samples. b15 acts after sampling the second rising edge. The briefs do not specify an extra initial clock-enable transition.
- b19 uses the first low width for the bit period. A temporary half-period for centering observes the stated 40-clock minimum, so at T=64 it is 40 rather than 32. Payload sampling and transmission use the full learned period.
- b24 has two queued replies with at least 16 clocks released between them. b25 keeps P2 actively high between replies and releases after the second stop as stated.
- b27 accepts the break directly or following one distraction. b28 checks six specified positions and rejects a missing pulse in a scheduled position. No trailing guard time for observing a seventh pulse is given.
- b29 uses the center of each active-low half, 10 clocks after the slot starts. The exact 40-clock slot midpoint would coincide with the return-high edge.
