# Vehicle companion research

Branch: `highway-radar`. Goal: one Android car application combining radar alerts, dashcam footage, vehicle diagnostics, trip history, maps and guidance, with Android Auto feasibility and validation tracked separately.

This directory versions the research entry points and reusable offline tools. It is not a working Android application, a dealer-tool replacement, or a claim of complete reverse engineering. The existing `Roadline-Android` sibling repository is a separate prototype/reference and has not been moved.

## Research locations

Paths below are relative to the REA checkout. These original artifacts remain in ignored local storage, survive branch switches, and are **not included in a clone**. `local-research-index.json` records report/helper paths, sizes and SHA-256 hashes so the existing collection can be located and checked. Do not interpret older reports as current hardware or activation status.

| Area                                                               | Local entry point                                                           |
| ------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| Highway Radar and SABRE                                            | `.cache/highway-radar/README.md`                                            |
| Cross-app audit, including Car Scanner, Torque and Nissan DataScan | `.cache/vehicle-tools/deep-audit/README.md`                                 |
| Gap closure                                                        | `.cache/vehicle-tools/gap-closure/README.md`                                |
| Dashcam coverage                                                   | `.cache/vehicle-tools/dashcam/CAMERA_CATALOG.md`                            |
| Nissan Windows analysis                                            | `.cache/vehicle-tools/nissan-windows-priority/README.md`                    |
| ThinkDiag                                                          | `.cache/vehicle-tools/thinkdiag/README.md`                                  |
| Nissan protocol reconstruction                                     | `.cache/vehicle-tools/thinkdiag/vehicle-packages/nissan-protocol/REPORT.md` |
| Rogue coverage                                                     | `.cache/vehicle-tools/thinkdiag/vehicle-packages/NISSAN_ROGUE_COVERAGE.md`  |
| Saved physical session                                             | `.cache/vehicle-tools/thinkdiag/live-2026-11-16/session-map.json`           |
| Factory surround-view research                                     | `.cache/vehicle-tools/rogue-avm/HARNESS_RESEARCH.md`                        |
| Cohesive app concept                                               | `.cache/vehicle-tools/product-concept/spec.md`                              |

## Portable offline tools

- `tools/offline_hex.py`: explicitly selected integer/byte/ASCII formatting. Run `python3 research/vehicle-companion/tools/offline_hex.py --self-check`. No adapter setup or transmission.
- `tools/parse_connector_log.py SOURCE OUTPUT`: parses an existing ThinkDiag ASCII-hex log, checks connector frame length/XOR and preserves payloads. Input and output paths are explicit. Output can contain private diagnostic information; keep it outside tracked directories. The parser does not decode ECU commands or infer response pairing from counters.

The formatter is copied unchanged from the original research helper. The log parser changes only file-path selection to command-line arguments. Original cache copies and captures are preserved for provenance.

## Evidence boundaries

Static pseudocode, offline replay, app-written runtime logs, independent wire capture and verified vehicle behavior are different proof levels. The earlier 2026-11-16 session established a Rogue profile and 375 valid connector frames; it did not establish raw CAN arbitration IDs, a complete DTC decoder or compatibility with the MX. That earlier scan paused at the official app's physical prerequisite prompt; see the later update below. Nothing in this migration resumes vehicle communication.

Hardware targets include the user-reported 2019 Rogue with electronic parking brake, OBDLink MX Bluetooth/STN1151, ThinkDiag adapter, Uniden R8 and Pixel 10 Pro XL. Exact dashcam models remain unresolved. Older MX+ references are historical assumptions.

## Future Android handoff

Keep original observations and provenance while translating verified contracts into independent implementation. Evaluate each model, module and service function separately. Preserve unknowns for gateway routing, adapter capability, EPB routines, Android Auto eligibility and camera access. Keep paid APKs, vendor binaries, third-party source trees, credentials, VIN-bearing captures and local planning artifacts out of Git. This branch contains exploratory research helpers, not new integrated REA capabilities.

## Protocol reconstruction update — 2026-12-15

Research stays on `highway-radar` in this REA repository until the agreed feature research is complete. A standalone app repository is deferred; completion must be assessed by verified feature contracts and remaining gaps, rather than tool-call counts.

`tools/nissan_connector.py` adds an offline candidate decoder for outbound ThinkDiag27 01/64 00 and64 04 records. It preserves raw address storage and reports CAN IDs as unknown. Four tests cover observed layouts, malformed boundaries and continuation handling:

```sh
python3 -m unittest discover -s research/vehicle-companion/tools -p test_nissan_connector.py -v
```

The latest saved snapshot contains **2,932 valid outer frames**. All **656** matching nested outbound entries decoded, yielding **171** distinct address/data pairs. Counts include repeated app-log entries and are not unique on-wire requests. Actual CAN arbitration IDs, reply association, isolated operation boundaries and MX compatibility remain unresolved. The file was copied after Health Report and selected module reads while the app session remained open; it is a bounded snapshot, not proof of a finalized or complete wire capture.

The refreshed REA 7.0.0 / JADX 0.8.0 provider successfully recovered `OrderMontage.smartBox2701`. Its command word is a caller argument; the method does not hardcode `27 01`. Local evidence is indexed under `.cache/vehicle-tools/thinkdiag/live-2026-12-15/`, including `PROTOCOL_PROGRESS.md`, `STATIC_TRANSPORT_CORRELATION.md`, `FINAL_SNAPSHOT_DELTA.md` and `smartbox2701-rea7-verified.json`.

## Reply decoding and address hypotheses

The offline module also decodes selected inbound `67 01 00 00` records, preserving raw addresses, short-message padding and already contiguous long bodies. Eight focused tests pass. It parsed 604 matching inbound records in the saved snapshot; unsupported status replies remain unclassified.

All 376 address-table rows fit a potential shifted CAN-controller representation, and observed request/reply address strings match the tables. The conversion is still a hypothesis: verified CAN IDs remain unknown, and no MX sender is implemented. Local evidence and remaining coverage are recorded in `.cache/vehicle-tools/thinkdiag/live-2026-12-15/ADDRESS_AND_REPLY_PROGRESS.md`.

## Reader compatibility

The app targets qualifying general-purpose readers, not only the MX. See [adapter compatibility](adapter-compatibility.md) for the vehicle/transaction/backend boundaries and per-function evidence requirements. The MX is the current test unit; its temporary [identity probe](tools/mx-identity-probe/README.md) is separate from the future app's device-selection policy.

The fixture now includes a phone-to-laptop messaging screen, **Car Debug Companion**, for parked testing. Physical two-way messages and retained delivery status were verified on the Pixel. A user-initiated identity test also completed successfully: the MX reported `OBDLink MX BT r2.2` and `STN1151 v4.3.8`. This verifies the adapter connection and identity replies, not Nissan ECU compatibility.
