# Adapter identity research fixture

Temporary Android fixture for the user's paired OBDLink MX Bluetooth. This is not the future app or a general-purpose adapter driver. The broader compatibility policy is [adapter-compatibility.md](../../adapter-compatibility.md).

One button opens secure Bluetooth RFCOMM SPP to exactly one bonded device named `OBDLink MX`. The only transmitted strings are `ATI`, `STDI`, `STI`, `STIX` and `STMFR`, each followed by one CR. There is no arbitrary command argument, ECU request, reset, firmware write, scan, Internet permission or background auto-connect. Unsupported commands remain original responses. It waits for a prompt before the next query and closes its socket on completion, timeout or destruction.

A runtime Bluetooth-connect grant is required. Raw responses and exceptions are saved in the debuggable app's private files directory; they can be pulled with `adb exec-out run-as dev.tyler.research.mxidentity cat files/IDENTITY_FILE`. Logs may identify the adapter; keep them in ignored local evidence storage.

Build used existing Android SDK platform/build-tools36 and JDK17, without Gradle downloads. Local reproduction helper, APK, debug signing key and hash manifest are under `.cache/vehicle-tools/mx-identity-probe/`; never commit those binaries or the key. The fixed default debug signing password protects no production credential.

Two physical trials on 2026-12-15 found the unique paired MX but failed before connection completed. Android's Bluetooth dump records `PAGE_TIMEOUT(0x04)` for both attempts, with no active classic ACL connection and no assigned RFCOMM channel. No query was transmitted. This establishes a remote paging failure, not an authentication error or proof that another app occupies the adapter. The user's report of blue and orange lights does not establish their blink state or connection owner.

Pairing is observed; firmware, hardware identity replies and vehicle compatibility remain unverified. Local transcripts and the second attempt's Bluetooth evidence are under `.cache/vehicle-tools/mx-identity-probe/`, with hashes in `attempt-2-summary.json`. The next check is the original MX's brief Connect-button press and Bluetooth LED state; no bond reset, socket-security change or vehicle request has been attempted. The app remains installed for the next controlled retry.

References: [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions), [Android socket connection](https://developer.android.com/develop/connectivity/bluetooth/connect-bluetooth-devices), [OBDLink programming manual](https://www.scantool.net/scantool/downloads/682/obdlink_frpm_f.pdf) sections7.2 and8.4.
