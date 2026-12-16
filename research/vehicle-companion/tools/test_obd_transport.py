"""Protocol-boundary checks with an actual local socket; no vehicle access."""
import socket
import json
import tempfile
import threading
import unittest
from pathlib import Path

from obd_transport import (
    ALLOWED_COMMANDS, SETUP_COMMANDS, ElmFailure, ElmSession, decode_pid_reply,
    parse_can_line, parse_protocol, response_lines, run_standard_reads,
    reassemble_can_lines, decode_vehicle_info,
    load_nissan_vin_reference, decode_nissan_vin,
)


class ScriptedAdapter:
    def __init__(self, replies):
        self.client, self.server = socket.socketpair()
        self.replies = replies
        self.commands = []
        self.error = None
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        try:
            self.server.settimeout(2)
            buffer = bytearray()
            for expected, chunks in self.replies:
                while b"\r" not in buffer:
                    chunk = self.server.recv(4096)
                    if not chunk:
                        return
                    buffer.extend(chunk)
                end = buffer.index(13)
                command = bytes(buffer[:end]).decode("ascii")
                del buffer[:end + 1]
                self.commands.append(command)
                if command != expected:
                    raise AssertionError((command, expected))
                for chunk in chunks:
                    self.server.sendall(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self.error = error
        finally:
            self.server.close()

    def finish(self):
        self.client.close()
        self.thread.join(timeout=3)
        if self.thread.is_alive():
            raise AssertionError("Socket fixture did not finish")
        if self.error:
            raise self.error


def setup_replies():
    return [(command, [(b"ATI\rELM327 v1.3a\r\r>" if command == "ATI" else b"OK\r>")])
            for command in SETUP_COMMANDS]


class TranscriptTests(unittest.TestCase):
    def test_literal_readonly_allowlist_and_injection_refusal(self):
        self.assertEqual(ALLOWED_COMMANDS, frozenset([
            "ATI", "ATD", "ATE0", "ATL0", "ATS1", "ATH1", "ATCAF1", "ATCFC1",
            "ATAT1", "ATSTFF", "ATSP0", "0100", "ATDPN", "010D", "010C", "0900", "0902",
            "ATSH7E0", "ATCRA7E8", "2181",
        ]))
        left, right = socket.socketpair()
        session = ElmSession(left)
        for command in ("04", "ATSH7E1", "0100\r04", "", "01001", "STPXh:7E0,d:1003", "10C0", "1001"):
            with self.subTest(command=command), self.assertRaises(ElmFailure):
                session.exchange(command)
        self.assertEqual(session.exchanges, [])
        right.setblocking(False)
        with self.assertRaises(BlockingIOError):
            right.recv(1)
        session.close(); right.close()

    def test_real_socket_fragmented_prompt_preserves_raw_bytes(self):
        reply = b"0100\rSEARCHING...\r7E8 06 41 00 BE 3F A8 13\r>"
        fixture = ScriptedAdapter([("0100", [bytes([byte]) for byte in reply])])
        session = ElmSession(fixture.client)
        record = session.exchange("0100")
        self.assertEqual(record["rx_hex"], reply.hex().upper())
        self.assertEqual(record["echoes"], ["0100"])
        self.assertEqual(record["notices"], ["SEARCHING..."])
        self.assertEqual(record["data_lines"], ["7E8 06 41 00 BE 3F A8 13"])
        self.assertTrue(record["prompt_received"])
        fixture.finish()

    def test_disconnect_retains_partial_and_prevents_followup(self):
        fixture = ScriptedAdapter([("0100", [b"7E8 06 41 00"])])
        session = ElmSession(fixture.client)
        with self.assertRaises(ElmFailure) as caught:
            session.exchange("0100")
        self.assertEqual(caught.exception.code, "stream_closed")
        self.assertEqual(session.exchanges[0]["rx_hex"], b"7E8 06 41 00".hex().upper())
        with self.assertRaises(ElmFailure) as caught:
            session.exchange("010C")
        self.assertEqual(caught.exception.code, "stream_unsynchronized")
        self.assertEqual(fixture.commands, ["0100"])
        fixture.finish()

    def test_extra_prompt_and_resource_stop_do_not_discard_raw_evidence(self):
        for raw, budget, code in [(b"OK\r>unexpected", 1024, "bytes_after_prompt"),
                                  (b"123456789", 5, "response_budget")]:
            fixture = ScriptedAdapter([("ATI", [raw])])
            session = ElmSession(fixture.client, max_response_bytes=budget)
            with self.assertRaises(ElmFailure) as caught:
                session.exchange("ATI")
            self.assertEqual(caught.exception.code, code)
            self.assertFalse(session.usable)
            self.assertTrue(session.exchanges[0]["rx_hex"])
            fixture.finish()

    def test_timeout_records_attempt_and_prevents_reuse(self):
        left, right = socket.socketpair()
        session = ElmSession(left)
        with self.assertRaises(ElmFailure) as caught:
            session.exchange("ATI", timeout=.01)
        self.assertEqual(caught.exception.code, "prompt_timeout")
        self.assertEqual(right.recv(4), b"ATI\r")
        self.assertEqual(session.exchanges[0]["transmission"], "sent")
        self.assertFalse(session.usable)
        session.close(); right.close()


class DecoderTests(unittest.TestCase):
    def test_detected_protocol_width_not_guessed_from_vehicle(self):
        self.assertEqual(parse_protocol(["A6"]), {"raw": "A6", "code": "6", "automatic": True, "id_bits": 11, "bit_rate": 500000})
        self.assertEqual(parse_protocol(["7"])["id_bits"], 29)
        self.assertIsNone(parse_protocol(["A3"])["id_bits"])
        for lines in ([], ["A6", "6"], ["AUTO"], ["A"]):
            if lines == ["A"]:
                self.assertIsNone(parse_protocol(lines)["id_bits"])
            else:
                with self.assertRaises(ElmFailure):
                    parse_protocol(lines)

    def test_single_frame_header_padding_dlc_and_29bit(self):
        first = parse_can_line("7E8 8 04 41 0C 0B B8 00 00 00", 11)
        self.assertEqual(first["payload_hex"], "41 0C 0B B8")
        self.assertEqual(first["padding_hex"], "00 00 00")
        self.assertEqual(first["printed_dlc"], 8)
        for text in ["18DAF110 03 41 0D 00", "18 DA F1 10 03 41 0D 00"]:
            self.assertEqual(parse_can_line(text, 29)["can_id"], 0x18DAF110)
        for text in ["FFF 03 41 0D 00", "7E8 8 03 41 0D 00", "7E8 07 41 0D 00", "7E8 XX 41 0D 00"]:
            with self.assertRaises(ElmFailure):
                parse_can_line(text, 11)

    def test_pid_matching_preserves_negative_unmatched_and_units(self):
        value = decode_pid_reply(["7E8 04 41 0C 0B B8", "7E9 03 41 0D 00", "7EA 03 7F 01 12"], 0x0C, 11)
        self.assertEqual(value["matched"][0]["value"], 750.0)
        self.assertEqual(value["matched"][0]["unit"], "rpm")
        self.assertEqual(value["negative_responses"][0]["negative_response_code"], 0x12)
        self.assertEqual(len(value["unmatched_frames"]), 1)
        value = decode_pid_reply(["7E8 03 41 0D 00"], 0x0D, 11)
        self.assertEqual(value["matched"][0]["value"], 0)
        self.assertEqual(value["matched"][0]["unit"], "km/h")

    def test_malformed_and_multiframe_not_falsely_decoded(self):
        value = decode_pid_reply(["7E8 10 14 49 02 01 31 47 31", "7E8 03 41 0C 00", "garbage"], 0x0C, 11)
        self.assertEqual(value["matched"], [])
        self.assertEqual(len(value["unmatched_frames"]), 1)
        self.assertEqual(len(value["invalid_lines"]), 2)


class SocketPlanCase(unittest.TestCase):
    def run_fixture(self, replies, **options):
        fixture = ScriptedAdapter(replies)
        session = ElmSession(fixture.client)
        try:
            result = run_standard_reads(session, **options)
        finally:
            fixture.finish()
        return result, fixture.commands


class PlanTests(SocketPlanCase):
    def test_complete_plan_has_exact_three_vehicle_requests(self):
        replies = setup_replies() + [
            ("0100", [b"SEARCHING...\r7E8 06 41 00 BE 3F A8 13\r>"]),
            ("ATDPN", [b"A6\r>"]), ("010D", [b"7E8 03 41 0D 00\r>"]),
            ("010C", [b"7E8 04 41 0C 0B B8\r>"]),
        ]
        result, commands = self.run_fixture(replies)
        self.assertTrue(result["ok"], result)
        self.assertEqual([c for c in commands if c.startswith("01")], ["0100", "010D", "010C"])
        self.assertEqual(result["vehicle_requests"][-1]["decoded"]["matched"][0]["value"], 750)
        self.assertEqual(result["protocol"]["code"], "6")

    def test_no_advertised_support_skips_speed_and_rpm(self):
        result, commands = self.run_fixture(setup_replies() + [
            ("0100", [b"7E8 06 41 00 00 00 00 00\r>"]), ("ATDPN", [b"A6\r>"]),
        ])
        self.assertTrue(result["ok"])
        self.assertNotIn("010D", commands); self.assertNotIn("010C", commands)
        self.assertEqual(result["vehicle_requests"][-1]["status"], "not_sent_support_not_advertised")

    def test_moving_speed_stops_before_rpm(self):
        result, commands = self.run_fixture(setup_replies() + [
            ("0100", [b"7E8 06 41 00 BE 3F A8 13\r>"]), ("ATDPN", [b"A6\r>"]),
            ("010D", [b"7E8 03 41 0D 01\r>"]),
        ])
        self.assertEqual(result["error"]["code"], "vehicle_speed_nonzero")
        self.assertNotIn("010C", commands)

    def test_setup_rejection_stops_without_vehicle_commands(self):
        result, commands = self.run_fixture([("ATI", [b"ELM327\r>"]), ("ATD", [b"?\r>"])])
        self.assertFalse(result["ok"])
        self.assertEqual(commands, ["ATI", "ATD"])
        self.assertEqual(result["vehicle_requests"], [])

    def test_vin_reads_require_explicit_option_and_advertised_support(self):
        replies = setup_replies() + [
            ("0100", [b"7E8 06 41 00 00 00 00 00\r>"]), ("ATDPN", [b"A6\r>"]),
            ("0900", [b"7E8 06 49 00 40 00 00 00\r>"]),
            ("0902", [("\r".join(VIN_LINES) + "\r>").encode()]),
        ]
        result, commands = self.run_fixture(replies, include_vin=True)
        self.assertTrue(result["ok"], result)
        self.assertEqual(commands[-2:], ["0900", "0902"])
        self.assertEqual(result["vehicle_requests"][-1]["decoded"]["matched"][0]["vin"], "1G1JC5444R7252367")


VIN_LINES = [
    "7E8 10 14 49 02 01 31 47 31",
    "7E8 21 4A 43 35 34 34 34 52",
    "7E8 22 37 32 35 32 33 36 37",
]


class MultiframeTests(unittest.TestCase):
    def test_manual_example_vin(self):
        decoded = decode_vehicle_info(VIN_LINES, 2, 11)
        self.assertEqual(decoded["matched"][0]["vin"], "1G1JC5444R7252367")
        self.assertEqual(decoded["assembly"]["issues"], [])
        self.assertEqual(decoded["assembly"]["incomplete_messages"], [])

    def test_interleaved_ecus_keep_payloads_separate(self):
        other = [line.replace("7E8", "7E9", 1) for line in VIN_LINES]
        result = reassemble_can_lines([VIN_LINES[0], other[0], VIN_LINES[1], other[1], other[2], VIN_LINES[2]], 11)
        self.assertEqual([item["can_id_hex"] for item in result["messages"]], ["7E9", "7E8"])
        self.assertEqual(result["messages"][0]["frame_indices"], [1, 3, 4])
        self.assertEqual(result["messages"][1]["frame_indices"], [0, 2, 5])

    def test_sequence_missing_orphan_and_truncation_are_not_complete(self):
        cases = [VIN_LINES[:2], [VIN_LINES[0], VIN_LINES[2]], VIN_LINES[1:],
                 [VIN_LINES[0], VIN_LINES[1], "7E8 22 37 32"]]
        for lines in cases:
            with self.subTest(lines=lines):
                result = reassemble_can_lines(lines, 11)
                self.assertEqual(result["messages"], [])
                self.assertTrue(result["issues"] or result["incomplete_messages"])

    def test_padding_and_sequence_wrap_preserved(self):
        payload = bytes(range(120))
        lines = ["7E8 " + (bytes([0x10, len(payload)]) + payload[:6]).hex(" ")]
        seq = 1
        for offset in range(6, len(payload), 7):
            segment = payload[offset:offset + 7]
            lines.append("7E8 " + (bytes([0x20 | seq]) + segment + bytes([0xAA]) * (7 - len(segment))).hex(" "))
            seq = (seq + 1) & 15
        result = reassemble_can_lines(lines, 11)
        self.assertEqual(bytes.fromhex(result["messages"][0]["payload_hex"]), payload)
        self.assertEqual(result["messages"][0]["padding_hex"], "AA AA AA AA AA")

    def test_wrong_vin_layout_and_unrelated_response_remain_explicit(self):
        result = decode_vehicle_info(["7E8 03 7F 09 12", "7E9 03 41 0D 00"], 2, 11)
        self.assertEqual(result["matched"], [])
        self.assertEqual(len(result["negative_responses"]), 1)
        self.assertEqual(len(result["unmatched_messages"]), 1)


def diagnostic_lines(payload, header="7E8"):
    lines = [header + " " + (bytes([0x10 | (len(payload) >> 8), len(payload) & 255]) + payload[:6]).hex(" ")]
    for number, offset in enumerate(range(6, len(payload), 7), 1):
        segment = payload[offset:offset + 7]
        lines.append(header + " " + (bytes([0x20 | (number & 15)]) + segment + b"\xAA" * (7 - len(segment))).hex(" "))
    return lines


class NissanReadTests(SocketPlanCase):
    vin = "1G1JC5444R7252367"

    def reference(self):
        payload = b"\x61\x81" + self.vin.encode() + b"\0\0"
        document = {"status": "correlated-read-reference-not-transmit-ready", "transactions": [
            {"diagnostic_request_hex": "21 81", "request_source_lines": [107, 108], "response_candidates": [
                {"diagnostic_payload_hex": payload.hex(" ").upper(), "vin": self.vin,
                 "declared_diagnostic_length": len(payload), "source_lines": [109, 110]}]}]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.json"
            path.write_text(json.dumps(document))
            return load_nissan_vin_reference(path)

    def baseline(self):
        return setup_replies() + [
            ("0100", [b"7E8 06 41 00 BE 3F A8 13\r>"]), ("ATDPN", [b"A6\r>"]),
            ("010D", [b"7E8 03 41 0D 00\r>"]), ("010C", [b"7E8 04 41 0C 0B B8\r>"]),
            ("0900", [b"7E8 06 49 00 40 00 00 00\r>"]),
            ("0902", [("\r".join(VIN_LINES) + "\r>").encode()]),
        ]

    def route(self, control=b"7E8 06 41 00 BE 3F A8 13\r>"):
        return [("ATSH7E0", [b"OK\r>"]), ("ATCRA7E8", [b"OK\r>"]), ("0100", [control])]

    def test_nissan_exact_identity_and_reference_are_not_wire_proof(self):
        reference = self.reference()
        payload = b"\x61\x81" + self.vin.encode() + b"\0\0"
        reply = ("\r".join(diagnostic_lines(payload)) + "\r>").encode()
        result, commands = self.run_fixture(self.baseline() + self.route() + [("2181", [reply])],
                                            include_vin=True, nissan_vin_reference=reference)
        self.assertTrue(result["ok"], result)
        self.assertEqual(commands[-4:], ["ATSH7E0", "ATCRA7E8", "0100", "2181"])
        route = result["nissan_vin_read"]
        self.assertEqual(route["status"], "identity_matched_on_configured_route")
        self.assertFalse(route["independent_wire_capture"])
        self.assertFalse(route["diagnostic_session_change_sent"])
        self.assertEqual(route["reference"]["source_status"], "correlated-read-reference-not-transmit-ready")
        self.assertEqual(route["decoded"]["matched"][0]["bytes_after_vin_hex"], "00 00")
        self.assertEqual(route["decoded"]["matched"][0]["padding_hex"], "AA AA AA AA AA AA")

    def test_nissan_negative_response_stops_without_session_change(self):
        result, commands = self.run_fixture(self.baseline() + self.route() + [("2181", [b"7E8 03 7F 21 12\r>"])],
                                            include_vin=True, nissan_vin_reference=self.reference())
        self.assertEqual(result["error"]["code"], "nissan_identity_unverified")
        self.assertEqual(commands.count("2181"), 1)
        self.assertEqual(commands[-1], "2181")
        self.assertEqual(result["nissan_vin_read"]["decoded"]["negative_responses"][0]["negative_response_code"], 0x12)

    def test_nissan_partial_disconnect_retains_attempt_without_retry(self):
        result, commands = self.run_fixture(self.baseline() + self.route() + [("2181", [b"7E8 10 15 61 81"])],
                                            include_vin=True, nissan_vin_reference=self.reference())
        self.assertEqual(result["error"]["code"], "stream_closed")
        self.assertEqual(commands.count("2181"), 1)
        self.assertEqual(result["vehicle_requests"][-1]["command"], "2181")
        self.assertEqual(result["exchanges"][-1]["rx_hex"], b"7E8 10 15 61 81".hex().upper())

    def test_nissan_option_requires_standard_vin_before_any_send(self):
        result, commands = self.run_fixture([], nissan_vin_reference=self.reference())
        self.assertEqual(result["error"]["code"], "nissan_requires_standard_vin")
        self.assertEqual(commands, [])

    def test_nissan_wrong_control_responder_prevents_candidate_read(self):
        result, commands = self.run_fixture(self.baseline() + self.route(b"7E9 06 41 00 BE 3F A8 13\r>"),
                                            include_vin=True, nissan_vin_reference=self.reference())
        self.assertEqual(result["error"]["code"], "nissan_route_control_unverified")
        self.assertNotIn("2181", commands)

    def test_nissan_reference_mismatch_prevents_address_configuration(self):
        reference = self.reference(); reference["vin"] = "1G1JC5444R7252368"
        result, commands = self.run_fixture(self.baseline(), include_vin=True, nissan_vin_reference=reference)
        self.assertEqual(result["error"]["code"], "nissan_reference_mismatch")
        self.assertNotIn("ATSH7E0", commands)

    def test_nissan_candidate_mismatch_and_bad_suffix_remain_unverified(self):
        for suffix in (b"", b"\0\0", b"\0", b"\0\x01"):
            payload = b"\x61\x81" + b"1G1JC5444R7252368" + suffix
            result = decode_nissan_vin(diagnostic_lines(payload), self.vin)
            if suffix in (b"", b"\0\0"):
                self.assertFalse(result["matched"][0]["matches_reference"])
            else:
                self.assertEqual(result["matched"], [])
                self.assertTrue(result["invalid_messages"])

    def test_reference_rejects_inconsistent_bytes_before_any_socket_access(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.json"
            path.write_text(json.dumps({"transactions": [{"diagnostic_request_hex": "21 81", "response_candidates": [
                {"vin": self.vin, "diagnostic_payload_hex": "61 81 00", "declared_diagnostic_length": 3}]}]}))
            with self.assertRaises(ElmFailure) as caught:
                load_nissan_vin_reference(path)
            self.assertEqual(caught.exception.code, "invalid_nissan_reference")


if __name__ == "__main__":
    unittest.main()
