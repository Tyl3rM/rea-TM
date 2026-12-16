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

The Nissan request/reply decoders are offline. Address conversion remains a hypothesis. No generic enhanced-diagnostic sender is validated yet. The identity probe under `tools/mx-identity-probe/` is a temporary fixture restricted to the user's selected paired MX and five adapter-local queries; its device-name restriction is not the future app compatibility policy.

On 2026-12-15, a physical Pixel-to-MX secure RFCOMM session completed all five fixed identity queries. The reader reported `OBDLink MX BT r2.2`, `STN1151 v4.3.8 [2018.07.10]` and manufacturer `ScanTool.net LLC`. These observations qualify its serial identity path only; no ECU requests or per-function transport tests were performed. The local transcript and hashes are recorded in `.cache/vehicle-tools/mx-identity-probe/attempt-5-summary.json`.

The official [MX specification](https://www.obdlink.com/mxbt/) and [OBDLink family programming manual](https://www.scantool.net/scantool/downloads/682/obdlink_frpm_f.pdf) document one backend's features. Other readers require their own evidence; these sources do not prove cross-reader compatibility.
