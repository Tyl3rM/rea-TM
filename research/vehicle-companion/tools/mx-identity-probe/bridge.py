#!/usr/bin/env python3
"""Foreground research-app mailbox over an explicitly selected ADB connection.

This only moves JSON between the laptop and this fixture's private files. It does
not execute messages, operate an adapter, or wake/resume an assistant session.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from typing import Any

PACKAGE = "dev.tyler.research.mxidentity"
INBOX = "assistant-inbox.json"
EVENTS = "companion-events.jsonl"
LINK = "assistant-link.json"
KINDS = {"user_status", "user_note", "probe_status", "probe_log", "message_seen", "procedure_reply"}
SOURCES = {"user", "probe", "app"}
PROCEDURE_REPLIES = {"Step completed", "Please wait", "Cannot complete", "Stop mapping"}


class BridgeError(Exception):
    def __init__(self, code: str, message: str, recovery: str):
        super().__init__(message)
        self.code, self.message, self.recovery = code, message, recovery


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise BridgeError("invalid_arguments", message, "Run bridge.py --help for the supported commands.")


def nonempty_text(value: str) -> str:
    if not value.strip():
        raise argparse.ArgumentTypeError("must contain non-whitespace text")
    # Validate without changing the caller's quotes, spacing or line breaks.
    return value


@dataclass
class Adb:
    executable: str
    serial: str

    def _run(self, script: str, payload: bytes | None = None) -> subprocess.CompletedProcess:
        # shell -T uses the shell-v2 protocol: no PTY conversion and real remote
        # exit status. exec-in/out has different quoting and exit semantics.
        # Quote the fixed script; message contents travel only through stdin.
        args = [self.executable, "-s", self.serial, "shell", "-T", "run-as", PACKAGE,
                "sh", "-c", shlex.quote(script)]
        try:
            return subprocess.run(args, input=payload, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=12, check=False)
        except FileNotFoundError as exc:
            raise BridgeError("adb_missing", "ADB executable was not found.",
                              "Pass --adb with the installed Android platform-tools adb path.") from exc
        except subprocess.TimeoutExpired as exc:
            raise BridgeError("adb_timeout", "The selected phone did not finish the mailbox operation.",
                              "Check wireless debugging and the explicit --serial, then retry. Delivery may be unknown after a timed-out write.") from exc
        except OSError as exc:
            raise BridgeError("adb_launch_failed", "ADB could not be started.",
                              "Check the --adb executable and its permissions.") from exc

    def read(self, name: str) -> bytes | None:
        if name not in {INBOX, EVENTS, LINK}:
            raise ValueError("Unsupported private mailbox file")
        result = self._run(f'if [ -f files/{name} ]; then cat files/{name}; else exit 44; fi')
        if result.returncode == 44:
            return None
        self._require_success(result)
        return result.stdout

    def write_json(self, name: str, value: dict[str, Any]) -> None:
        if name not in {INBOX, LINK}:
            raise ValueError("Unsupported private mailbox destination")
        temporary = f"files/.{name}.{uuid.uuid4().hex}.tmp"
        destination = f"files/{name}"
        script = (f"mkdir -p files && cat > {temporary} && mv {temporary} {destination}; "
                  f"result=$?; rm -f {temporary}; exit $result")
        payload = (json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        result = self._run(script, payload)
        self._require_success(result)

    @staticmethod
    def _require_success(result: subprocess.CompletedProcess) -> None:
        if result.returncode:
            # Do not echo ambient ADB diagnostics: those can contain transport
            # credentials. The exact operation and selected serial are explicit.
            raise BridgeError("adb_operation_failed", f"ADB mailbox operation failed (exit {result.returncode}).",
                              "Check adb devices, reconnect the chosen phone, and confirm the debuggable research app is installed. Retry with that phone's --serial.")


def valid_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def parse_object(raw: bytes | None, name: str) -> dict[str, Any] | None:
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, ValueError) as exc:
        raise BridgeError("invalid_mailbox", f"The phone's {name} is not valid JSON.",
                          "Retain the private mailbox file for inspection; do not overwrite it merely to hide the error.") from exc
    if not isinstance(value, dict):
        raise BridgeError("invalid_mailbox", f"The phone's {name} is not a JSON object.",
                          "Inspect the app mailbox producer before retrying.")
    return value


def parse_events(raw: bytes | None) -> dict[str, Any]:
    data = raw or b""
    split = data.split(b"\n")
    pending = split.pop()
    events, invalid, ids = [], [], set()
    for number, line in enumerate(split, 1):
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                raise ValueError("Expected JSON object")
            if not valid_uuid(event.get("id")):
                raise ValueError("Invalid event ID")
            if event["id"] in ids:
                raise ValueError("Duplicate event ID")
            at = event.get("at_ms")
            if type(at) is not int or at < 0:
                raise ValueError("Invalid event timestamp")
            if event.get("kind") not in KINDS or event.get("source") not in SOURCES:
                raise ValueError("Unknown event kind or source")
            if not isinstance(event.get("value"), str):
                raise ValueError("Event value must be text")
            if "message_id" not in event or (event["message_id"] is not None and not valid_uuid(event["message_id"])):
                raise ValueError("Invalid message correlation ID")
            if event["kind"] == "procedure_reply":
                if event["source"] != "user" or event["message_id"] is None:
                    raise ValueError("Procedure reply requires user source and a correlated message ID")
                if event["value"] not in PROCEDURE_REPLIES:
                    raise ValueError("Unknown procedure reply value")
            ids.add(event["id"])
            events.append(event)
        except (ValueError, UnicodeDecodeError, TypeError) as exc:
            invalid.append({"line": number, "error": str(exc),
                            "sha256": hashlib.sha256(line).hexdigest()})
    return {"events": events, "invalid_records": invalid, "pending_line_bytes": len(pending),
            "snapshot_bytes": len(data), "source_exists": raw is not None}


def page(snapshot: dict[str, Any], after: str | None, limit: int) -> dict[str, Any]:
    events = snapshot["events"]
    positions = {event["id"]: i for i, event in enumerate(events)}
    state = "initial_history" if after is None else "found" if after in positions else "not_found"
    start = positions[after] + 1 if state == "found" else 0
    selected = events[start:start + limit]
    remaining = max(0, len(events) - start - len(selected))
    return {"events": selected, "next_cursor": selected[-1]["id"] if selected else after,
            "cursor_state": state, "history_before_snapshot": "unknown",
            "cursor_gap_unknown": state == "not_found", "remaining_events": remaining,
            "retained_event_count": len(events), "invalid_record_count": len(snapshot["invalid_records"]),
            "invalid_records": snapshot["invalid_records"][:10],
            "invalid_record_details_remaining": max(0, len(snapshot["invalid_records"]) - 10),
            "pending_line_bytes": snapshot["pending_line_bytes"], "snapshot_bytes": snapshot["snapshot_bytes"],
            "source_exists": snapshot["source_exists"], "source_file": f"files/{EVENTS}"}


def link_for(snapshot: dict[str, Any], returned: list[dict[str, Any]], previous: dict[str, Any] | None) -> dict[str, Any]:
    prior_id = previous.get("acknowledged_event_id") if previous else None
    if prior_id is not None and not valid_uuid(prior_id):
        raise BridgeError("invalid_acknowledgment", "The saved acknowledgment is not a valid event ID.",
                          "Inspect assistant-link.json before changing the delivery cursor.")
    receipts = previous.get("acknowledged_user_event_ids", []) if previous else []
    if not isinstance(receipts, list) or any(not valid_uuid(value) for value in receipts):
        raise BridgeError("invalid_user_receipts", "Saved user-event receipts must be an array of event UUIDs.",
                          "Inspect assistant-link.json before changing delivery receipts.")
    # A pagination cursor is not proof that earlier events were delivered.
    # Only explicit user events returned in a response add delivery receipts.
    user_ids = list(dict.fromkeys(receipts))
    seen = set(user_ids)
    for event in returned:
        if event["source"] == "user" and event["id"] not in seen:
            user_ids.append(event["id"])
            seen.add(event["id"])
    latest = returned[-1]["id"] if returned else prior_id
    positions = {event["id"]: i for i, event in enumerate(snapshot["events"])}
    if prior_id in positions and latest in positions and positions[prior_id] > positions[latest]:
        latest = prior_id
    return {"checked_at_ms": int(time.time() * 1000), "acknowledged_event_id": latest,
            "acknowledged_user_event_ids": user_ids}


def receive(adb: Adb, after: str | None, limit: int, wait_seconds: float) -> dict[str, Any]:
    deadline = time.monotonic() + wait_seconds
    while True:
        snapshot = parse_events(adb.read(EVENTS))
        result = page(snapshot, after, limit)
        previous = parse_object(adb.read(LINK), LINK)
        link = link_for(snapshot, result["events"], previous)
        adb.write_json(LINK, link)
        result.update(ok=not snapshot["invalid_records"], operation="receive", link=link,
                      assistant_session="active_polling_only")
        if result["events"] or result["cursor_gap_unknown"] or snapshot["invalid_records"] or time.monotonic() >= deadline:
            return result
        time.sleep(min(2, max(0, deadline - time.monotonic())))


def main(argv: list[str] | None = None) -> int:
    try:
        parser = Parser(description=__doc__)
        parser.add_argument("--serial", required=True, help="Explicit adb device serial or Wi-Fi address:port")
        parser.add_argument("--adb", default="adb", help="Existing adb executable")
        commands = parser.add_subparsers(dest="command", required=True)
        send = commands.add_parser("send", help="Replace the phone's latest assistant message")
        send.add_argument("text")
        prompt = commands.add_parser("prompt", help="Display one sourced procedure step and collect a correlated user reply")
        prompt.add_argument("text", type=nonempty_text)
        prompt.add_argument("--title", required=True, type=nonempty_text)
        prompt.add_argument("--source", required=True, type=nonempty_text)
        prompt.add_argument("--engine-state", choices=("off", "running", "unspecified"), default="unspecified")
        prompt.add_argument("--confirm-label", required=True, type=nonempty_text)
        receive_parser = commands.add_parser("receive", help="Read a page of retained phone events and acknowledge it")
        receive_parser.add_argument("--after", help="Event ID returned as next_cursor by the previous receive")
        receive_parser.add_argument("--limit", type=int, default=50, help="Maximum events delivered in this page (default: 50)")
        receive_parser.add_argument("--wait-seconds", "--wait", type=float, default=0, help="Wait up to 45 seconds, checking every two seconds")
        commands.add_parser("status", help="Read mailbox state without acknowledging events")
        args = parser.parse_args(argv)
        if not args.serial.strip():
            raise BridgeError("invalid_serial", "An explicit nonempty device serial is required.", "Use adb devices to identify the intended phone.")
        adb = Adb(args.adb, args.serial)
        if args.command in {"send", "prompt"}:
            message = {"id": str(uuid.uuid4()), "sent_at_ms": int(time.time() * 1000), "text": args.text}
            if args.command == "prompt":
                message["procedure_step"] = {"title": args.title, "source": args.source,
                                             "required_engine_state": args.engine_state,
                                             "confirmation_label": args.confirm_label}
            adb.write_json(INBOX, message)
            result = {"ok": True, "operation": args.command, "message": message,
                      "delivery": "written_to_phone_inbox", "display_confirmed": False}
        elif args.command == "receive":
            if args.limit < 1 or not 0 <= args.wait_seconds <= 45:
                raise BridgeError("invalid_receive_options", "--limit must be positive and --wait-seconds must be between 0 and 45.",
                                  "Use successive next_cursor pages and bounded waits to continue receiving.")
            if args.after is not None and not valid_uuid(args.after):
                raise BridgeError("invalid_cursor", "--after must be an event UUID.", "Use the next_cursor from the previous receive response.")
            result = receive(adb, args.after, args.limit, args.wait_seconds)
        else:
            snapshot = parse_events(adb.read(EVENTS))
            result = {"ok": not snapshot["invalid_records"], "operation": "status",
                      "inbox": parse_object(adb.read(INBOX), INBOX), "link": parse_object(adb.read(LINK), LINK),
                      "retained_event_count": len(snapshot["events"]),
                      "latest_event": snapshot["events"][-1] if snapshot["events"] else None,
                      "invalid_record_count": len(snapshot["invalid_records"]),
                      "pending_line_bytes": snapshot["pending_line_bytes"], "acknowledgment_changed": False,
                      "assistant_session": "active_polling_only"}
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 2
    except BridgeError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message, "recovery": exc.recovery}}))
        return 2
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": {"code": "cancelled", "message": "Mailbox wait cancelled.",
                                                 "recovery": "Resume with the last returned next_cursor; retained phone events remain available."}}))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
