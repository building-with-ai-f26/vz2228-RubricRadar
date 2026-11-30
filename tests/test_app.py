"""Exercise the real UI with synthetic provider responses, never real API calls."""
import copy
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from test_radar import INSTRUCTIONS, DRAFT, ORIGINALS, REPORT
from radar import ReviewError

META = {'model': 'synthetic-test', 'seconds': 0, 'cost_usd': 0}


def button(app, label):
    return next(b for b in app.button if b.label == label)


class AppTests(unittest.TestCase):
    def fill(self):
        app = AppTest.from_file('../app.py').run()
        button(app, 'Continue as guest').click().run()
        app.text_area(key='instructions').input(INSTRUCTIONS)
        app.text_area(key='draft').input(DRAFT)
        app.checkbox(key='consent').check().run()
        return app

    @patch('radar.extract')
    @patch('radar.evaluate')
    def test_demo_load_fills_both_inputs_resets_consent_and_invalidates_old_feedback(self, evaluate, extract):
        from sample_library import DEMO_INSTRUCTIONS, DEMO_DRAFT
        app = self.fill()
        app.session_state['result'] = copy.deepcopy(REPORT)
        app.session_state['confirmed'] = []
        app.session_state['rr_save_token'] = 'stale-demo-token'
        button(app, 'Load demo example').click().run()
        self.assertEqual(app.text_area(key='instructions').value, DEMO_INSTRUCTIONS)
        self.assertEqual(app.text_area(key='draft').value, DEMO_DRAFT)
        self.assertFalse(app.checkbox(key='consent').value)
        self.assertTrue(button(app, 'Extract requirements').disabled)
        self.assertNotIn('result', app.session_state)
        self.assertNotIn('confirmed', app.session_state)
        self.assertNotIn('rr_save_token', app.session_state)
        self.assertFalse(app.exception)
        extract.assert_not_called(); evaluate.assert_not_called()

    @patch('radar.extract', return_value=(ORIGINALS, META))
    @patch('radar.evaluate', return_value=(copy.deepcopy(REPORT), META))
    def test_review_edit_invalidation_and_clear(self, evaluate, extract):
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        self.assertNotIn('result', app.session_state)
        evaluate.assert_not_called()
        button(app, 'Confirm & review my draft').click().run()
        self.assertFalse(app.exception)
        self.assertIn('result', app.session_state)
        self.assertIsInstance(extract.call_args.kwargs['visitor'], bytes)
        self.assertEqual(extract.call_args.kwargs['visitor'], evaluate.call_args.kwargs['visitor'])
        app.text_area(key='requirement_text').input('Discuss risks.').run()
        self.assertNotIn('confirmed', app.session_state)
        self.assertNotIn('result', app.session_state)
        app.text_area(key='draft').input('New draft').run()
        self.assertNotIn('originals', app.session_state)
        button(app, 'Clear this session').click().run()
        self.assertEqual(app.text_area(key='draft').value, '')
        self.assertFalse(app.exception)

    @patch('radar.extract', return_value=(ORIGINALS, META))
    @patch('radar.evaluate')
    def test_feedback_and_requirements_render_as_literal_text(self, evaluate, extract):
        report = copy.deepcopy(REPORT)
        report['findings'][0]['explanation'] = 'Use the **same terms** in both sections.'
        report['limitations'] = ['Check the *appendix* manually.']
        evaluate.return_value = report, META
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        button(app, 'Confirm & review my draft').click().run()
        self.assertFalse(app.exception)
        rendered_text = {element.value for element in app.text}
        self.assertIn(report['findings'][0]['explanation'], rendered_text)
        self.assertIn(report['findings'][0]['evidence'][0]['quote'], rendered_text)
        self.assertIn(ORIGINALS[0]['text'], rendered_text)
        self.assertIn(report['limitations'][0], rendered_text)

    @patch('radar.extract', return_value=(ORIGINALS, META))
    @patch('radar.evaluate', side_effect=ReviewError('Token limit.', diagnostics={
        'requested_max_tokens': 16000, 'output_tokens': 16000, 'reasoning_tokens': None}))
    def test_review_failure_displays_diagnostics_and_preserves_inputs(self, evaluate, extract):
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        self.assertNotIn('result', app.session_state)
        evaluate.assert_not_called()
        button(app, 'Confirm & review my draft').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_area(key='draft').value, DRAFT)
        self.assertIn('confirmed', app.session_state)
        self.assertNotIn('result', app.session_state)
        self.assertTrue(app.json)
        self.assertIn('16000', app.json[0].value)

    @patch('radar.extract', return_value=(ORIGINALS, META))
    @patch('radar.evaluate', return_value=(copy.deepcopy(REPORT), META))
    def test_combined_action_uses_edits_and_requires_consent(self, evaluate, extract):
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        edited = '\n'.join(['Discuss risks.'] + [r['text'] for r in ORIGINALS[1:]])
        app.text_area(key='requirement_text').input(edited).run()
        app.checkbox(key='consent').uncheck().run()
        self.assertTrue(button(app, 'Confirm & review my draft').disabled)
        evaluate.assert_not_called()
        app.checkbox(key='consent').check().run()
        button(app, 'Confirm & review my draft').click().run()
        self.assertEqual(evaluate.call_args.args[2][0]['text'], 'Discuss risks.')
        self.assertTrue(evaluate.call_args.args[2][0]['student_added'])
        self.assertFalse(app.exception)

    @patch('radar.extract', return_value=(ORIGINALS, META))
    @patch('radar.evaluate')
    def test_empty_requirements_block_review(self, evaluate, extract):
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        app.text_area(key='requirement_text').input(' ').run()
        button(app, 'Confirm & review my draft').click().run()
        evaluate.assert_not_called()
        self.assertTrue(app.error)
        self.assertNotIn('result', app.session_state)
        self.assertFalse(app.exception)

    @patch('radar.extract', side_effect=ReviewError('Provider unavailable.'))
    def test_failure_preserves_inputs(self, extract):
        app = self.fill()
        button(app, 'Extract requirements').click().run()
        self.assertEqual(app.text_area(key='draft').value, DRAFT)
        self.assertTrue(app.error)
        self.assertNotIn('originals', app.session_state)
        self.assertFalse(app.exception)


if __name__ == '__main__': unittest.main()
