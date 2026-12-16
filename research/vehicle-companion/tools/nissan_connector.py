"""Offline candidate decoders for selected ThinkDiag request and reply records.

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


def decode_inbound_candidate(payload: bytes) -> dict:
    """Decode an observed 67 01 00 00 connector reply, entirely offline.

    This candidate layout was observed in the saved Nissan session. It includes
    short padded data or an already contiguous long body; it is NOT a raw-CAN
    ISO-TP reassembler. Caller must validate the outer frame and inbound direction.
    Other 67 01 status/command responses are intentionally not interpreted here.
    """
    if not isinstance(payload, bytes) or len(payload) < 12:
        raise ValueError('a complete inbound candidate byte payload is required')
    if payload[:4] != bytes.fromhex('67 01 00 00') or payload[5:7] != b'\x55\xaa':
        raise ValueError('unsupported inbound connector reply layout')
    marker = payload[7:9]
    if marker == bytes.fromhex('0B 08'):
        width = 2
    elif marker == bytes.fromhex('0D 88'):
        width = 4
    else:
        raise ValueError('unsupported response address-storage marker')
    reported_count = payload[4]
    address = payload[9:9 + width]
    data = payload[9 + width:]
    if len(address) != width or not data:
        raise ValueError('truncated address or data')
    if data[0] >> 4 == 0:
        length = data[0]
        if not 1 <= length <= 7 or len(data) != 8 or reported_count != 1:
            raise ValueError('inconsistent short padded response')
        diagnostic = data[1:1 + length]
        trailing = data[1 + length:]
        kind = 'short-padded-diagnostic-candidate'
    elif data[0] >> 4 == 1:
        if len(data) < 2:
            raise ValueError('truncated long length')
        length = ((data[0] & 15) << 8) | data[1]
        if length < 8 or len(data) != length + 2:
            raise ValueError('long response must contain exactly its declared contiguous body')
        expected_count = 1 + (length - 6 + 6) // 7
        if reported_count != expected_count:
            raise ValueError('long response count differs from observed segmentation shape')
        diagnostic, trailing = data[2:], b''
        kind = 'contiguous-long-diagnostic-candidate'
    else:
        raise ValueError('unsupported response data prefix')
    return {
        'status': 'candidate-layout-decoded',
        'layout': kind,
        'reported_frame_count': reported_count,
        'address_storage_hex': address.hex(' ').upper(),
        'address_big_endian_candidate': int.from_bytes(address, 'big'),
        'address_little_endian_candidate': int.from_bytes(address, 'little'),
        'can_arbitration_id': None,
        'data_hex': data.hex(' ').upper(),
        'diagnostic_length': length,
        'diagnostic_candidate_hex': diagnostic.hex(' ').upper(),
        'trailing_storage_hex': trailing.hex(' ').upper(),
        'limits': [
            'Observed app-log layout; native receive producer is not fully traced.',
            'Long bodies are contiguous in this log; no raw bus reassembly was performed.',
            'Address storage is not a validated CAN arbitration ID.',
            'No request pairing, DTC meaning, MX configuration or transmission is inferred.',
        ],
    }
