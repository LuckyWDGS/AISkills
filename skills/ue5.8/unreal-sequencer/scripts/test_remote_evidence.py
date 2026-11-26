"""Editor.python keeps warnings, errors and the live build as evidence, and never treats a marker as success."""

import unittest
from unittest.mock import patch

from sequencer_tools.editor import Editor

BUILD = '5.8.4-58902052+++UE5+Release-5.8'


class RemoteEvidenceTests(unittest.TestCase):
    def editor(self):
        e = Editor.__new__(Editor)
        e.project = 'ExpectedProject'
        e.calls = []
        return e

    def test_success_keeps_native_warnings_and_live_build_in_call_evidence(self):
        payload = {'success': True, 'node': {'engine_version': BUILD},
                   'output': [{'type': 'Warning', 'output': 'DeprecationWarning: native API'},
                              {'type': 'Info', 'output': 'CODEX_SEQ {"bindingId":"value"}'}]}
        e = self.editor()
        with patch('sequencer_tools.editor.run_python', return_value=payload) as run:
            self.assertEqual(e.python('script', gap='known gap'), {'bindingId': 'value'})
        run.assert_called_once_with('script', project='ExpectedProject')
        self.assertEqual(e.calls[0]['warnings'], ['DeprecationWarning: native API'])
        self.assertEqual(e.calls[0]['engine_version'], BUILD)

    def test_print_before_failure_cannot_establish_success(self):
        payload = {'success': False, 'output': [{'type': 'Info', 'output': 'CODEX_SEQ {"ok":true}'},
                                               {'type': 'Error', 'output': 'failure after marker'}]}
        e = self.editor()
        with patch('sequencer_tools.editor.run_python', return_value=payload), self.assertRaisesRegex(RuntimeError, 'failure after marker'):
            e.python('script', gap='known gap')
        self.assertFalse(e.calls[0]['success'])
        self.assertEqual(e.calls[0]['errors'], ['failure after marker'])

    def test_missing_success_or_reported_error_is_not_a_pass(self):
        for payload in [{'output': [{'type': 'Info', 'output': 'CODEX_SEQ {}'}]},
                        {'success': True, 'output': [{'type': 'Error', 'output': 'native error'},
                                                   {'type': 'Info', 'output': 'CODEX_SEQ {}'}]}]:
            e = self.editor()
            with self.subTest(payload=payload), patch('sequencer_tools.editor.run_python', return_value=payload), self.assertRaises(RuntimeError):
                e.python('script', gap='known gap')

    def test_transport_failure_is_recorded_without_retry(self):
        e = self.editor()
        with patch('sequencer_tools.editor.run_python', side_effect=TimeoutError('unknown completion')) as run, self.assertRaises(TimeoutError):
            e.python('script', gap='known gap')
        run.assert_called_once()
        self.assertEqual(e.calls[0]['error'], 'unknown completion')

    def test_duplicate_markers_do_not_select_the_first_binding(self):
        payload = {'success': True, 'output': [{'type': 'Info', 'output': 'CODEX_SEQ {}\nCODEX_SEQ {}'}]}
        e = self.editor()
        with patch('sequencer_tools.editor.run_python', return_value=payload), self.assertRaises(RuntimeError):
            e.python('script', gap='known gap')
        self.assertIn('error', e.calls[0])
        self.assertNotIn('result', e.calls[0])

    def test_python_requires_a_named_gap(self):
        with self.assertRaises(ValueError):
            self.editor().python('script', gap=' ')


if __name__ == '__main__':
    unittest.main()
