#!/usr/bin/env python3
"""Offline byte formatting only. No device, socket, serial or subprocess access.

A caller must explicitly select a buffer format. Output is a formatting
candidate, never a complete adapter setup or a validated vehicle command.
"""
import argparse
import json
from pathlib import Path


def little_endian_buffer(value: int, width: int) -> bytes:
    """Serialize an unsigned native integer observation at its explicit width."""
    if type(value) is not int or type(width) is not int:
        raise ValueError('value and width must be integers')
    if width < 1:
        raise ValueError('width must be positive')
    if value < 0 or value.bit_length() > width * 8:
        raise ValueError('value does not fit the specified unsigned width')
    return value.to_bytes(width, 'little')


def payload_from_buffer(buffer: bytes, *, buffer_format: str) -> bytes:
    """No autodetection: a leading byte is removed only by explicit selection."""
    if not isinstance(buffer, bytes):
        raise ValueError('buffer must be bytes')
    if buffer_format == 'payload':
        payload = buffer
    elif buffer_format == 'u8-length-prefixed':
        if not buffer or buffer[0] != len(buffer) - 1:
            raise ValueError('prefix must equal the exact remaining byte count')
        payload = buffer[1:]
    else:
        raise ValueError('unsupported explicit buffer format')
    if not payload:
        raise ValueError('empty payload cannot be rendered as a command')
    return payload


def elm_ascii(payload: bytes) -> bytes:
    """Render hexadecimal ASCII followed by CR; no headers or transport setup."""
    if not isinstance(payload, bytes) or not payload:
        raise ValueError('a nonempty byte payload is required')
    return payload.hex().upper().encode('ascii') + b'\r'


def self_check() -> dict:
    checks = []
    for value, width, full, payload, line in [
        (0x812102, 3, '022181', '2181', b'2181\r'),
        (0xA0F12203, 4, '0322f1a0', '22f1a0', b'22F1A0\r'),
        (0x90F12203, 4, '0322f190', '22f190', b'22F190\r'),
    ]:
        raw = little_endian_buffer(value, width)
        actual = payload_from_buffer(raw, buffer_format='u8-length-prefixed')
        assert raw.hex() == full and actual.hex() == payload and elm_ascii(actual) == line
        checks.append({'check': 'observed constant formatting', 'value': hex(value),
                       'buffer_hex': raw.hex(' ').upper(),
                       'payload_hex': actual.hex(' ').upper(),
                       'ascii_line_repr': repr(line), 'passed': True})
    # An explicitly unprefixed payload beginning with 02 must retain that byte.
    assert payload_from_buffer(b'\x02\x21\x81', buffer_format='payload') == b'\x02\x21\x81'
    checks.append({'check': 'payload format preserves leading byte', 'passed': True})
    cases = [
        ('incorrect prefix length', lambda: payload_from_buffer(b'\x03\x21\x81', buffer_format='u8-length-prefixed')),
        ('empty prefixed buffer', lambda: payload_from_buffer(b'', buffer_format='u8-length-prefixed')),
        ('zero-length payload', lambda: payload_from_buffer(b'\x00', buffer_format='u8-length-prefixed')),
        ('unknown format', lambda: payload_from_buffer(b'\x02\x21\x81', buffer_format='auto')),
        ('missing format', lambda: payload_from_buffer(b'\x02\x21\x81')),
        ('negative constant', lambda: little_endian_buffer(-1, 4)),
        ('overflow constant', lambda: little_endian_buffer(0x100, 1)),
        ('empty ASCII rendering', lambda: elm_ascii(b'')),
    ]
    for name, action in cases:
        try:
            action()
        except (ValueError, TypeError):
            checks.append({'check': name, 'passed': True})
        else:
            raise AssertionError(name)
    return {'passed': True, 'checks': checks,
            'scope': 'Offline integer/byte/ASCII formatting and malformed-input rejection only. No vehicle, adapter, CAN addressing, or protocol validation.'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-check', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--constant', type=lambda x: int(x, 0))
    parser.add_argument('--width', type=int)
    parser.add_argument('--format', choices=['payload', 'u8-length-prefixed'])
    args = parser.parse_args()
    if args.self_check:
        result = self_check()
    else:
        if args.constant is None or args.width is None or args.format is None:
            parser.error('--constant, --width and --format are required')
        raw = little_endian_buffer(args.constant, args.width)
        payload = payload_from_buffer(raw, buffer_format=args.format)
        result = {'buffer_hex': raw.hex(' ').upper(), 'payload_hex': payload.hex(' ').upper(),
                  'elm_ascii': elm_ascii(payload).decode('ascii'),
                  'scope': 'Formatting candidate only; no transmission or adapter setup.'}
    rendered = json.dumps(result, indent=2) + '\n'
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end='')


if __name__ == '__main__':
    main()
