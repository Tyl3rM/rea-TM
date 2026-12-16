#!/usr/bin/env python3
"""Explicit, read-only ELM transaction harness over a caller-selected TCP relay.

This is an independent stdlib harness, not python-OBD. The Android relay owns
Bluetooth; this module owns CR/prompt transactions and standard PID decoding.
It cannot send arbitrary commands or run service modes. An explicit, reference-
gated Nissan VIN profile configures one route and attempts one identity read.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import socket
import time
from pathlib import Path
from typing import Any

SETUP_COMMANDS = (
    "ATI", "ATD", "ATE0", "ATL0", "ATS1", "ATH1", "ATCAF1", "ATCFC1",
    "ATAT1", "ATSTFF", "ATSP0",
)
ALLOWED_COMMANDS = frozenset((*SETUP_COMMANDS, "0100", "ATDPN", "010D", "010C", "0900", "0902",
                              "ATSH7E0", "ATCRA7E8", "2181"))
CAN_PROTOCOLS = {
    "6": {"id_bits": 11, "bit_rate": 500000},
    "7": {"id_bits": 29, "bit_rate": 500000},
    "8": {"id_bits": 11, "bit_rate": 250000},
    "9": {"id_bits": 29, "bit_rate": 250000},
}
ADAPTER_ERRORS = frozenset({
    "?", "NO DATA", "STOPPED", "UNABLE TO CONNECT", "BUS BUSY", "BUS ERROR",
    "CAN ERROR", "DATA ERROR", "BUFFER FULL", "OUT OF MEMORY", "FB ERROR",
    "LV RESET", "LP ALERT", "ACT ALERT", "FC RX TIMEOUT", "RX ERROR",
})


class ElmFailure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def response_lines(raw: bytes, command: str) -> dict[str, Any]:
    """Classify a completed prompt response, preserving unrecognized lines."""
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as error:
        raise ElmFailure("non_ascii_reply", "Adapter response is not ASCII; raw bytes are retained.") from error
    if not text.endswith(">") or text.count(">") != 1:
        raise ElmFailure("invalid_prompt", "Expected exactly one final prompt; raw response is retained.")
    lines = [line.strip() for line in re.split(r"[\r\n]+", text[:-1]) if line.strip()]
    data, echoes, notices, errors = [], [], [], []
    for line in lines:
        if line.replace(" ", "").upper() == command:
            echoes.append(line)
        elif line == "SEARCHING...":
            notices.append(line)
        elif line in ADAPTER_ERRORS or line.endswith("<DATA ERROR"):
            errors.append(line)
        else:
            data.append(line)
    return {"data_lines": data, "echoes": echoes, "notices": notices, "adapter_errors": errors}


class ElmSession:
    """One sequential prompt stream. An incomplete exchange makes it unusable."""
    def __init__(self, stream: socket.socket, *, max_response_bytes: int = 1024 * 1024):
        if max_response_bytes < 1:
            raise ValueError("max_response_bytes must be positive")
        self.stream = stream
        self.max_response_bytes = max_response_bytes
        self.exchanges: list[dict[str, Any]] = []
        self.usable = True

    def exchange(self, command: str, timeout: float = 10.0) -> dict[str, Any]:
        if command not in ALLOWED_COMMANDS:
            raise ElmFailure("command_not_allowed", "Only the fixed identity/setup/read-profile commands are available.")
        if not self.usable:
            raise ElmFailure("stream_unsynchronized", "A previous exchange did not finish cleanly; reconnect before another command.")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        wire = (command + "\r").encode("ascii")
        record: dict[str, Any] = {"command": command, "started_at_ms": time.time_ns() // 1000000,
                                  "tx_hex": wire.hex().upper(), "transmission": "not_attempted",
                                  "rx_hex": "", "prompt_received": False}
        self.exchanges.append(record)
        raw = bytearray()
        started = time.monotonic()
        try:
            self.stream.settimeout(timeout)
            record["transmission"] = "attempted_completion_unknown"
            self.stream.sendall(wire)
            record["transmission"] = "sent"
            deadline = started + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ElmFailure("prompt_timeout", "No complete adapter prompt before the response deadline.")
                self.stream.settimeout(remaining)
                chunk = self.stream.recv(min(4096, self.max_response_bytes - len(raw) + 1))
                if not chunk:
                    raise ElmFailure("stream_closed", "Relay closed before a complete prompt response.")
                raw.extend(chunk)
                if len(raw) > self.max_response_bytes:
                    raise ElmFailure("response_budget", "Reply exceeded the selected byte budget; increase --max-response-bytes after inspecting the retained partial response.")
                if b">" in chunk:
                    prompt = raw.index(ord(">"))
                    if raw[prompt + 1:].strip(b"\r\n \t"):
                        raise ElmFailure("bytes_after_prompt", "Unexpected bytes followed the prompt; retained without assigning them to another request.")
                    record["prompt_received"] = True
                    record["trailing_whitespace_hex"] = bytes(raw[prompt + 1:]).hex().upper()
                    record.update(response_lines(bytes(raw[:prompt + 1]), command))
                    return record
        except (socket.timeout, TimeoutError) as error:
            self.usable = False
            record["error"] = {"code": "prompt_timeout", "message": "No complete adapter prompt before the response deadline."}
            raise ElmFailure("prompt_timeout", record["error"]["message"]) from error
        except ElmFailure as error:
            self.usable = False
            record["error"] = {"code": error.code, "message": str(error)}
            raise
        except OSError as error:
            self.usable = False
            record["error"] = {"code": "transport_error", "message": str(error)}
            raise ElmFailure("transport_error", str(error)) from error
        finally:
            record["rx_hex"] = bytes(raw).hex().upper()
            record["elapsed_ms"] = round((time.monotonic() - started) * 1000, 3)

    def close(self) -> None:
        self.stream.close()
        self.usable = False


def parse_protocol(lines: list[str]) -> dict[str, Any]:
    if len(lines) != 1 or not re.fullmatch(r"A?[0-9A-C]", lines[0]):
        raise ElmFailure("unknown_protocol", "ATDPN did not return one recognized protocol token.")
    raw = lines[0]
    automatic = len(raw) == 2 and raw.startswith("A")
    code = raw[1:] if automatic else raw
    return {"raw": raw, "code": code, "automatic": automatic, **CAN_PROTOCOLS.get(code, {"id_bits": None, "bit_rate": None})}


def parse_can_line(line: str, id_bits: int) -> dict[str, Any]:
    """Parse ATH1/ATS1 classical CAN display, with optional explicit DLC."""
    tokens = line.split()
    header_count = 1
    if id_bits == 11 and tokens and re.fullmatch(r"[0-9A-Fa-f]{3}", tokens[0]):
        header = tokens[0]
    elif id_bits == 29 and tokens and re.fullmatch(r"[0-9A-Fa-f]{8}", tokens[0]):
        header = tokens[0]
    elif id_bits == 29 and len(tokens) >= 5 and all(re.fullmatch(r"[0-9A-Fa-f]{2}", token) for token in tokens[:4]):
        header = "".join(tokens[:4]); header_count = 4
    else:
        raise ElmFailure("unrecognized_can_header", "Response does not match the detected protocol's spaced CAN header format.")
    identifier = int(header, 16)
    if identifier >= 1 << id_bits:
        raise ElmFailure("can_id_out_of_range", "Response CAN ID exceeds the selected identifier width.")
    data_tokens = tokens[header_count:]
    dlc = None
    if data_tokens and re.fullmatch(r"[0-8]", data_tokens[0]):
        dlc = int(data_tokens.pop(0), 16)
    if not data_tokens or not all(re.fullmatch(r"[0-9A-Fa-f]{2}", token) for token in data_tokens):
        raise ElmFailure("invalid_can_data", "Response CAN data is not a sequence of complete bytes.")
    data = bytes.fromhex(" ".join(data_tokens))
    if len(data) > 8 or (dlc is not None and dlc != len(data)):
        raise ElmFailure("invalid_can_length", "Classical CAN byte count or explicit DLC is inconsistent.")
    frame = {"raw_line": line, "can_id": identifier, "can_id_hex": header.upper(), "id_bits": id_bits,
             "printed_dlc": dlc, "data_hex": data.hex(" ").upper(), "payload_hex": None, "padding_hex": None}
    pci_type = data[0] >> 4
    if pci_type == 1:
        if len(data) != 8:
            raise ElmFailure("invalid_first_frame_length", "Classical CAN first frame must contain eight data bytes.")
        length = ((data[0] & 15) << 8) | data[1]
        if length < 8:
            raise ElmFailure("invalid_first_frame_length", "First frame must declare a payload longer than a single frame.")
        frame.update(layout="first_frame", declared_payload_length=length, fragment_hex=data[2:].hex(" ").upper())
        return frame
    if pci_type == 2:
        if len(data) < 2:
            raise ElmFailure("empty_consecutive_frame", "Consecutive frame contains no payload bytes.")
        frame.update(layout="consecutive_frame", sequence_number=data[0] & 15, fragment_hex=data[1:].hex(" ").upper())
        return frame
    if pci_type != 0:
        frame["layout"] = "unsupported_pci_type"
        return frame
    length = data[0]
    if not 1 <= length <= 7 or length + 1 > len(data):
        raise ElmFailure("invalid_single_frame_length", "ISO-TP-shaped single frame has an inconsistent length.")
    frame.update(layout="single_frame", payload_hex=data[1:length + 1].hex(" ").upper(),
                 padding_hex=data[length + 1:].hex(" ").upper())
    return frame


def reassemble_can_lines(lines: list[str], id_bits: int) -> dict[str, Any]:
    """Reassemble observed response lines per CAN ID; never mix responders."""
    frames, messages, issues, incomplete = [], [], [], []
    active: dict[int, dict[str, Any]] = {}

    def unfinished(state, reason):
        incomplete.append({"can_id": state["can_id"], "can_id_hex": state["can_id_hex"],
                           "declared_payload_length": state["length"],
                           "received_payload_hex": bytes(state["bytes"]).hex(" ").upper(),
                           "frame_indices": state["indices"], "reason": reason})

    for line in lines:
        try:
            frame = parse_can_line(line, id_bits)
        except ElmFailure as error:
            issues.append({"raw_line": line, "code": error.code, "message": str(error)})
            continue
        index = len(frames); frames.append(frame)
        identifier = frame["can_id"]
        kind = frame["layout"]
        if kind in ("single_frame", "first_frame") and identifier in active:
            unfinished(active.pop(identifier), "New message interrupted unfinished response")
        if kind == "single_frame":
            messages.append({"can_id": identifier, "can_id_hex": frame["can_id_hex"], "id_bits": id_bits,
                             "payload_hex": frame["payload_hex"], "padding_hex": frame["padding_hex"],
                             "frame_indices": [index]})
        elif kind == "first_frame":
            active[identifier] = {"can_id": identifier, "can_id_hex": frame["can_id_hex"],
                                  "length": frame["declared_payload_length"],
                                  "bytes": bytearray.fromhex(frame["fragment_hex"]),
                                  "next_sequence": 1, "indices": [index]}
        elif kind == "consecutive_frame":
            state = active.get(identifier)
            if state is None:
                issues.append({"raw_line": line, "code": "orphan_consecutive_frame", "message": "No preceding first frame from this CAN ID."})
                continue
            if frame["sequence_number"] != state["next_sequence"]:
                unfinished(active.pop(identifier), "Consecutive-frame sequence mismatch")
                issues.append({"raw_line": line, "code": "sequence_mismatch", "message": "Consecutive-frame sequence does not match this responder."})
                continue
            chunk = bytes.fromhex(frame["fragment_hex"])
            remaining = state["length"] - len(state["bytes"])
            if remaining > 7 and len(chunk) != 7:
                unfinished(active.pop(identifier), "Short nonfinal consecutive frame")
                issues.append({"raw_line": line, "code": "short_nonfinal_frame", "message": "A nonfinal consecutive frame did not contain seven payload bytes."})
                continue
            if remaining <= 7 and len(chunk) < remaining:
                unfinished(active.pop(identifier), "Truncated final consecutive frame")
                issues.append({"raw_line": line, "code": "truncated_final_frame", "message": "Final frame did not contain its remaining declared bytes."})
                continue
            state["bytes"].extend(chunk[:remaining]); state["indices"].append(index)
            state["next_sequence"] = (state["next_sequence"] + 1) & 15
            if len(state["bytes"]) == state["length"]:
                messages.append({"can_id": identifier, "can_id_hex": state["can_id_hex"], "id_bits": id_bits,
                                 "payload_hex": bytes(state["bytes"]).hex(" ").upper(),
                                 "padding_hex": chunk[remaining:].hex(" ").upper(), "frame_indices": state["indices"]})
                del active[identifier]
        else:
            issues.append({"raw_line": line, "code": "unsupported_pci_type", "message": "Frame is not a diagnostic SF/FF/CF response."})
    for state in active.values():
        unfinished(state, "Response ended before declared payload was complete")
    return {"frames": frames, "messages": messages, "issues": issues, "incomplete_messages": incomplete}


def decode_vehicle_info(lines: list[str], pid: int, id_bits: int) -> dict[str, Any]:
    if pid not in (0, 2):
        raise ValueError("Only Mode09 support and VIN reads are implemented")
    assembly = reassemble_can_lines(lines, id_bits)
    matched, negatives, unmatched, invalid = [], [], [], []
    for message in assembly["messages"]:
        payload = bytes.fromhex(message["payload_hex"])
        if payload[:2] == b"\x7F\x09" and len(payload) == 3:
            negatives.append({**message, "negative_response_code": payload[2]}); continue
        if payload[:2] != bytes((0x49, pid)):
            unmatched.append(message); continue
        if pid == 0 and len(payload) == 6:
            bitmap = int.from_bytes(payload[2:], "big")
            matched.append({**message, "bitmap_hex": payload[2:].hex().upper(),
                            "supported_pids": [number for number in range(1, 33) if bitmap & (1 << (32 - number))]})
        elif pid == 2 and len(payload) == 20 and payload[2] == 1:
            try:
                vin = payload[3:].decode("ascii")
            except UnicodeDecodeError:
                vin = ""
            if re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
                matched.append({**message, "vin": vin, "data_item_count": 1})
            else:
                invalid.append({**message, "code": "invalid_vin_characters"})
        else:
            invalid.append({**message, "code": "unexpected_vehicle_info_layout"})
    return {"pid": pid, "assembly": assembly, "matched": matched, "negative_responses": negatives,
            "unmatched_messages": unmatched, "invalid_messages": invalid}


def decode_pid_reply(lines: list[str], pid: int, id_bits: int) -> dict[str, Any]:
    """Match service+PID for each observed responder; never derive request IDs."""
    matched, negatives, unmatched, invalid = [], [], [], []
    lengths = {0: 6, 0x0C: 4, 0x0D: 3}
    if pid not in lengths:
        raise ValueError("Only PID00, speed and RPM have decoders")
    for line in lines:
        try:
            frame = parse_can_line(line, id_bits)
            if frame["payload_hex"] is None:
                unmatched.append(frame); continue
            payload = bytes.fromhex(frame["payload_hex"])
            if payload[:2] == b"\x7F\x01" and len(payload) == 3:
                frame["negative_response_code"] = payload[2]; negatives.append(frame); continue
            if payload[:2] != bytes((0x41, pid)):
                unmatched.append(frame); continue
            if len(payload) != lengths[pid]:
                raise ElmFailure("invalid_pid_length", "Positive response payload length does not match this PID.")
            if pid == 0:
                bitmap = int.from_bytes(payload[2:], "big")
                frame["supported_pids"] = [number for number in range(1, 33) if bitmap & (1 << (32 - number))]
                frame["bitmap_hex"] = payload[2:].hex().upper()
            elif pid == 0x0D:
                frame.update(value=payload[2], unit="km/h")
            else:
                frame.update(value=int.from_bytes(payload[2:], "big") / 4.0, unit="rpm")
            matched.append(frame)
        except ElmFailure as error:
            invalid.append({"raw_line": line, "code": error.code, "message": str(error)})
    return {"pid": pid, "matched": matched, "negative_responses": negatives,
            "unmatched_frames": unmatched, "invalid_lines": invalid}


def require_clean(record: dict[str, Any]) -> None:
    if record["adapter_errors"]:
        raise ElmFailure("adapter_error", "Adapter reported: " + "; ".join(record["adapter_errors"]))


def load_nissan_vin_reference(path: Path) -> dict[str, Any]:
    """Validate the captured identity only; no commands or route come from JSON."""
    try:
        raw = path.read_bytes()
        document = json.loads(raw)
        transactions = document["transactions"]
        identities = set()
        evidence = []
        for transaction in transactions:
            if transaction["diagnostic_request_hex"] != "21 81":
                continue
            for candidate in transaction["response_candidates"]:
                payload = bytes.fromhex(candidate["diagnostic_payload_hex"])
                vin = candidate["vin"]
                if (not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin)
                        or payload != b"\x61\x81" + vin.encode("ascii") + b"\0\0"
                        or candidate["declared_diagnostic_length"] != len(payload)):
                    raise ValueError("Reference VIN payload or length is inconsistent")
                identities.add(vin)
                evidence.append({"request_source_lines": transaction.get("request_source_lines"),
                                 "response_source_lines": candidate.get("source_lines"),
                                 "diagnostic_payload_hex": candidate["diagnostic_payload_hex"]})
        if len(identities) != 1:
            raise ValueError("Reference must identify exactly one VIN from a 21 81 transaction")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise ElmFailure("invalid_nissan_reference", str(error)) from error
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(),
            "vin": identities.pop(), "source_status": document.get("status"),
            "source": document.get("source"), "evidence": evidence,
            "limitations": ["Identity reference from an app-written log; not proof of CAN addressing or ECU session state."]}


def decode_nissan_vin(lines: list[str], expected_vin: str) -> dict[str, Any]:
    assembly = reassemble_can_lines(lines, 11)
    matched, negatives, unmatched, invalid = [], [], [], []
    for message in assembly["messages"]:
        payload = bytes.fromhex(message["payload_hex"])
        if payload[:2] == b"\x7F\x21" and len(payload) == 3:
            negatives.append({**message, "negative_response_code": payload[2]}); continue
        if payload[:2] != b"\x61\x81":
            unmatched.append(message); continue
        if len(payload) not in (19, 21) or payload[19:] not in (b"", b"\0\0"):
            invalid.append({**message, "code": "unexpected_nissan_vin_layout"}); continue
        try:
            vin = payload[2:19].decode("ascii")
        except UnicodeDecodeError:
            vin = ""
        if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", vin):
            invalid.append({**message, "code": "invalid_vin_characters"}); continue
        matched.append({**message, "vin": vin, "matches_reference": vin == expected_vin,
                        "bytes_after_vin_hex": payload[19:].hex(" ").upper()})
    return {"assembly": assembly, "matched": matched, "negative_responses": negatives,
            "unmatched_messages": unmatched, "invalid_messages": invalid}


def run_nissan_vin_read(session: ElmSession, result: dict[str, Any], reference: dict[str, Any]) -> None:
    route = {"configured_request_id": "7E0", "configured_receive_filter": "7E8",
             "independent_wire_capture": False, "diagnostic_session_change_sent": False,
             "reference": reference, "status": "prerequisites_unverified"}
    result["nissan_vin_read"] = route
    if result["protocol"]["code"] != "6":
        raise ElmFailure("nissan_protocol_mismatch", "This fixed profile requires observed ISO15765 11-bit CAN at 500 kbit/s.")
    speed = next((r.get("decoded") for r in result["vehicle_requests"] if r["command"] == "010D"), None)
    if not speed or not speed["matched"] or any(frame["value"] != 0 for frame in speed["matched"]):
        raise ElmFailure("nissan_stationary_unverified", "A valid zero-speed response is required before this optional identity test.")
    standard = next((r.get("decoded") for r in result["vehicle_requests"] if r["command"] == "0902"), None)
    if not standard or not standard["matched"] or any(message["vin"] != reference["vin"] for message in standard["matched"]):
        raise ElmFailure("nissan_reference_mismatch", "Standard VIN is absent or differs from the selected reference; no addressed commands sent.")
    route["status"] = "configuring_adapter_route"
    for command in ("ATSH7E0", "ATCRA7E8"):
        reply = session.exchange(command)
        require_clean(reply)
        if reply["data_lines"] != ["OK"]:
            raise ElmFailure("route_setup_not_accepted", command + " did not return exactly OK.")
    control = {"command": "0100", "purpose": "fixed_route_control", "exchange_index": len(session.exchanges)}
    result["vehicle_requests"].append(control)
    reply = session.exchange("0100")
    decoded = decode_pid_reply(reply["data_lines"], 0, 11)
    control["decoded"] = decoded
    require_clean(reply)
    if (not decoded["matched"] or decoded["invalid_lines"] or decoded["negative_responses"]
            or decoded["unmatched_frames"] or any(frame["can_id"] != 0x7E8 for frame in decoded["matched"])):
        raise ElmFailure("nissan_route_control_unverified", "Addressed standard control did not yield only valid PID00 responses from 7E8.")
    route["status"] = "control_matched_attempting_identity_read"
    request = {"command": "2181", "purpose": "nissan_vin_identity_read_once", "exchange_index": len(session.exchanges)}
    result["vehicle_requests"].append(request)
    reply = session.exchange("2181")
    decoded = decode_nissan_vin(reply["data_lines"], reference["vin"])
    request["decoded"] = decoded
    route["decoded"] = decoded
    require_clean(reply)
    if (not decoded["matched"] or decoded["invalid_messages"] or decoded["negative_responses"]
            or decoded["unmatched_messages"] or decoded["assembly"]["issues"]
            or decoded["assembly"]["incomplete_messages"]
            or any(message["can_id"] != 0x7E8 or not message["matches_reference"] for message in decoded["matched"])):
        raise ElmFailure("nissan_identity_unverified", "Identity response is negative, incomplete, unexpected, or differs from the reference; no retry or session change.")
    route["status"] = "identity_matched_on_configured_route"
    route["observed_response_ids"] = sorted({message["can_id_hex"] for message in decoded["matched"]})


def run_standard_reads(session: ElmSession, *, include_vin: bool = False,
                       nissan_vin_reference: dict[str, Any] | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": False, "implementation": "stdlib-elm-harness-not-python-OBD",
                              "vehicle_requests": [], "exchanges": session.exchanges,
                              "limitations": ["Only explicitly selected diagnostic reads are covered; no dealer-level feature parity established.",
                                              "Adapter-managed request headers and PCI; no physical request CAN ID measured by this harness.",
                                              "No diagnostic-session change is sent; the ECU's existing session is not established."]}
    try:
        if nissan_vin_reference is not None and not include_vin:
            raise ElmFailure("nissan_requires_standard_vin", "Select include_vin before the optional Nissan identity comparison.")
        for command in SETUP_COMMANDS:
            reply = session.exchange(command)
            require_clean(reply)
            if command != "ATI" and reply["data_lines"] != ["OK"]:
                raise ElmFailure("setup_not_accepted", command + " did not return exactly OK; no further commands sent.")
            if command == "ATI":
                if not reply["data_lines"]:
                    raise ElmFailure("missing_adapter_identity", "ATI returned no identity text.")
                result["adapter_identity_lines"] = reply["data_lines"]
        result["vehicle_requests"].append({"command": "0100", "exchange_index": len(session.exchanges)})
        supported = session.exchange("0100", timeout=30)
        require_clean(supported)
        protocol_reply = session.exchange("ATDPN")
        require_clean(protocol_reply)
        protocol = parse_protocol(protocol_reply["data_lines"])
        result["protocol"] = protocol
        if protocol["id_bits"] is None:
            raise ElmFailure("protocol_not_implemented", "Observed protocol is retained; this bounded harness only decodes ISO15765 CAN protocols6–9.")
        support = decode_pid_reply(supported["data_lines"], 0, protocol["id_bits"])
        result["supported_pid_reply"] = support
        if not support["matched"] or support["invalid_lines"]:
            raise ElmFailure("support_response_unverified", "PID00 response is missing or malformed; no additional vehicle requests sent.")
        for pid in (0x0D, 0x0C):
            responders = [frame["can_id_hex"] for frame in support["matched"] if pid in frame["supported_pids"]]
            if not responders:
                result["vehicle_requests"].append({"command": f"01{pid:02X}", "status": "not_sent_support_not_advertised"})
                continue
            request = {"command": f"01{pid:02X}", "exchange_index": len(session.exchanges),
                       "support_advertised_by": responders}
            result["vehicle_requests"].append(request)
            reply = session.exchange(f"01{pid:02X}")
            decoded = decode_pid_reply(reply["data_lines"], pid, protocol["id_bits"])
            request["decoded"] = decoded
            require_clean(reply)
            if decoded["invalid_lines"] or not decoded["matched"]:
                raise ElmFailure("pid_response_unverified", "Requested PID had no valid matching reply or a malformed line; stopping.")
            if pid == 0x0D and any(frame["value"] != 0 for frame in decoded["matched"]):
                raise ElmFailure("vehicle_speed_nonzero", "A responder reports nonzero speed; stop this stationary test before the RPM query.")
        if include_vin:
            for pid in (0, 2):
                if pid == 2 and not any(2 in message["supported_pids"] for message in result["vehicle_info_support"]["matched"]):
                    result["vehicle_requests"].append({"command": "0902", "status": "not_sent_support_not_advertised"})
                    break
                request = {"command": f"09{pid:02X}", "exchange_index": len(session.exchanges)}
                result["vehicle_requests"].append(request)
                reply = session.exchange(request["command"])
                decoded = decode_vehicle_info(reply["data_lines"], pid, protocol["id_bits"])
                request["decoded"] = decoded
                require_clean(reply)
                if (not decoded["matched"] or decoded["invalid_messages"] or decoded["assembly"]["issues"]
                        or decoded["assembly"]["incomplete_messages"]):
                    raise ElmFailure("vehicle_info_unverified", "Vehicle-info reply is missing, malformed or incomplete; stopping.")
                if pid == 0:
                    result["vehicle_info_support"] = decoded
        if nissan_vin_reference is not None:
            run_nissan_vin_read(session, result, nissan_vin_reference)
        result["ok"] = True
    except ElmFailure as error:
        result["error"] = {"code": error.code, "message": str(error)}
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Explicit local ADB-forward endpoint")
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--output", type=Path, help="Save the complete JSON transcript at this caller-selected path")
    parser.add_argument("--max-response-bytes", type=int, default=1024 * 1024)
    parser.add_argument("--include-vin", action="store_true", help="After baseline reads, explicitly request Mode09 support and supported VIN")
    parser.add_argument("--nissan-vin-reference", type=Path, help="Explicitly test 21 81 once on fixed 7E0/7E8 route after matching standard VIN; requires --include-vin")
    args = parser.parse_args(argv)
    try:
        if not ipaddress.ip_address(args.host).is_loopback:
            parser.error("This fixture accepts a loopback ADB-forward endpoint only.")
    except ValueError:
        parser.error("--host must be a loopback IP address, not a hostname.")
    if not 1 <= args.port <= 65535 or args.max_response_bytes < 1:
        parser.error("Choose a valid port and positive response-byte budget.")
    if args.nissan_vin_reference and not args.include_vin:
        parser.error("--nissan-vin-reference requires --include-vin.")
    session = None
    try:
        reference = load_nissan_vin_reference(args.nissan_vin_reference) if args.nissan_vin_reference else None
        stream = socket.create_connection((args.host, args.port), timeout=10)
        session = ElmSession(stream, max_response_bytes=args.max_response_bytes)
        result = run_standard_reads(session, include_vin=args.include_vin, nissan_vin_reference=reference)
    except ElmFailure as error:
        result = {"ok": False, "error": {"code": error.code, "message": str(error)}, "exchanges": []}
    except OSError as error:
        result = {"ok": False, "error": {"code": "connection_failed", "message": str(error)}, "exchanges": []}
    finally:
        if session is not None:
            session.close()
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(rendered)
    print(rendered, end="")
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
