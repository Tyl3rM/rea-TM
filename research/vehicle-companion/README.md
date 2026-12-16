# Vehicle companion research

Branch: `highway-radar`. Goal: one cohesive car suite combining radar alerts, dashcam footage, vehicle diagnostics, trip history, maps, guidance and safety information. Android Auto and CarPlay are target interfaces for the complete suite; OBD is one feature within it. Android is the current build target, with a future iOS implementation and separate platform validation needed for CarPlay.

This directory versions the research entry points, offline tools and temporary diagnostic fixtures. It is not the full Android product, a dealer-tool replacement, or a claim of complete reverse engineering. The existing `Roadline-Android` sibling repository is a separate prototype/reference and has not been moved.

See the [ThinkDiag capture and porting guide](thinkdiag-porting.md) for the current capability matrix, verified transport boundary and evidence required for each future feature.

The current ThinkDiag+ 3.3.6 static pass maps its structured report model, local PDF renderer, viewer/file sharing and separate cloud-view/link-sharing paths. Nine older saved PDFs now establish standard and image-based AI output formats; their generating app/package versions remain unknown. Key research prioritizes true transponder cloning, then all keys lost, then spare registration; package menu evidence does not yet prove those capabilities for the Rogue. The guide records the menu-only capture boundary and hardware distinctions.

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
| ThinkDiag service and key workflows                                | `.cache/vehicle-tools/thinkdiag/service-report-audit/nissan-services.md`    |
| ThinkDiag report/PDF analysis                                      | `.cache/vehicle-tools/thinkdiag/service-report-audit/reports-pdf.md`        |
| Porting transport evidence                                         | `.cache/vehicle-tools/thinkdiag/service-report-audit/porting-transport.md`  |
| Python-to-MX vehicle baseline                                      | `.cache/vehicle-tools/mx-identity-probe/vehicle-read-1-summary.json`        |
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

Keep original observations and provenance while translating verified contracts into independent implementation. Evaluate each model, module and service function separately. Preserve unknowns for gateway routing, adapter capability, EPB routines, Android Auto eligibility and camera access. Keep paid APKs, vendor binaries, third-party source trees, credentials, VIN-bearing captures and local planning artifacts out of Git. The [porting guide](thinkdiag-porting.md#future-repository-handoff) describes the handoff and its remaining implementation and validation work. This branch contains exploratory research helpers, not new integrated REA capabilities.

## Protocol reconstruction update — 2026-12-15

Research stays on `highway-radar` in this REA repository until the agreed feature research is complete. A standalone app repository is deferred; completion must be assessed by verified feature contracts and remaining gaps, rather than tool-call counts.

`tools/nissan_connector.py` adds an offline candidate decoder for outbound ThinkDiag `27 01/64 00` and `64 04` records. It preserves raw address storage and reports CAN IDs as unknown. Focused tests cover observed layouts, malformed boundaries and continuation handling:

```sh
python3 -m unittest discover -s research/vehicle-companion/tools -p test_nissan_connector.py -v
```

The earlier open-session snapshot contains **2,932 valid outer frames**. All **656** matching nested outbound entries decoded, yielding **171** distinct address/data pairs. Counts include repeated app-log entries and are not unique on-wire requests. The later closed-session artifact contains **2,939 valid connector frames** and supports one correlated Nissan VIN-read reference. Whole-capture reply association, isolated operation boundaries and the complete ThinkDiag-selector-to-CAN mapping remain unresolved. Neither snapshot is an independent wire capture.

The refreshed REA 7.0.0 / JADX 0.8.0 provider successfully recovered `OrderMontage.smartBox2701`. Its command word is a caller argument; the method does not hardcode `27 01`. Local evidence is indexed under `.cache/vehicle-tools/thinkdiag/live-2026-12-15/`, including `PROTOCOL_PROGRESS.md`, `STATIC_TRANSPORT_CORRELATION.md`, `FINAL_SNAPSHOT_DELTA.md` and `smartbox2701-rea7-verified.json`.

## Reply decoding and address hypotheses

The offline module also decodes selected inbound `67 01 00 00` records, preserving raw addresses, short-message padding and already contiguous long bodies. The earlier snapshot yielded 604 matching inbound records; unsupported status replies remain unclassified.

All 376 address-table rows fit a potential shifted CAN-controller representation, and observed request/reply address strings match the tables. That whole-table conversion remains a hypothesis. A bounded Python ELM sender now has a successful generic vehicle baseline, but it has not validated the manufacturer-specific Nissan route. The local `nissan-vin-reference/REPORT.md` records the exact saved read and its remaining session/address questions; `ADDRESS_AND_REPLY_PROGRESS.md` retains the earlier mapping work.

## Reader compatibility

The app targets qualifying general-purpose readers, not only the MX. See [adapter compatibility](adapter-compatibility.md) for the vehicle/transaction/backend boundaries and per-function evidence requirements. The MX is the current test unit; its temporary [identity probe](tools/mx-identity-probe/README.md) is separate from the future app's device-selection policy.

The fixture includes a phone-to-laptop messaging screen, **Car Debug Companion**, for parked testing. Physical two-way messages, retained delivery status and MX identity replies were verified on the Pixel. A later **15-exchange Python baseline** received generic support, speed and RPM responses: protocol **A6**, reply headers **7E8/7E9**, **0 km/h**, **650 rpm**. It used a Python standard-library ELM harness through the Pixel's Bluetooth relay, not the python-OBD package. This verifies that bounded read path; enhanced Nissan services remain unvalidated.

The expanded fixture was installed as part of the companion procedure-UI update. Its optional standard-VIN and addressed Nissan-read phase remains **unexercised on the vehicle**. App/transport build work is paused while capability capture and documentation continue, apart from separately requested fixture UI work. See [current adapter evidence](adapter-compatibility.md#current-evidence-boundary) and the [capability matrix](thinkdiag-porting.md#capability-matrix).

The generic engine-running baseline required no ignition/pedal sequence. ThinkDiag's separate ignition-cycle/accelerator dialog is preserved in a saved UI hierarchy; its trigger and ECU meaning remain under investigation. It is not a startup requirement for ordinary live monitoring. The guided screen is an on-demand research aid. [Monitoring versus service procedures](thinkdiag-porting.md#live-monitoring-and-guided-procedures) and [Android Auto/CarPlay qualification](thinkdiag-porting.md#android-auto-and-carplay-boundary) have separate evidence requirements.
