# ThinkDiag capability capture and porting

ThinkDiag supplies the diagnostics and service-research workstream for a broader car suite combining radar alerts, dashcams, navigation/guidance, safety information and OBD. **Android Auto and CarPlay are target interfaces for that complete suite**, with a future iOS implementation needed for CarPlay. This guide records how ThinkDiag observations become independently implementable features within it.

Research remains on `highway-radar`; the full product build and standalone repository are deferred while capability capture continues. Existing research code and build outputs are retained. This is a documentation handoff, not a statement that every feature has been reconstructed or that future implementation needs no programming.

The evidence snapshot is **2026-12-15**. Distinguish the Android shell version, downloaded manufacturer-package version, selected ECU profile and physical vehicle/adapter session. Older APK findings must not silently become claims about the currently installed app.

## Verified transport boundary

One physical baseline completed 15 exchanges through a Python standard-library ELM harness on the Mac, the Pixel's local-socket/Bluetooth relay, and the OBDLink MX. The three vehicle requests were generic support, speed and RPM reads. The adapter reported **A6**; replies carried **7E8/7E9**, **0 km/h** and **650 rpm**. This was not execution through the python-OBD package. See [adapter compatibility](adapter-compatibility.md#current-evidence-boundary) for the exact transcript and limits.

The optional standard-VIN and addressed Nissan-read phase is present in source/build artifacts, with local parser tests from the preceding coding pass. The expanded fixture was subsequently **installed as part of the companion procedure-UI update**, but these optional read paths remain **unexercised on the vehicle**. The installation adds no vehicle-test evidence. The generic baseline does not establish all-module routing, maintenance operations, actuator control, coding or key registration.

The saved ThinkDiag log separately supports a correlated `21 81` / `61 81` VIN-read reference with native corroboration. The raw identity remains local. That capture follows session setup and does not prove the same manufacturer-specific read works in a fresh session. Internal encoded endpoints and arithmetic CAN-ID candidates remain distinct from independently verified transmit/receive identifiers. Adapter reset does not prove the ECU's session state.

## Live monitoring and guided procedures

Ordinary live diagnostics must remain separate from maintenance setup. The verified generic speed/RPM baseline ran with the engine running, without an ignition cycle or accelerator sequence. A saved ThinkDiag **System info** dialog contains the following text, retained here as application evidence rather than an instruction to perform it now:

> Switch ignition off and switch it on again Step on the accelerator two times within 10 seconds and then perform this function
>
> Note: This vehicle has safety gateway, so some functions may not be performed

Source: [saved UI hierarchy](../../.cache/vehicle-tools/thinkdiag/live-2026-12-15/health-status.xml), element `com.us.thinkdiag.plus:id/message`, SHA-256 `8a7dce5a37187e24d7c5852b398e7b43b76ce48a3ec7935bd68b054c690a8be3`. The earlier `live-2026-11-16/health-progress.xml` and later `prerequisites-completed.xml` are byte-identical snapshots of this dialog. The latter filename is **not evidence that the physical steps were completed**.

The message is an app claim about the selected workflow. It does not independently confirm gateway architecture, identify the affected functions, or establish a prerequisite for all live readings. The [historical session summary](../../.cache/vehicle-tools/thinkdiag/live-2026-11-16/session-map.json) records official-app identification and Health Report entry paused at this unacknowledged prompt, with no service, actuator, clearing or programming function selected. That strengthens the UI-context association but does not prove native dispatch or necessity. The XML itself does not name the operation or trigger. The precise purpose and relevant ECU state remain unresolved. No simulated pedal event or blanket removal of gateway requirements is implied.

The guided fixture screen is an on-demand research aid, not an app-startup gate. The future monitoring experience should connect, qualify the supported read profile and display its data without making users perform unrelated service steps. The three-request stationary baseline proves those reads in that session; sustained polling and driving use still need their own timing, stability and platform validation. Any physical safety guidance added by the research fixture must be distinguished from the quoted app text; that text does not explicitly establish engine state during the pedal action.

To resolve ThinkDiag's procedure, retain the exact prompt/screenshot, app/package version, preceding selection and ECU profile; trace whether it is UI guidance, an adapter workflow or a requirement of the selected ECU operation. A bounded comparison can then examine the same intended read through a separately established default/unchanged-session route, recording correct ECU/service matching, negative responses and current state. Do not call an ECU session “default” merely because the adapter was reset, and do not assume an omitted prompt is harmless. This is a capture requirement, not authorization to send another request now.

Service and key workflows retain their actual prerequisites, required sessions, equipment and access dependencies. The product must not infer that every function is available while driving from the availability of ordinary read-only monitoring.

## Android Auto and CarPlay boundary

The intended head-unit experience presents the full radar/dashcam/navigation/safety/OBD suite. OBD is one feature within it. Android Auto and CarPlay each require their own supported UI, platform integration and validation; successful OBD transport does not establish head-unit approval or rendering. [Android for Cars App Library](https://developer.android.com/training/cars/apps/library), [car app quality](https://developer.android.com/docs/quality-guidelines/car-app-quality), [CarPlay developer overview](https://developer.apple.com/carplay/).

The current Pixel targets Android/Android Auto. CarPlay requires a separate iOS implementation and verified adapter connectivity; the current MX Bluetooth SPP proof does not establish iOS compatibility. These are future implementation dependencies, while the current work remains capability capture and documentation for the suite.

## Capability matrix

The Nissan V10.64 audit preserves 23 native export inventories, 12 selected instruction bodies and 567 extracted rows for the exact **ROGUE / As of 2007** family. Rows, symbols and native bodies are different evidence levels; these numbers are not counts of functioning services. The family declaration does not bind the user's 2019 Rogue to every listed feature.

| Capability               | Captured evidence                                                                                                                                                                                                      | Still required before a port can claim support                                                                                                                                          |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Basic diagnostics        | App-written connector frames, selected native read/dispatch paths and a successful independent generic support/speed/RPM baseline                                                                                      | Per-ECU identity, complete response definitions, timing, module applicability and independently qualified adapter routes                                                                |
| EPB pad service/release  | Shipped Rogue-family labels for start/finish pad replacement, release/application, initialization, calibration and mode changes; generic service dispatcher and availability checks                                    | Exact service record → handler → ECU binding, physical prerequisites, entry/status/exit semantics and controlled validation                                                             |
| ABS bleed/calibration    | Rogue-family calibration labels; real legacy bleed handlers with prompt and communication paths                                                                                                                        | Whether the installed ABS exposes bleed, complete prompt text, correct protocol/profile and completion/recovery behavior                                                                |
| Throttle/idle learning   | Concrete idle-learning body with prerequisite checks, individual condition rows, polling and start/result/stop handling                                                                                                | Physical meaning/units of all conditions, selected Rogue variant and outcome validation; a nonzero native return alone is not success                                                   |
| Steering angle           | Several distinct system labels and one fully examined BCM handler                                                                                                                                                      | Select the correct ABS/EPS/BCM/AVM implementation; preserve progress, cancellation and response semantics                                                                               |
| Battery/oil/CVT services | Coverage labels, native candidates and a readable model/year/class oil-menu file                                                                                                                                       | Separate battery counters from registration, manual oil instructions from ECU routines, and CVT deterioration counters from calibration/learned-value writes                            |
| Actuator tests           | System-specific coverage rows and native actuation entry points                                                                                                                                                        | Each actuator's bounds, duration, vehicle state, stop behavior and independently tested backend; no global bidirectional-support claim                                                  |
| Coding/ECU replacement   | Native replacement wrappers and AT/TCM characteristic backup/write labels                                                                                                                                              | Exact BCM/ECM/TCM variant, inputs, approved access, backup/restore, postconditions and supported recovery                                                                               |
| Key/immobilizer work     | Native four-action key menu, registration variants, erase/confirm branches and conditional step guidance; generic package NATS coverage                                                                                | Distinguish add/spare, all keys lost, remote pairing, confirmation, initialization and replacement synchronization; establish model/key applicability and access/hardware prerequisites |
| Reports/PDFs             | Current ThinkDiag+ 3.3.6 structured report model, XML/object handoff, local PDF rendering, preview/file sharing and separate online WebView/link sharing; 51 canonical evidence records and 36 available method bodies | Populated runtime examples, upstream data producers, complete cloud contracts, UI reachability, pagination/localization and failure-path validation                                     |

Native registration branches are present in the package, but that does not establish a completed registration, exclusivity to ThinkDiag, or support through a general-purpose reader. The native menu's two registration variants have not been proven equivalent to “add a spare” and “all keys lost.” Intelligent Key convenience settings, remote pairing, immobilizer registration and ECU synchronization must remain separate features.

## Key research priority and menu capture boundary

The requested priority is **true transponder cloning, then all keys lost, then spare/add-key registration**. Cloning is a distinct target from enrolling another key, generating a remote, replacing an immobilizer module or copying an ECU. None of these names establishes support for the user's 2019 Rogue.

The selected Nissan native menu has four text IDs, `0xFEFF0200`–`0xFEFF0203`. Its selection table immediately calls registration variant 0, erase-ID, confirm-ID or registration variant 1 respectively. This establishes a concrete inspection boundary: retain the menu and labels, then stop before selecting any of those actions. Confirmation is not presumed read-only from its name. The menu's parent may initialize communication before display, and its separate step-guidance handler contains diagnostic status checks; neither entry is guaranteed to be a passive help screen.

The next bounded capture should retain the app/package version, selected Nissan/Rogue/ECU profile, navigation sequence, screenshots/UI hierarchy, visible immobilizer or Work Support entries, disabled/unavailable states, and any accessory, credential or online-service requirement. Keep operation selection and completion unperformed. A menu-only capture succeeds when it identifies what is offered and where the next action would cross the execution boundary; it need not run a key function to be useful. Missing entries remain profile-specific observations, not proof that the entire package lacks a function.

Official product descriptions distinguish the hardware families. ThinkDiag's [FAQ](https://thinkcarus.com/pages/thinkdiag-faq) lists immobilizer coverage generally. [TKEY101](https://thinkcarus.com/collections/key-programmers/products/thinkcar-tkey-101-universal-car-key-programmer) lists compatible THINKTOOL Platinum tablets as a requirement, while [PROG2](https://thinkcarus.com/collections/key-programmers/products/thinkcar-prog-2-immobilizer-car-key-programming-tool) describes key-chip copying and dedicated programming interfaces for compatible THINKTOOL scanners. These pages were checked on 2026-12-15. They do not establish Rogue cloning support, compatibility with the ThinkDiag+ phone app or MX, or a universal accessory requirement for every registration task. No secret extraction or working-key modification is part of the present capture.

## Per-capability capture contract

Preserve one record for each exact operation. Keep source facts, derivations, hypotheses and unresolved fields explicit; an empty field must not become a default CAN ID or assumed prerequisite.

| Field group         | Required content                                                                                                                                                  |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Feature identity    | Stable feature ID, exact visible label and language/resource ID; distinguish read, actuation, adaptation, mode entry/exit, coding, programming and reporting      |
| Applicability       | Make/model/year/powertrain/market selection, ECU part/software identifiers and every unresolved selector                                                          |
| Artifact provenance | APK and manufacturer-package versions/hashes, library architecture/path, native entry or data-record location, REA evidence IDs and capture occurrence references |
| Dispatch            | Menu/resource selection, selected handler and runtime-bound callback identity; record alternatives and cached returns                                             |
| Preconditions       | Exact displayed instructions, required physical states, measured conditions, equipment/access dependencies and how each is checked                                |
| Request/response    | Ordered payloads or typed input fields, ranges/encoding, responder matching, lengths, byte order, scaling/units, optional fields, unknown bytes and padding       |
| Transport           | Bus/pins, rate, addressing/identifier width, verified request/reply routes, receive filtering, segmentation owner, flow control, buffering and timing             |
| Lifecycle           | Entry, prerequisite evaluation, action, pending/status, completion, cancellation, transport loss, exit and supported recovery; effect on persistent state         |
| Outcome             | Raw and decoded result, UI status, independently checked postcondition and distinction between failed, incomplete, unsupported and unknown                        |
| Support evidence    | Exact vehicle/ECU, adapter model/firmware/backend, feature version, date and outcome; no single global supported flag                                             |
| Reporting           | Observation IDs and provenance joining report fields to interpreted results and retained raw evidence                                                             |

For key and replacement workflows, additionally record existing-key assumptions, compatible key/remote type, registration capacity, retention or erasure of existing registrations, required credentials/entitlements, online dependency, supported VCI, and the documented recovery path. Preserve unknowns rather than inferring these from a generic success message. This audit contains no recovered key secrets, seed/key or PIN derivations, bypass, or completed live registration procedure.

For EPB and other stateful services, capture entry and exit separately. Closing Bluetooth is not proof that an ECU routine stopped. For reports, preserve scan date/type, pre/post distinction, missing/unsupported modules and partial results; a generated PDF is not proof of successful service execution.

## Evidence-to-port workflow

1. **Select an operation and freeze its inputs.** Identify the actual app/package version, selected vehicle/ECU profile and exact UI action. Hash the artifacts and retain the selection context.
2. **Trace static dispatch.** Follow the label or resource ID into the handler/data record and communication callback. Check whether an export is a function or an object slot. A name match is a lead, not a completed trace; mangled `EPb` can mean pointer-to-bool.
3. **Recover conditions and outcomes.** Resolve prompt text, measured-state checks, availability filters, typed inputs, response interpretation, progress, success, failure and cancellation. Keep the operation's effect separate from its function return code.
4. **Capture the whole selected workflow when validation is authorized and appropriate.** Correlate UI actions, callbacks, ordered connector messages, timestamps, adapter state and displayed results. Preserve entry/progress/completion/error occurrences; repeated application-log entries are not automatically repeated wire transmissions.
5. **Resolve the transport envelope.** Remove only framing whose ownership, lengths and checksums are established. Preserve originals. Distinguish ThinkDiag selectors, encoded endpoints, diagnostic bytes, CAN headers, PCI and padding. A reply ID does not determine a request ID by default.
6. **Write an implementation-neutral feature definition.** Describe applicability, inputs, exact transaction matching, negative/pending responses, timing, required session/access, state transitions and outcome checks using the capture contract above.
7. **Qualify the adapter independently.** Use the [per-function compatibility requirements](adapter-compatibility.md#per-function-requirements). The current MX is the first test reader; other readers qualify through demonstrated capabilities, not brand or ELM identity strings.
8. **Verify interpretation offline, then validate the named feature.** Saved-evidence and malformed-response fixtures establish decoder behavior. Hardware evidence must separately establish the selected feature on a named ECU/adapter with recorded prerequisites. A timeout retains its context and does not alone prove unsupported behavior.
9. **Promote only the demonstrated claim.** Track separate states such as declared, label-linked, handler/data-linked, protocol-understood, applicability-verified and physically validated. Keep open gaps alongside the definition.

The diagnostic definition owns vehicle semantics; the transaction engine owns sequencing and response matching; the adapter backend owns its command language and framing setup; the connection transport owns sockets/device access and cleanup. The report layer consumes interpreted observations rather than decoding raw ECU bytes again. See [ownership boundaries](adapter-compatibility.md#ownership-boundaries).

## Current gaps and capture priorities

- **EPB:** Link the explicit start/finish/release labels to the correct service data record and installed ECU, then resolve prerequisite and exit text. Generic work-support code already filters features by profile/state.
- **Keys:** Resolve true cloning first, all-keys-lost coverage second, and spare registration third. Capture the exact selected profile and visible function/accessory requirements before naming the two registration variants. Preserve approved access/VCI requirements, key-retention effects, outcomes and recovery. Key-system diagnostic reads are a separate capability.
- **Service resources:** Language GGP and opaque service/menu/command resources remain unresolved. Saved disassembly of a handler does not decode every model-specific record it consumes.
- **Reports:** The refreshed 3.3.6 static pipeline is mapped. Obtain populated runtime output and validate UI reachability, formatting and partial/error cases; trace remaining upstream data producers and cloud contracts only for the intended parity scope. Local rendering/file sharing and online report viewing/link sharing are separate paths.
- **Other manufacturer packages:** Honda and Toyota inventory does not establish the Nissan workflows, and Nissan progress does not establish feature parity for those brands.
- **Product integration:** Radar, dashcam, maps and Android Auto remain separate evidence and platform workstreams. ThinkDiag transport success does not resolve them.

## Local evidence map

These links target ignored files in this checkout. They work only where the corresponding evidence collection exists; **a clone does not include them**. [local-research-index.json](local-research-index.json) records selected paths, sizes and SHA-256 hashes. It is an index, not a complete archive or a claim that every old entry is current.

| Evidence                                                                                                                           | Scope                                                                                                   |
| ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| [Transport handoff](../../.cache/vehicle-tools/thinkdiag/service-report-audit/porting-transport.md)                                | Completed generic baseline, optional-phase implementation/deployment history and transport ownership    |
| [Vehicle baseline summary](../../.cache/vehicle-tools/mx-identity-probe/vehicle-read-1-summary.json)                               | Completed 15-exchange run and transcript hashes                                                         |
| [Saved ignition/pedal prompt](../../.cache/vehicle-tools/thinkdiag/live-2026-12-15/health-status.xml)                              | Exact app dialog; its trigger and ECU meaning remain unresolved                                         |
| [Nissan service audit](../../.cache/vehicle-tools/thinkdiag/service-report-audit/nissan-services.md)                               | Examined handlers, applicability limits and key/service distinctions                                    |
| [Service catalog](../../.cache/vehicle-tools/thinkdiag/service-report-audit/nissan-service-catalog.json)                           | Grouped labels, exact native references, source hashes and explicit unknowns                            |
| [Selected native provenance](../../.cache/vehicle-tools/thinkdiag/service-report-audit/nissan-native/instructions-provenance.json) | Artifact/REA/export binding for captured instruction bodies                                             |
| [VIN-read reference report](../../.cache/vehicle-tools/thinkdiag/live-2026-12-15/nissan-vin-reference/REPORT.md)                   | Correlated application-log read and native/session/address boundaries; raw identity retained separately |
| [Report/PDF audit](../../.cache/vehicle-tools/thinkdiag/service-report-audit/reports-pdf.md)                                       | Versioned findings and current renderer/dataflow coverage                                               |

Do not copy paid APKs, vendor binaries/source, credentials, raw VINs or private captures into tracked documentation. Preserve them in the local evidence collection with their existing provenance and access requirements.

## Future repository handoff

When the agreed feature research is complete, create the independent Android repository from implementation-neutral feature definitions, original product code, permissible dependencies, synthetic/anonymized fixtures and a manifest referencing the retained research evidence. Keep original observations and gaps traceable. Separating product source from research artifacts does not require concealing how a feature was derived or claiming unverified equivalence.

The handoff still requires Android implementation, hardware/backend integration, UX and Android Auto work, regression checks and controlled validation. New device variants or test failures may require follow-up research in this branch. Completion is assessed by the agreed capability contracts and unresolved dependencies, not by using every available tool or counting extracted symbols.
