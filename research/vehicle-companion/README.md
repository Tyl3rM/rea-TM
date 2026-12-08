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

Static pseudocode, offline replay, app-written runtime logs, independent wire capture and verified vehicle behavior are different proof levels. The saved session established a Rogue profile and 375 valid connector frames; it did not establish raw CAN arbitration IDs, a complete DTC decoder or compatibility with the MX. Vehicle scanning was paused at the official app's physical prerequisite prompt. Nothing in this migration resumes vehicle communication.

Hardware targets include the user-reported 2019 Rogue with electronic parking brake, OBDLink MX Bluetooth/STN1151, ThinkDiag adapter, Uniden R8 and Pixel 10 Pro XL. Exact dashcam models remain unresolved. Older MX+ references are historical assumptions.

## Future Android handoff

Keep original observations and provenance while translating verified contracts into independent implementation. Evaluate each model, module and service function separately. Preserve unknowns for gateway routing, adapter capability, EPB routines, Android Auto eligibility and camera access. Keep paid APKs, vendor binaries, third-party source trees, credentials, VIN-bearing captures and local planning artifacts out of Git. This branch contains exploratory research helpers, not new integrated REA capabilities.
