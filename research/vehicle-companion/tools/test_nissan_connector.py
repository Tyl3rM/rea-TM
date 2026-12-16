"""Focused offline checks: observed layouts and malformed boundaries."""
import unittest
from nissan_connector import decode_outbound_candidate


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


if __name__ == '__main__':
    unittest.main()
