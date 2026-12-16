"""Offline candidate decoder for outbound ThinkDiag 27 01 / 64 00 or 64 04.

No transport, vehicle, network or device access. This recognizes a fixed-stride
layout shared by saved log entries and static CanSendAndRecv packing; the actual
64 00/64 04 producer and physical CAN addresses remain unverified.

Static source: libCOMM_ABSTRACT_LAYER.so SHA-256
148728dcf425d8aad7fe51052148e88f9ab436380ff53b6e163f1ade56edcb69,
CanSendAndRecv Ghidra0x157c04, evidence
 ev_882ec4bb3acc687af8870dfa35188188d3593d545bf715a4cff32ba83b960695.
It uses LE integer stores, but callers can prearrange bytes. query_can_sys
Ghidra0x1cfea4 explicitly writes a mapped address high-byte first. Neither
interpretation below is asserted to be a raw CAN arbitration ID.
"""
from __future__ import annotations


def decode_outbound_candidate(payload: bytes) -> dict:
    """Decode a payload already extracted from a validated outbound outer frame.

    Input includes 27 01. The caller must establish outbound direction; response
    payloads and raw Bluetooth/CAN packets are different formats. Raises
    ValueError for unrecognized/truncated/inconsistent input, preserving caller
    ownership of the original bytes. Unknown selector/record flag semantics are
    retained rather than silently normalized.
    """
    if not isinstance(payload, bytes):
        raise ValueError('payload must be bytes')
    if len(payload) < 7 or payload[:2] != b'\x27\x01' or payload[2:4] not in (b'\x64\x00', b'\x64\x04'):
        raise ValueError('expected outbound 27 01 64 00/04 candidate payload')
    count, modifier, mode = payload[4:7]
    if count == 0:
        raise ValueError('zero frame count is not established by the observed layout')
    if mode not in (2, 4):
        raise ValueError('unsupported explicit address-storage mode')
    address_width = 2 if mode == 2 else 4
    stride = 12 + address_width
    if len(payload) != 7 + count * stride:
        raise ValueError('frame count/stride does not match exact payload length')
    records = []
    for index in range(count):
        offset = 7 + index * stride
        record = payload[offset:offset + stride]
        if record[0] != stride - 1 or record[1] != 0x61:
            raise ValueError('record header does not match the candidate fixed-stride layout')
        encoded_length = record[3]
        # Source uses high bit80 for mode04; lengths remain <=8 in this layout.
        expected_flag = 0x80 if mode == 4 else 0
        if encoded_length & 0x80 != expected_flag:
            raise ValueError('encoded length flag differs from explicit storage mode')
        data_length = encoded_length & 0x7f
        if not 1 <= data_length <= 8:
            raise ValueError('encoded data length outside observed CAN-sized record')
        address = record[4:4 + address_width]
        storage = record[4 + address_width:]
        data = storage[:data_length]
        diagnostic = None
        # This is an ISO-TP-shaped single-frame candidate, not proof of a bus frame.
        if data[0] >> 4 == 0 and 1 <= data[0] <= 7 and data[0] + 1 <= len(data):
            diagnostic = data[1:1 + data[0]].hex(' ').upper()
        records.append({
            'index': index,
            'payload_offset': offset,
            'record_hex': record.hex(' ').upper(),
            'record_flag_hex': f'{record[2]:02X}',
            'address_storage_hex': address.hex(' ').upper(),
            'address_big_endian_candidate': int.from_bytes(address, 'big'),
            'address_little_endian_candidate': int.from_bytes(address, 'little'),
            'can_arbitration_id': None,
            'encoded_length_hex': f'{encoded_length:02X}',
            'data_length': data_length,
            'data_hex': data.hex(' ').upper(),
            'unused_storage_hex': storage[data_length:].hex(' ').upper(),
            'single_frame_diagnostic_candidate_hex': diagnostic,
        })
    return {
        'status': 'candidate-layout-decoded',
        'command_hex': payload[2:4].hex(' ').upper(),
        'modifier_hex': f'{modifier:02X}',
        'storage_mode': mode,
        'record_stride': stride,
        'frame_count': count,
        'records': records,
        'limits': [
            '64 00/64 04 producer linkage is not statically established.',
            'App log and related static layout do not establish independent wire capture.',
            'Address values remain internal storage candidates, not validated CAN IDs.',
            'Diagnostic candidates do not establish vehicle applicability or permission to replay.',
            'No response matching, ISO-TP reassembly, MX setup or transmission is implemented.',
        ],
    }
