# Car Debug Companion research fixture

Temporary Android fixture for communicating during a parked research session and querying the user's paired OBDLink MX Bluetooth. This is not the future app or a general-purpose adapter driver. The broader compatibility policy is [adapter-compatibility.md](../../adapter-compatibility.md). Its Android package remains `dev.tyler.research.mxidentity`, preserving the existing capture files when updated.

## Phone and laptop messages

The phone displays the latest laptop instruction, large buttons for fast/slow flashing blue, solid blue, no power, power cycled and ready, plus a free-text message box. Buttons report observations; they do not start a test or prove a Bluetooth connection. The adapter status line comes from the actual probe. Read identity and Stop test control the fixed probe locally. Draft notes and submitted events survive a restart; the foreground screen stays awake.

The existing authenticated wireless ADB connection carries messages through private app files. No server, account, Internet permission or cloud relay is added. Keep the phone app foreground and the laptop reachable. The assistant must actively call the bridge to receive replies. This helper cannot wake or resume an ended assistant turn. Replies remain on the phone when the link is unavailable.

- `assistant-inbox.json` holds the latest instruction; sending another replaces the current instruction. Wait for its `message_seen` event when display matters. That receipt establishes display, not human review.
- `companion-events.jsonl` retains timestamped user replies, message IDs and automatic probe events. Notes are data, never executable commands. An interrupted trailing record is retained and separated from subsequent records; malformed history remains explicitly reported.
- `assistant-link.json` records the last laptop poll and exact user-event IDs returned by the bridge. “Reached laptop” means that reply was retrieved, not that the assistant has acted on it. A later cursor alone cannot acknowledge skipped replies.

Run from the repository root with an explicitly selected phone (the Wi-Fi port can change):

```sh
python3 research/vehicle-companion/tools/mx-identity-probe/bridge.py \
  --adb /Users/tylermott/Library/Android/sdk/platform-tools/adb \
  --serial PHONE_ADDRESS:PORT send "Please report the blue light using a button."

python3 research/vehicle-companion/tools/mx-identity-probe/bridge.py \
  --adb /Users/tylermott/Library/Android/sdk/platform-tools/adb \
  --serial PHONE_ADDRESS:PORT receive --wait 45
```

Use `receive --after PREVIOUS_NEXT_CURSOR` for subsequent pages. `--limit` controls page size; `status` reads without acknowledging. Poll waits are bounded to 45 seconds and refresh the laptop heartbeat. Message text is passed as UTF-8 JSON on stdin through `adb shell -T`, with remote exit status preserved. Do not interpolate note text into a shell command. Agent callers should use structured process arguments or a quoted input file/script.

The bridge tests use a simulated ADB boundary and do not establish device behavior:

```sh
python3 -m unittest discover -s research/vehicle-companion/tools/mx-identity-probe -p test_bridge.py -v
```

On 2026-12-15, 14 bridge tests passed. Separately, the updated signed APK was installed on the Pixel 10 Pro XL: genuine fast-flashing, slow-flashing and ready-button replies reached the laptop; correlated receipts and a UI snapshot established instruction display; delivery status and retained messages survived an app restart and update. The original `exec-in`/`exec-out` transport incorrectly reported shell failures as success; it was replaced with `shell -T` and checked on the physical phone for exact stdin round trips and remote exit status. Local verification evidence is under `.cache/vehicle-tools/mx-identity-probe/companion-validation/`. The new Stop/retry controls have source review but no successful connected-adapter runtime validation yet. No ECU requests were added or sent for these messaging checks.

## Fixed identity test

Read identity opens secure Bluetooth RFCOMM SPP to exactly one bonded device named `OBDLink MX`. The only transmitted strings are `ATI`, `STDI`, `STI`, `STIX` and `STMFR`, each followed by one CR. There is no arbitrary command argument, ECU request, reset, firmware write, scan, Internet permission or background auto-connect. Unsupported commands remain original responses. It waits for a prompt before the next query and closes its owned socket on completion, timeout, Stop or leaving the foreground. Retry remains disabled until cleanup finishes.

A runtime Bluetooth-connect grant is required. Raw responses and exceptions are saved in the debuggable app's private files directory; they can be pulled with `adb exec-out run-as dev.tyler.research.mxidentity cat files/IDENTITY_FILE`. Logs may identify the adapter; keep them in ignored local evidence storage.

Build used existing Android SDK platform/build-tools36 and JDK17, without Gradle downloads. Local reproduction helper, APK, debug signing key and hash manifest are under `.cache/vehicle-tools/mx-identity-probe/`; never commit those binaries or the key. The fixed default debug signing password protects no production credential.

Four physical trials on 2026-12-15 found the unique paired MX but failed before connection completed. Android's Bluetooth dump records `PAGE_TIMEOUT(0x04)` for all four attempts, with no active classic ACL connection and no assigned RFCOMM channel. No query was transmitted. This establishes a remote paging failure, not an authentication error or proof that another app occupies the adapter. The user subsequently confirmed fast flashing after a brief Connect-button press, and the MX appeared in a fresh Android discovery list. Selecting that entry produced no new pairing dialog; the attempt after leaving discovery still timed out.

At that stage only pairing was observed, and the next proposed check was a physical power cycle with the Pixel nearby. Local transcripts and Bluetooth evidence are under `.cache/vehicle-tools/mx-identity-probe/`, with hashes in the numbered attempt summaries. No bond reset or socket-security change was attempted. Mac Bluetooth inventory returned no controller information, so it did not establish another host's connection state.

The fifth attempt, initiated by the user through the updated app on the same date, **completed all five identity queries** over secure RFCOMM. Replies were `ELM327 v1.3a`, `OBDLink MX BT r2.2`, `STN1151 v4.3.8`, `STN1151 v4.3.8 [2018.07.10]` and `ScanTool.net LLC`. The app disconnected after completion and relayed the results to the laptop. This establishes successful serial communication and the adapter's reported identity, not enhanced vehicle-function compatibility. The cause of the earlier paging failures remains unresolved. See local `identity-attempt-5-success.txt` and `attempt-5-summary.json`; no ECU requests were sent.

References: [Android Bluetooth permissions](https://developer.android.com/develop/connectivity/bluetooth/bt-permissions), [Android socket connection](https://developer.android.com/develop/connectivity/bluetooth/connect-bluetooth-devices), [OBDLink programming manual](https://www.scantool.net/scantool/downloads/682/obdlink_frpm_f.pdf) sections7.2 and8.4.
