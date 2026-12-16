"""Focused offline checks: observed layouts and malformed boundaries."""
import unittest
from nissan_connector import decode_outbound_candidate, decode_inbound_candidate


class ConnectorCandidateTests(unittest.TestCase):
    def test_observed_two_byte_address(self):
        data = bytes.fromhex('27 01 64 00 01 FF 02 0D 61 01 08 10 7C 02 10 C0 FF FF FF FF FF')
        result = decode_outbound_candidate(data)
        record = result['records'][0]
        self.assertEqual(record['address_storage_hex'], '10 7C')
        self.assertEqual(record['address_big_endian_candidate'], 0x107c)
        self.assertEqual(record['address_little_endian_candidate'], 0x7c10)
        self.assertIsNone(record['can_arbitration_id'])
        self.assertEqual(record['single_frame_diagnostic_candidate_hex'], '10 C0')
        self.assertEqual(result['record_stride'], 14)

    def test_observed_four_byte_address(self):
        data = bytes.fromhex('27 01 64 04 01 F0 04 0F 61 01 88 00 00 50 00 02 10 01 FF FF FF FF FF')
        result = decode_outbound_candidate(data)
        self.assertEqual(result['records'][0]['address_storage_hex'], '00 00 50 00')
        self.assertEqual(result['records'][0]['single_frame_diagnostic_candidate_hex'], '10 01')
        self.assertEqual(result['record_stride'], 16)

    def test_malformed_boundaries(self):
        original = bytes.fromhex('27 01 64 00 01 FF 02 0D 61 01 08 10 7C 02 10 C0 FF FF FF FF FF')
        cases = [b'', original[:-1], original + b'\x00', b'\x67' + original[1:]]
        for offset, value in [(4, 0), (4, 2), (6, 3), (7, 0), (8, 0), (10, 0), (10, 9), (10, 0x88)]:
            changed = bytearray(original); changed[offset] = value; cases.append(bytes(changed))
        for data in cases:
            with self.subTest(data=data.hex()):
                with self.assertRaises(ValueError):
                    decode_outbound_candidate(data)

    def test_continuation_not_mislabeled_single_frame(self):
        data = bytearray.fromhex('27 01 64 00 01 FF 02 0D 61 03 08 10 7C 21 10 C0 FF FF FF FF FF')
        self.assertIsNone(decode_outbound_candidate(bytes(data))['records'][0]['single_frame_diagnostic_candidate_hex'])


class InboundCandidateTests(unittest.TestCase):
    def test_short_negative_reply_preserves_address_and_padding(self):
        result = decode_inbound_candidate(bytes.fromhex(
            '67 01 00 00 01 55 AA 0B 08 E6 00 03 7F 22 31 FF FF FF FF'))
        self.assertEqual(result['diagnostic_candidate_hex'], '7F 22 31')
        self.assertEqual(result['address_storage_hex'], 'E6 00')
        self.assertEqual(result['trailing_storage_hex'], 'FF FF FF FF')
        self.assertIsNone(result['can_arbitration_id'])

    def test_long_contiguous_reply_is_not_split_into_bus_frames(self):
        result = decode_inbound_candidate(bytes.fromhex(
            '67 01 00 00 02 55 AA 0B 08 EC 00 10 0B 59 02 09 D0 02 01 08 51 09 00 08'))
        self.assertEqual(result['diagnostic_length'], 11)
        self.assertEqual(result['diagnostic_candidate_hex'], '59 02 09 D0 02 01 08 51 09 00 08')
        self.assertEqual(result['layout'], 'contiguous-long-diagnostic-candidate')
        self.assertEqual(result['trailing_storage_hex'], '')

    def test_four_byte_address_is_retained(self):
        result = decode_inbound_candidate(bytes.fromhex(
            '67 01 00 00 01 55 AA 0D 88 C6 D7 8E 80 06 50 01 00 32 01 F4 FF'))
        self.assertEqual(result['address_storage_hex'], 'C6 D7 8E 80')
        self.assertEqual(result['diagnostic_candidate_hex'], '50 01 00 32 01 F4')
        self.assertIsNone(result['can_arbitration_id'])

    def test_unknown_status_truncation_count_and_length_rejected(self):
        original = bytes.fromhex('67 01 00 00 02 55 AA 0B 08 EC 00 10 0B 59 02 09 D0 02 01 08 51 09 00 08')
        cases = [b'', original[:-1], original + b'\x00', bytes.fromhex('67 01 FF 02')]
        for offset, value in [(0, 0x27), (3, 1), (4, 1), (7, 0x0d), (11, 0x21), (12, 0x0c)]:
            changed = bytearray(original); changed[offset] = value; cases.append(bytes(changed))
        for data in cases:
            with self.subTest(data=data.hex()):
                with self.assertRaises(ValueError):
                    decode_inbound_candidate(data)


if __name__ == '__main__':
    unittest.main()
