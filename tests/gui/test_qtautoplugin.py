#!/usr/bin/env python
"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""
import unittest


class check_qtautoplugin(unittest.TestCase):
    """Tests dependent control states in auto-generated plugin interfaces."""

    def test_form_multiple_choice_dependent_controls(self):
        """Dependent control states survive refreshes and user edits."""
        item = self.win.experiment.items.new(
            _type='form_multiple_choice', name='qtautoplugin_test')
        item.open_tab()
        self.app.processEvents()
        self.assertEqual(item.var.allow_multiple, 'yes')
        self.assertFalse(item.checkbox_advance_immediately.isEnabled())
        self.assertTrue(item.line_edit_button_text.isEnabled())
        item.edit_widget()
        self.app.processEvents()
        self.assertFalse(item.checkbox_advance_immediately.isEnabled())
        self.assertTrue(item.line_edit_button_text.isEnabled())
        serialized_experiment = self.win.experiment.to_string()
        calls = 0
        original_auto_edit_widget = item.auto_edit_widget

        def auto_edit_widget():
            nonlocal calls
            calls += 1
            original_auto_edit_widget()

        item.auto_edit_widget = auto_edit_widget
        item.edit_widget()
        self.app.processEvents()
        self.assertEqual(calls, 1)
        item.checkbox_allow_multiple.click()
        self.app.processEvents()
        self.assertEqual(item.var.allow_multiple, 'no')
        self.assertTrue(item.checkbox_advance_immediately.isEnabled())
        self.assertFalse(item.line_edit_button_text.isEnabled())
        item.checkbox_advance_immediately.click()
        self.app.processEvents()
        self.assertEqual(item.var.advance_immediately, 'no')
        self.assertTrue(item.line_edit_button_text.isEnabled())
        from libqtopensesame.items.experiment import Experiment

        self.win.tabwidget.close_all()
        experiment = Experiment(self.win, 'experiment', serialized_experiment)
        self.win.open_experiment(experiment, add_to_recent=False)
        item = self.win.experiment.items['qtautoplugin_test']
        item.open_tab()
        self.app.processEvents()
        self.assertEqual(item.var.allow_multiple, 'yes')
        self.assertFalse(item.checkbox_advance_immediately.isEnabled())
        self.assertTrue(item.line_edit_button_text.isEnabled())
