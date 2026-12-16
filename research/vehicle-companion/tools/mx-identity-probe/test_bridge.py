"""Mailbox CLI checks against an isolated fake ADB transport; no hardware use."""
import json
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import uuid
from pathlib import Path

import bridge


def event(value="Flashing fast", **changes):
    result = {"id": str(uuid.uuid4()), "at_ms": 123, "kind": "user_status",
              "value": value, "message_id": None, "source": "user"}
    result.update(changes)
    return result


def lines(events):
    return b"".join((json.dumps(item) + "\n").encode() for item in events)


class MailboxCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.files = self.root / "files"
        self.files.mkdir()
        self.fake = self.root / "adb"
        self.fake.write_text("#!" + sys.executable + "\n" + textwrap.dedent('''
            import pathlib, shlex, subprocess, sys
            root = pathlib.Path(__file__).parent
            args = sys.argv[1:]
            if args[:2] != ['-s', 'explicit-phone']:
                print('wrong device', file=sys.stderr); sys.exit(2)
            if (root / 'fail').exists():
                print('transport-token=DO_NOT_ECHO', file=sys.stderr); sys.exit(1)
            if args[2:4] != ['shell', '-T']:
                sys.exit(3)
            # Only the shell-v2 path models remote shell parsing and exit status.
            # exec-in/out must not accidentally pass these transport tests.
            remote = shlex.split(' '.join(args[4:]))
            if remote[:4] != ['run-as', 'dev.tyler.research.mxidentity', 'sh', '-c'] or len(remote) != 5:
                print(repr(remote), file=sys.stderr); sys.exit(4)
            payload = sys.stdin.buffer.read()
            result = subprocess.run(['sh', '-c', remote[4]], input=payload, cwd=root)
            sys.exit(result.returncode)
        '''))
        self.fake.chmod(0o755)
        self.command = [sys.executable, str(Path(bridge.__file__)), '--adb', str(self.fake), '--serial', 'explicit-phone']

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *args, expected=0):
        result = subprocess.run(self.command + list(args), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def put_events(self, values):
        (self.files / bridge.EVENTS).write_bytes(lines(values))

    def test_send_quotes_unicode_newlines_are_payload_not_shell_code(self):
        value = 'Solid blue “now”\n\'" `touch pwned` $(touch pwned) ; ${HOME}'
        result = self.run_cli('send', value)
        stored = json.loads((self.files / bridge.INBOX).read_text())
        self.assertEqual(stored, result['message'])
        self.assertEqual(stored['text'], value)
        self.assertFalse(result['display_confirmed'])
        self.assertFalse((self.root / 'pwned').exists())
        self.assertEqual(list(self.files.glob('.*.tmp')), [])

    def test_prompt_preserves_fields_and_correlates_procedure_reply(self):
        value = '  Review this exact displayed step.\n"quoted" `touch pwned` $(touch pwned)  '
        title = 'Source “step”\nSecond line'
        source = "Manual's label; ${HOME}\napp screen"
        label = 'I reviewed "this"'
        result = self.run_cli('prompt', value, '--title', title, '--source', source,
                              '--engine-state', 'off', '--confirm-label', label)
        stored = json.loads((self.files / bridge.INBOX).read_text())
        self.assertEqual(result['operation'], 'prompt')
        self.assertEqual(stored, result['message'])
        self.assertTrue(bridge.valid_uuid(stored['id']))
        self.assertIs(type(stored['sent_at_ms']), int)
        self.assertEqual(stored['text'], value)
        self.assertEqual(stored['procedure_step'], {'title': title, 'source': source,
                         'required_engine_state': 'off', 'confirmation_label': label})
        self.assertFalse(result['display_confirmed'])
        self.assertFalse((self.root / 'pwned').exists())
        self.assertEqual(list(self.files.glob('.*.tmp')), [])
        reply = event('Step completed', kind='procedure_reply', message_id=stored['id'])
        self.put_events([reply])
        received = self.run_cli('receive')
        self.assertEqual(received['events'], [reply])
        self.assertEqual(received['link']['acknowledged_user_event_ids'], [reply['id']])

    def test_prompt_engine_state_is_explicit_or_unspecified_and_send_stays_plain(self):
        args = ('prompt', 'Review current app instruction', '--title', 'Current instruction',
                '--source', 'ThinkDiag current screen', '--confirm-label', 'Reviewed')
        default = self.run_cli(*args)
        self.assertEqual(default['message']['procedure_step']['required_engine_state'], 'unspecified')
        running = self.run_cli(*args, '--engine-state', 'running')
        self.assertEqual(running['message']['procedure_step']['required_engine_state'], 'running')
        self.assertNotEqual(default['message']['id'], running['message']['id'])
        plain = self.run_cli('send', 'Ordinary message')
        self.assertEqual(set(plain['message']), {'id', 'sent_at_ms', 'text'})
        self.assertEqual(plain['operation'], 'send')
        self.assertEqual(json.loads((self.files / bridge.INBOX).read_text()), plain['message'])

    def test_prompt_missing_empty_and_invalid_fields_do_not_touch_inbox(self):
        prior = '{"prior":"retain exact bytes"}\n'
        inbox = self.files / bridge.INBOX
        inbox.write_text(prior)
        # A transport attempt would return adb_operation_failed, not the expected
        # argument failure. Rejected prompts must be validated before that point.
        (self.root / 'fail').touch()
        valid = ['prompt', 'Review current instruction', '--title', 'Step', '--source', 'App screen',
                 '--confirm-label', 'Reviewed']
        cases = []
        for option in ('--title', '--source', '--confirm-label'):
            index = valid.index(option)
            cases.append(valid[:index] + valid[index + 2:])
            for empty in ('', ' \t\n'):
                changed = valid.copy(); changed[index + 1] = empty; cases.append(changed)
        for empty in ('', ' \t\n'):
            changed = valid.copy(); changed[1] = empty; cases.append(changed)
        cases.append(valid + ['--engine-state', 'unknown'])
        for args in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args, expected=2)
                self.assertEqual(result['error']['code'], 'invalid_arguments')
                self.assertEqual(inbox.read_text(), prior)
        self.assertEqual(list(self.files.iterdir()), [inbox])

    def test_receive_pages_restart_and_ack_never_regresses_for_old_replay(self):
        values = [event(str(i)) for i in range(4)]
        self.put_events(values)
        first = self.run_cli('receive', '--limit', '2')
        self.assertEqual(first['events'], values[:2])
        self.assertEqual(first['remaining_events'], 2)
        second = self.run_cli('receive', '--after', first['next_cursor'], '--limit', '2')
        self.assertEqual(second['events'], values[2:])
        self.assertEqual(second['link']['acknowledged_event_id'], values[-1]['id'])
        empty = self.run_cli('receive', '--after', second['next_cursor'])
        self.assertEqual(empty['events'], [])
        self.assertEqual(empty['link']['acknowledged_event_id'], values[-1]['id'])
        replay = self.run_cli('receive', '--after', values[0]['id'], '--limit', '1')
        self.assertEqual(replay['events'], [values[1]])
        self.assertEqual(replay['link']['acknowledged_event_id'], values[-1]['id'])

    def test_missing_cursor_surfaces_gap_and_retained_events(self):
        values = [event()]
        self.put_events(values)
        result = self.run_cli('receive', '--after', str(uuid.uuid4()))
        self.assertTrue(result['cursor_gap_unknown'])
        self.assertEqual(result['cursor_state'], 'not_found')
        self.assertEqual(result['events'], values)
        self.assertEqual(result['history_before_snapshot'], 'unknown')

    def test_cursor_skips_do_not_acknowledge_unreturned_user_events(self):
        user = event('Flashing fast')
        probe = event('Socket disconnected', source='probe', kind='probe_status')
        self.put_events([user, probe])
        skipped = self.run_cli('receive', '--after', user['id'])
        self.assertEqual(skipped['events'], [probe])
        self.assertEqual(skipped['link']['acknowledged_event_id'], probe['id'])
        self.assertEqual(skipped['link']['acknowledged_user_event_ids'], [])
        replay = self.run_cli('receive', '--limit', '1')
        self.assertEqual(replay['events'], [user])
        self.assertEqual(replay['link']['acknowledged_event_id'], probe['id'])
        self.assertEqual(replay['link']['acknowledged_user_event_ids'], [user['id']])
        empty = self.run_cli('receive', '--after', probe['id'])
        self.assertEqual(empty['events'], [])
        self.assertEqual(empty['link']['acknowledged_user_event_ids'], [user['id']])
        repeated = self.run_cli('receive', '--limit', '1')
        self.assertEqual(repeated['link']['acknowledged_user_event_ids'], [user['id']])

    def test_old_cursor_receipt_is_not_migrated_into_user_delivery(self):
        user = event()
        self.put_events([user])
        (self.files / bridge.LINK).write_text(json.dumps({'checked_at_ms': 1, 'acknowledged_event_id': user['id']}))
        result = self.run_cli('receive', '--after', user['id'])
        self.assertEqual(result['link']['acknowledged_user_event_ids'], [])

    def test_partial_trailing_line_is_not_delivered_until_completed(self):
        first, second = event(), event('Solid blue')
        path = self.files / bridge.EVENTS
        encoded = json.dumps(second).encode()
        path.write_bytes(lines([first]) + encoded[:30])
        result = self.run_cli('receive')
        self.assertEqual(result['events'], [first])
        self.assertEqual(result['pending_line_bytes'], 30)
        with path.open('ab') as out:
            out.write(encoded[30:] + b'\n')
        result = self.run_cli('receive', '--after', first['id'])
        self.assertEqual(result['events'], [second])
        self.assertEqual(result['pending_line_bytes'], 0)

    def test_malformed_records_are_reported_without_hiding_later_events(self):
        first, second = event(), event('Ready')
        (self.files / bridge.EVENTS).write_bytes(lines([first]) + b'{broken}\n' + lines([second]))
        result = self.run_cli('receive', expected=2)
        self.assertEqual(result['events'], [first, second])
        self.assertEqual(result['invalid_record_count'], 1)
        self.assertEqual(result['invalid_records'][0]['line'], 2)
        self.assertEqual(result['link']['acknowledged_event_id'], second['id'])

    def test_status_is_read_only_even_with_new_events(self):
        values = [event()]
        self.put_events(values)
        result = self.run_cli('status')
        self.assertEqual(result['latest_event'], values[-1])
        self.assertFalse(result['acknowledgment_changed'])
        self.assertFalse((self.files / bridge.LINK).exists())

    def test_wait_receives_a_new_event_and_updates_heartbeat(self):
        value = event('Fast')
        def append():
            time.sleep(0.2)
            self.put_events([value])
        worker = threading.Thread(target=append)
        worker.start()
        try:
            result = self.run_cli('receive', '--wait', '3')
        finally:
            worker.join()
        self.assertEqual(result['events'], [value])
        self.assertTrue((self.files / bridge.LINK).exists())

    def test_missing_file_and_transport_failure_are_distinct(self):
        result = self.run_cli('receive')
        self.assertFalse(result['source_exists'])
        self.assertEqual(result['events'], [])
        (self.root / 'fail').touch()
        result = self.run_cli('receive', expected=2)
        self.assertEqual(result['error']['code'], 'adb_operation_failed')
        self.assertNotIn('DO_NOT_ECHO', json.dumps(result))

    def test_invalid_arguments_return_json_without_writing(self):
        for args in [('receive', '--wait', '46'), ('receive', '--wait', 'nan'),
                     ('receive', '--limit', '0'), ('receive', '--after', 'wrong'),
                     ('receive', '--limit', 'abc')]:
            with self.subTest(args=args):
                self.assertFalse(self.run_cli(*args, expected=2)['ok'])
        self.assertEqual(list(self.files.iterdir()), [])

    def test_invalid_previous_ack_is_preserved_and_reported(self):
        self.put_events([event()])
        previous = '{"checked_at_ms":1,"acknowledged_event_id":"bad"}'
        (self.files / bridge.LINK).write_text(previous)
        result = self.run_cli('receive', expected=2)
        self.assertEqual(result['error']['code'], 'invalid_acknowledgment')
        self.assertEqual((self.files / bridge.LINK).read_text(), previous)

    def test_invalid_user_receipt_array_is_preserved_and_reported(self):
        self.put_events([event()])
        for receipts in (None, 'bad', [4], ['bad']):
            with self.subTest(receipts=receipts):
                previous = json.dumps({'checked_at_ms': 1, 'acknowledged_event_id': None,
                                       'acknowledged_user_event_ids': receipts})
                (self.files / bridge.LINK).write_text(previous)
                result = self.run_cli('receive', expected=2)
                self.assertEqual(result['error']['code'], 'invalid_user_receipts')
                self.assertEqual((self.files / bridge.LINK).read_text(), previous)


class EventBoundaryTests(unittest.TestCase):
    def test_procedure_reply_requires_known_value_user_source_and_message_id(self):
        message_id = str(uuid.uuid4())
        valid = [event(value, kind='procedure_reply', message_id=message_id)
                 for value in ('Step completed', 'Please wait', 'Cannot complete', 'Stop mapping')]
        invalid = [event('Custom confirmation label', kind='procedure_reply', message_id=message_id),
                   event('Step completed', kind='procedure_reply', message_id=None),
                   event('Step completed', kind='procedure_reply', message_id=message_id, source='app'),
                   event('Step completed', kind='procedure_reply', message_id=message_id, source='probe')]
        result = bridge.parse_events(lines(valid + invalid))
        self.assertEqual(result['events'], valid)
        self.assertEqual(len(result['invalid_records']), len(invalid))

    def test_duplicate_and_wrong_typed_fields_are_explicit(self):
        valid = event()
        cases = [valid, valid, event(at_ms=True), event(kind=[]), event(message_id='bad'), event(value=4)]
        result = bridge.parse_events(lines(cases))
        self.assertEqual(result['events'], [valid])
        self.assertEqual(len(result['invalid_records']), 5)


if __name__ == '__main__':
    unittest.main()
