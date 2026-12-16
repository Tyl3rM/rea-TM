# General-purpose OBD adapter compatibility

The product target is any independently verified reader that meets a function's transport requirements. OBDLink MX Bluetooth is the current physical test unit, not a mandatory product dependency. No manufacturer badge or ELM327 compatibility string establishes all required behavior.

## Ownership boundaries

1. Vehicle definitions own vehicle/ECU applicability, verified bus identifiers, diagnostic payloads, session requirements, response definitions, units and preconditions.
2. A transaction engine owns application-level response matching, negative responses, timing and session lifecycle.
3. An adapter backend owns protocol selection, headers, receive filters, segmentation/flow-control configuration, device errors and command formatting.
4. The connection transport owns Bluetooth RFCOMM, adapter-specific BLE services, USB serial or Wi-Fi streams. These are planned transport families, not all implemented or validated.

ThinkDiag wrappers, internal address selectors and model tables are evidence inputs. They must be resolved into verified vehicle contracts before being handed to another reader. Conversion to ASCII hex alone does not establish compatibility.

## Backend strategy

| Backend                 | Role                                                                                               | Required proof                                                                                                  |
| ----------------------- | -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Standard ELM-compatible | Baseline route where documented AT commands provide the needed behavior                            | Actual command acceptance, header/ID width, ISO-TP formatting and flow control, complete response delivery      |
| STN extensions          | Optional path for readers supporting documented extensions, including the current MX               | Exact hardware/firmware identity and feature acceptance; no assumption that non-STN readers support ST commands |
| Other adapters          | Independent backend when a reader exposes the required bus operations through a different protocol | Public/verified interface contract and equivalent transaction tests                                             |

A reader can support some functions and not others. Keep support states `unknown`, `observed-supported`, and `observed-unsupported` separate. A timeout is a failed observation with its context, not automatically proof of unsupported functionality.

## Per-function requirements

- Correct vehicle bus and pins, bit rate, identifier width and addressing mode.
- Independently verified transmit and receive identifiers; no automatic response-ID offset assumption.
- One ISO-TP segmentation owner, with correct PCI, padding and address-extension handling.
- Receive filtering and flow-control routing suitable for the chosen ECU.
- Sufficient message length, buffering, response timing and session keep-alive behavior.
- Exact diagnostic request/response definition and vehicle/ECU applicability.

The capability record should retain reader model, hardware and firmware replies, connection transport, command evidence, tested ECU identity, and each transaction's observed outcome. Generic emissions-OBD success does not establish enhanced ABS, parking-brake or gateway support.

## Current evidence boundary

The Nissan request/reply reconstruction remains offline evidence. Whole-table address conversion is still a hypothesis. The temporary fixture under `tools/mx-identity-probe/` now also supports a bounded Python-controlled read relay; its device-name restriction to the paired MX is not the future app compatibility policy.

On 2026-12-15, a physical Pixel-to-MX secure RFCOMM session completed five fixed identity queries. The reader reported `OBDLink MX BT r2.2`, `STN1151 v4.3.8 [2018.07.10]` and manufacturer `ScanTool.net LLC`. That identity-only run is recorded in `.cache/vehicle-tools/mx-identity-probe/attempt-5-summary.json`.

A subsequent baseline completed **15 exchanges** through Mac Python → Android local-socket relay → secure Bluetooth SPP → MX → vehicle. It used a Python standard-library ELM transaction harness, not the python-OBD package. Twelve exchanges configured or queried the adapter/session; the three vehicle requests were `0100`, `010D` and `010C`.

| Observation        | Result                                                               | Boundary                                                      |
| ------------------ | -------------------------------------------------------------------- | ------------------------------------------------------------- |
| Protocol query     | `ATDPN` returned `A6`: automatically selected 11-bit CAN, 500 kbit/s | Observed adapter protocol for this run                        |
| Support query      | Replies with headers `7E8` and `7E9`                                 | No ECU role assigned solely from a header                     |
| Vehicle speed      | Both responders reported 0 km/h                                      | A sampled value, not a persistent vehicle-state guarantee     |
| Engine speed       | Both responders reported 650 rpm                                     | Confirms decoded generic RPM replies                          |
| Request addressing | Adapter-managed; no explicit physical request ID selected            | Reply headers do not independently measure the request CAN ID |
| Cleanup            | Relay reported closed and ADB forward removed                        | Describes the completed baseline, not present device state    |

The transcript is `.cache/vehicle-tools/mx-identity-probe/vehicle-read-1.json`, SHA-256 `2e34352999670695a40987412097aaa43bd6a0383880d083e7bf6d5cae2e1101`; `vehicle-read-1-summary.json` links the phone and relay records. These local files are ignored and are not included in a clone.

Optional standard-VIN, addressed support and Nissan `21 81` read profiles were written and the expanded fixture was later installed as part of the companion procedure-UI update. These optional paths remain **unexercised on the vehicle**: no successful `0900`, `0902`, explicitly addressed `0100` or `21 81` transaction is claimed. The installation adds no diagnostic-validation evidence. No EPB, ABS bleed, actuator, coding or key-registration compatibility is established.

Use the [ThinkDiag capture contract](thinkdiag-porting.md#per-capability-capture-contract) to qualify each enhanced function independently. Adapter-managed ISO-TP transmission and flow control remain distinct from host-side response reconstruction; alternate transports, addressing modes and readers need their own proof.

The official [MX specification](https://www.obdlink.com/mxbt/) and [OBDLink family programming manual](https://www.scantool.net/scantool/downloads/682/obdlink_frpm_f.pdf) document one backend's features. Other readers require their own evidence; these sources do not prove cross-reader compatibility.
