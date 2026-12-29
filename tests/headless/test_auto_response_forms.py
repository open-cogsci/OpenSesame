"""Tests for deterministic form completion during an auto-response run."""

import csv
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from libopensesame.experiment import Experiment
from libopensesame.exceptions import OSException
from libopensesame import widgets


@contextmanager
def running_experiment():
    """Yields an initialized experiment using temporary output folders."""
    with tempfile.TemporaryDirectory(prefix='auto_response_forms_') as workdir:
        exp = Experiment(
            string=None,
            logfile=os.path.join(workdir, 'log.csv'),
            pool_folder=os.path.join(workdir, 'pool'),
            experiment_path=workdir,
            fullscreen=False,
        )
        exp.var.canvas_backend = 'legacy'
        exp.var.keyboard_backend = 'auto_response'
        exp.var.mouse_backend = 'auto_response'
        exp.auto_response = True
        exp.init_random()
        exp.init_display()
        exp.init_clock()
        exp.init_sound()
        exp.init_log()
        exp.python_workspace.init_globals()
        exp.reset_feedback()
        try:
            yield exp
        finally:
            exp.end()


class TestAutoResponseForms(unittest.TestCase):
    def test_standard_form_plugins(self):
        consent_text = 'I have read and understood the information shown above'
        cases = [
            ('form_text_display', {}, 'Ok', {}),
            ('form_text_input', {}, 'test', {'response': 'test'}),
            (
                'form_multiple_choice',
                {
                    'allow_multiple': 'no',
                    'advance_immediately': 'yes',
                },
                'Yes',
                {'response': 'Yes'},
            ),
            (
                'form_multiple_choice',
                {
                    'allow_multiple': 'no',
                    'advance_immediately': 'no',
                },
                'Ok',
                {'response': 'Yes'},
            ),
            (
                'form_multiple_choice',
                {
                    'allow_multiple': 'yes',
                    'advance_immediately': 'yes',
                },
                'Ok',
                {'response': 'Yes'},
            ),
            (
                'form_multiple_choice',
                {
                    'allow_multiple': 'yes',
                    'advance_immediately': 'no',
                },
                'Ok',
                {'response': 'Yes'},
            ),
            (
                'form_consent',
                {},
                'Participate!',
                {
                    'accept_status': 'yes',
                    'checkbox_status': consent_text,
                },
            ),
        ]
        variable_names = (
            'form_response',
            'response',
            'accept_status',
            'checkbox_status',
        )
        for item_type, settings, expected, extra in cases:
            with self.subTest(item_type=item_type, settings=settings):
                with running_experiment() as exp:
                    item = exp.items.new(item_type, name='form', allow_rename=False)
                    for name, value in settings.items():
                        item.var.set(name, value)
                    sequence = exp.items.new(
                        'sequence', name='sequence', allow_rename=False
                    )
                    sequence.items = [('form', 'True', True)]
                    # All defaults have an infinite timeout. Completion thus
                    # demonstrates that input was actually emulated.
                    exp.items.execute('sequence')
                    values = {
                        name: exp.var.get(name, _eval=False)
                        for name in variable_names
                        if name in exp.var
                    }
                self.assertEqual(values['form_response'], expected)
                for name, value in extra.items():
                    self.assertEqual(values.get(name), value)

    def test_form_response_variable_discovery(self):
        global_script = """set rows 1
set cols 1
widget 0 0 1 1 text_input return_accepts=yes focus=yes var={response_name}
"""
        with running_experiment() as exp:
            local = exp.items.new(
                'form_text_input', name='open_question', allow_rename=False
            )
            names = [name for name, _ in local.var_info()]
            self.assertIn('response', names)
            self.assertEqual(names.count('response'), 1)
            self.assertNotIn('{form_var}', names)
            # Resolving variable discovery must not rewrite the widget script.
            self.assertEqual(local._variables, ['{form_var}'])
            self.assertNotIn('{form_var}', exp.var.inspect())

            # An item-local property takes precedence over a global with the
            # same name, just as it does during form preparation.
            exp.var.form_var = 'global_response'
            names = [name for name, _ in local.var_info()]
            self.assertIn('response', names)
            self.assertNotIn('global_response', names)

            exp.var.response_name = 'global_response'
            global_form = exp.items.new(
                'form_base',
                name='global_question',
                script=global_script,
                allow_rename=False,
            )
            names = [name for name, _ in global_form.var_info()]
            self.assertIn('global_response', names)
            self.assertNotIn('{response_name}', names)
            inspected = exp.var.inspect()
            self.assertNotIn('{form_var}', inspected)
            self.assertNotIn('{response_name}', inspected)

            multiple_choice = exp.items.new(
                'form_multiple_choice', name='mc_question', allow_rename=False
            )
            names = [name for name, _ in multiple_choice.var_info()]
            self.assertEqual(names.count('response'), 1)

    def test_auto_logging_uses_resolved_form_response_variable(self):
        with running_experiment() as exp:
            exp.items.new('form_text_input', name='open_question', allow_rename=False)
            exp.items.new(
                'form_multiple_choice', name='mc_question', allow_rename=False
            )
            exp.items.new('logger', name='logger', allow_rename=False)
            sequence = exp.items.new('sequence', name='sequence', allow_rename=False)
            # Inspection includes the multiple-choice item even though its
            # run-if condition prevents it from running.
            sequence.items = [
                ('mc_question', 'False', True),
                ('open_question', 'True', True),
                ('logger', 'True', True),
            ]
            with patch('openexp._log.log.oslogger') as mock_oslogger:
                exp.items.execute('sequence')
            warnings = [call.args[0] for call in mock_oslogger.warning.call_args_list]
            self.assertNotIn('cannot evaluate variable name {form_var}', warnings)
            with open(exp.var.logfile, newline='') as fd:
                rows = list(csv.DictReader(fd))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['response'], 'test')
            self.assertNotIn('{form_var}', rows[0])
            self.assertNotIn('form_var', rows[0])

    def test_loop_based_response_variable_name(self):
        form_script = """set rows 1
set cols 1
widget 0 0 1 1 text_input return_accepts=yes focus=yes var={response_name}
"""
        loop_script = """set order sequential
set repeat 1
setcycle 0 response_name loop_response
run question_sequence
"""
        with running_experiment() as exp:
            form = exp.items.new(
                'form_base',
                name='open_question',
                script=form_script,
                allow_rename=False,
            )
            exp.items.new('logger', name='logger', allow_rename=False)
            sequence = exp.items.new(
                'sequence', name='question_sequence', allow_rename=False
            )
            sequence.items = [
                ('open_question', 'True', True),
                ('logger', 'True', True),
            ]
            exp.items.new(
                'loop', name='question_loop', script=loop_script, allow_rename=False
            )
            with patch('openexp._log.log.oslogger') as mock_oslogger:
                exp.items.execute('question_loop')
            mock_oslogger.warning.assert_not_called()
            self.assertEqual(exp.var.loop_response, 'test')
            names = [name for name, _ in form.var_info()]
            self.assertIn('loop_response', names)
            self.assertNotIn('{response_name}', names)
            self.assertNotIn('{response_name}', exp.var.inspect())
            with open(exp.var.logfile, newline='') as fd:
                rows = list(csv.DictReader(fd))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['loop_response'], 'test')
            self.assertNotIn('{response_name}', rows[0])
            # response_name itself is a genuine loop variable, unlike the
            # unevaluated widget template, and is therefore logged as well.
            self.assertEqual(rows[0]['response_name'], 'loop_response')

    def test_custom_consent_uses_configured_accept_text(self):
        script = """set checkbox_text 'Agree'
set accept_text 'Continue'
set decline_text 'Stop'
set decline_message 'Consent is required'
set rows 1;1;1
widget 0 0 1 1 checkbox text={checkbox_text} var=checkbox_status
widget 0 1 1 1 button text={accept_text} var=accept_status
widget 0 2 1 1 button text={decline_text}
"""
        with running_experiment() as exp:
            item = exp.items.new(
                'form_consent', name='consent', script=script, allow_rename=False
            )
            sequence = exp.items.new('sequence', name='sequence', allow_rename=False)
            sequence.items = [('consent', 'True', True)]
            exp.items.execute('sequence')
            self.assertEqual(exp.var.form_response, 'Continue')
            self.assertEqual(exp.var.checkbox_status, 'Agree')

    def test_inline_forms_and_rating_scales(self):
        with running_experiment() as exp:
            form = widgets.Form(exp, cols=1, rows=1)
            field = widgets.TextInput(
                form, text='draft', return_accepts=True, var='answer'
            )
            form.set_widget(field, (0, 0))
            self.assertEqual(form._exec(), 'test')
            self.assertEqual(exp.var.answer, 'test')

            immediate = widgets.Form(exp, cols=1, rows=1)
            rating = widgets.RatingScale(
                immediate,
                nodes='Low;Medium;High',
                click_accepts=True,
                var='immediate_rating',
            )
            immediate.set_widget(rating, (0, 0))
            self.assertEqual(immediate._exec(), 0)
            self.assertEqual(exp.var.immediate_rating, 0)

            confirmed = widgets.Form(exp, cols=1, rows=2)
            rating = widgets.RatingScale(
                confirmed,
                nodes='Low;Medium;High',
                click_accepts=False,
                var='confirmed_rating',
            )
            confirmed.set_widget(rating, (0, 0))
            button = widgets.Button(confirmed, 'OK', var='accepted')
            confirmed.set_widget(button, (0, 1))
            self.assertEqual(confirmed._exec(), 'OK')
            self.assertEqual(exp.var.confirmed_rating, 0)
            self.assertEqual(exp.var.accepted, 'yes')

            # Existing selections are preserved rather than toggled or
            # replaced, but still need confirmation when required.
            preselected = widgets.Form(exp, cols=1, rows=2)
            choice = widgets.Checkbox(
                preselected,
                'Yes',
                checked=True,
                click_accepts=False,
                var='preselected_choice',
            )
            preselected.set_widget(choice, (0, 0))
            button = widgets.Button(preselected, 'OK')
            preselected.set_widget(button, (0, 1))
            self.assertEqual(preselected._exec(), 'OK')
            self.assertTrue(choice.checked)

            immediate = widgets.Form(exp, cols=1, rows=1)
            choice = widgets.Checkbox(
                immediate,
                'Yes',
                checked=True,
                click_accepts=True,
                var='immediate_choice',
            )
            immediate.set_widget(choice, (0, 0))
            self.assertEqual(immediate._exec(), 'Yes')
            self.assertTrue(choice.checked)

            preselected_rating = widgets.Form(exp, cols=1, rows=1)
            rating = widgets.RatingScale(
                preselected_rating,
                nodes=3,
                default=2,
                click_accepts=True,
                var='preselected_rating',
            )
            preselected_rating.set_widget(rating, (0, 0))
            self.assertEqual(preselected_rating._exec(), 2)

            # A text field with a separate OK button must not rely on Return.
            confirmed_text = widgets.Form(exp, cols=1, rows=2)
            field = widgets.TextInput(
                confirmed_text, return_accepts=False, var='confirmed_text'
            )
            confirmed_text.set_widget(field, (0, 0))
            button = widgets.Button(confirmed_text, 'OK')
            confirmed_text.set_widget(button, (0, 1))
            self.assertEqual(confirmed_text._exec(), 'OK')
            self.assertEqual(exp.var.confirmed_text, 'test')

            image = widgets.Form(exp, cols=1, rows=1)
            image_path = str(
                Path(__file__).parent.parent / 'data' / '__pool__' / 'test_images.png'
            )
            image_button = widgets.ImageButton(
                image, path=image_path, image_id='picture', var='image_choice'
            )
            image.set_widget(image_button, (0, 0))
            self.assertEqual(image._exec(), 'picture')
            self.assertEqual(exp.var.image_choice, 'yes')

    def test_unsupported_custom_input_fails_clearly(self):
        with running_experiment() as exp:
            rejecting = widgets.Form(exp, cols=1, rows=1, validator=lambda: False)
            button = widgets.Button(rejecting, 'OK', var='answer')
            rejecting.set_widget(button, (0, 0))
            with self.assertRaisesRegex(OSException, 'validator rejected'):
                rejecting._exec()

            filtered = widgets.Form(exp, cols=1, rows=1)
            field = widgets.TextInput(
                filtered,
                return_accepts=True,
                var='answer',
                key_filter=lambda key: key != 't',
            )
            filtered.set_widget(field, (0, 0))
            with self.assertRaisesRegex(OSException, 'key_filter'):
                filtered._exec()

            uncleared = widgets.Form(exp, cols=1, rows=1)
            field = widgets.TextInput(
                uncleared,
                text='draft',
                return_accepts=True,
                var='answer',
                key_filter=lambda key: key != 'backspace',
            )
            uncleared.set_widget(field, (0, 0))
            with self.assertRaisesRegex(OSException, 'cannot clear'):
                uncleared._exec()

            unsubmitted = widgets.Form(exp, cols=1, rows=1)
            field = widgets.TextInput(
                unsubmitted,
                return_accepts=True,
                var='answer',
                key_filter=lambda key: key != 'return',
            )
            unsubmitted.set_widget(field, (0, 0))
            with self.assertRaisesRegex(OSException, 'cannot submit'):
                unsubmitted._exec()

            ambiguous = widgets.Form(exp, cols=1, rows=2)
            first = widgets.Button(ambiguous, 'First')
            second = widgets.Button(ambiguous, 'Second')
            ambiguous.set_widget(first, (0, 0))
            ambiguous.set_widget(second, (0, 1))
            with self.assertRaisesRegex(OSException, 'unique accepting'):
                ambiguous._exec()

    def test_joystick_and_srbox_dummy_items(self):
        for item_type, device_attr in (('joystick', 'joystick'), ('srbox', 'srbox')):
            with self.subTest(item_type=item_type):
                with running_experiment() as exp:
                    item = exp.items.new(item_type, name='device', allow_rename=False)
                    item.var._dummy = 'yes'
                    item.var.allowed_responses = '1;2'
                    item.var.timeout = 1000
                    sequence = exp.items.new(
                        'sequence', name='sequence', allow_rename=False
                    )
                    sequence.items = [('device', 'True', True)]
                    exp.items.execute('sequence')
                    self.assertIn(exp.var.response, ('None', 1, 2))
                    self.assertIsNotNone(exp.var.response_time)
                    self.assertFalse(hasattr(exp, device_attr))


if __name__ == '__main__':
    unittest.main()
