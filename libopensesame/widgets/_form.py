"""
This file is part of OpenSesame.

OpenSesame is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

OpenSesame is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with OpenSesame.  If not, see <http://www.gnu.org/licenses/>.
"""

from libopensesame import type_check
from libopensesame.exceptions import InvalidFormGeometry, OSException
from openexp.canvas import canvas
from openexp.mouse import mouse
from openexp.keyboard import keyboard
from openexp._keyboard.keybabel import KeyBabel
from libopensesame.widgets.widget_factory import WidgetFactory


class Form:
    """The `Form` is a container for widgets, such as labels, etc. If you use
    the FORM_BASE plug-in in combination with OpenSesame script, you do not
    need to explicitly create a `Form` object. However, if you use Python
    inline code, you do.

    __Example__:

    ~~~ .python
    form = Form()
    label =
    Label(text='label)
    form.set_widget(label, (0,0))
    form._exec()
    ~~~

    [TOC]
    """

    def __init__(
        self,
        experiment,
        cols=2,
        rows=2,
        spacing=10,
        margins=(100, 100, 100, 100),
        theme='gray',
        item=None,
        timeout=None,
        clicks=False,
        validator=None,
    ):
        """Constructor to create a new `Form` object. You do not generally
        call this constructor directly, but use the `Form()` factory
        function,
        which is described here: [/python/common/]().

        Parameters
        ----------
        experiment : experiment
            An OpenSesame experiment.
        cols : int, list, optional
            The number of columns (as int) or a list that specifies the number
            and relative size of the columns. For example, `[1,2,1]` will
            create 3 columns where the middle one is twice as large as the
            outer ones.
        rows : int, list, optional
            Analogous to `cols`, but for the rows.
        spacing : int, optional
            The amount of empty space between widgets (in pixels).
        margins : list, optional
            The amount of empty space around the form. This is specified as a
            list, like so [top-margin, right-margin, bottom-margin, left-
            margin].
        theme : str, unicode, optional
            The theme for the widgets.
        item : item, NoneType, optional
            The item of which the form is part.
        timeout : int, float, NoneType, optional
            A timeout value in milliseconds, or None if no timeout exists.
        clicks : bool, optional
            If enabled, an auditory click is played on user interactions. This
            can help to make interactions feel smoother if there is some visual
            lag.
        validator : FunctionType, NoneType, optional
            A function that takes no arguments and returns True if the form is
            successfully validated, and False if not.
        """
        # Normalize the column and row sizes so that they add up to 1
        if isinstance(cols, int):
            self.cols = [1.0 / cols] * cols
        else:
            cols = type_check.float_list(cols, 'form columns', min_len=1)
            self.cols = [float(c) / sum(cols) for c in cols]
        if isinstance(rows, int):
            self.rows = [1.0 / rows] * rows
        else:
            rows = type_check.float_list(rows, 'form rows', min_len=1)
            self.rows = [float(r) / sum(rows) for r in rows]
        self.experiment = experiment
        self.item = item if item is not None else experiment
        self.timeout = timeout
        self.width = experiment.var.width
        self.height = experiment.var.height
        self.spacing = spacing
        self.clicks = clicks
        self.margins = type_check.float_list(
            margins, 'form margins', min_len=4, max_len=4
        )
        n_cells = len(self.cols) * len(self.rows)
        self.widgets = [None] * n_cells
        self.span = [(1, 1)] * n_cells
        self._validator = (lambda: True) if validator is None else validator
        self.canvas = canvas(
            self.experiment,
            color=self.item.var.foreground,
            background_color=self.item.var.background,
        )
        # Maps ids of WidgetFactory objects to corresponding Widgets.
        self._widget_factory_map = {}
        # Dynamically load the theme object
        theme_mod = __import__(
            'libopensesame.widgets.themes.%s' % theme, fromlist=['dummy']
        )
        theme_cls = getattr(theme_mod, theme)
        self.theme_engine = theme_cls(self)

    def __len__(self):
        """Implements the `len()` syntax.

        Returns
        -------
        int
            The number of widgets in the form.
        """
        return sum([w is not None for w in self.widgets])

    def render(self):
        """Shows the form canvas without any user interaction."""
        self.canvas.show()

    def _exec(self, focus_widget=None):
        """Executes the form.

        Parameters
        ----------
        focus_widget : widget, NoneType, optional
            A widget that is in the form and should receive a virtual mouse
            click when the form is opened. This allows you to activate a
            text_input right away, for example, so that the user doesn't have
            to click on it anymore.

        Returns
        -------
        """
        if focus_widget is not None:
            focus_widget = self._widget_instance(focus_widget)
            focus_widget.focus = True
        if len(self) == 0:
            raise InvalidFormGeometry('The form contains no widgets')
        if getattr(self.experiment, 'auto_response', False):
            return self._exec_auto_response(focus_widget)
        ms = mouse(self.experiment, buttonlist=[1, 2, 3], timeout=0)
        ms.show_cursor()
        kb = keyboard(self.experiment, timeout=0)
        kb.show_virtual_keyboard()
        babel = KeyBabel(kb)
        coroutines = {w: w.coroutine() for w in self.widgets if w is not None}
        for coroutine in coroutines.values():
            coroutine.send(None)
        self.canvas.show()
        self.start_time = None
        mousedown = False
        while True:
            if self.timed_out():
                resp = None
                break
            msg = None
            # Handle mouse clicks, including waiting until the mouse is released
            # after a mouse click.
            if mousedown:
                while any(ms.get_pressed()):
                    pass
                mousedown = False
            button, xy, timestamp = ms.get_click(visible=True)
            if button is not None:
                mousedown = True
                # Switch the focus to the newly clicked widget (if any)
                widget = self.xy_to_widget(xy)
                if widget is None:
                    continue
                if focus_widget is not None:
                    focus_widget.focus = False
                widget.focus = True
                focus_widget = widget
                msg = {
                    'type': 'click',
                    'pos': xy,
                    'button': button,
                    'timestamp': timestamp,
                }
            # Handle key presses clicks
            elif focus_widget is not None:
                key, timestamp = kb.get_key()
                modifiers = kb.get_mods()
                if key is not None:
                    msg = {
                        'type': 'key',
                        'key': babel.standard_name(key, shift='shift' in modifiers),
                        'timestamp': timestamp,
                    }
            # Send message (if any)
            if msg is None:
                continue
            resp = coroutines[focus_widget].send(msg)
            self.canvas.show()
            if resp is not None and self._validator():
                break
        kb.show_virtual_keyboard(False)
        ms.show_cursor(False)
        for coroutine in coroutines.values():
            try:
                coroutine.send({'type': 'stop'})
            except StopIteration:
                pass
        self.experiment.var.form_response = resp
        return resp

    def _exec_auto_response(self, focus_widget=None):
        """Completes a form with deterministic input for a test run.

        Regular widget coroutines process the messages, preserving their
        response variables and side effects. Custom input filters and
        validators that reject the deterministic response raise an error
        instead of waiting indefinitely.
        """
        from libopensesame.widgets._button import Button
        from libopensesame.widgets._checkbox import Checkbox
        from libopensesame.widgets._image_button import ImageButton
        from libopensesame.widgets._rating_scale import RatingScale
        from libopensesame.widgets._text_input import TextInput

        if focus_widget is not None:
            focus_widget = self._widget_instance(focus_widget)
            focus_widget.focus = True
        widgets = [w for w in self.widgets if w is not None]
        coroutines = {w: w.coroutine() for w in widgets}
        next_timestamp = self.experiment.clock.time()

        def timestamp():
            # Synthetic 1 ms spacing preserves event order without real-time
            # waits. In particular, Psycho's core.wait(0.001) can block for a
            # full refresh, which would make typing a short word take seconds.
            nonlocal next_timestamp
            next_timestamp += 1
            return next_timestamp

        def send_key(widget, name):
            nonlocal focus_widget
            if focus_widget is not None:
                focus_widget.focus = False
            widget.focus = True
            focus_widget = widget
            event = {'type': 'key', 'key': name, 'timestamp': timestamp()}
            return coroutines[widget].send(event)

        def send_click(widget, pos=None):
            nonlocal focus_widget
            if focus_widget is not None:
                focus_widget.focus = False
            widget.focus = True
            focus_widget = widget
            if pos is None:
                x, y, w, h = widget.rect
                pos = x + w / 2, y + h / 2
            event = {'type': 'click', 'pos': pos, 'button': 1, 'timestamp': timestamp()}
            return coroutines[widget].send(event)

        def enter_text(widget):
            # TextInput.coroutine() places the caret at the end. Clear any
            # initial text so that it is not duplicated by the emulated typing.
            desired = 'test'
            # Bound clearing even for a stateful custom key filter.
            for _ in range(len(widget.text)):
                if not widget._key_filter('backspace'):
                    raise OSException(
                        'auto_response cannot clear text_input '
                        f'{widget.var!r}: backspace is rejected by key_filter'
                    )
                send_key(widget, 'backspace')
            if widget.text:
                raise OSException(
                    'auto_response cannot clear text_input '
                    f'{widget.var!r} with backspace'
                )
            for char in desired:
                name = 'space' if char == ' ' else char
                if not widget._key_filter(name):
                    raise OSException(
                        'auto_response cannot enter the text '
                        f'{desired!r} in text_input {widget.var!r}: key '
                        f'{name!r} is rejected by key_filter'
                    )
                send_key(widget, name)
            if widget.text != desired:
                raise OSException(
                    'auto_response could not enter the expected text in '
                    f'text_input {widget.var!r}'
                )
            if widget.return_accepts:
                if not widget._key_filter('return'):
                    raise OSException(
                        'auto_response cannot submit text_input '
                        f'{widget.var!r}: return is rejected by key_filter'
                    )
                return send_key(widget, 'return')
            return None

        def select_choice(widget):
            # Preserve an existing selection instead of toggling it off or
            # replacing it. The caller decides whether an OK click is still
            # required; a validator always gets the final say.
            if isinstance(widget, Checkbox) and widget.checked:
                return widget.text
            if isinstance(widget, RatingScale) and widget.value is not None:
                return widget.value
            if isinstance(widget, RatingScale):
                if not widget.pos_list:
                    raise OSException(
                        'auto_response cannot select a rating_scale without nodes'
                    )
                x, y = widget.pos_list[0]
                size = widget.box_size
                return send_click(widget, (x + size / 2, y + size / 2))
            return send_click(widget)

        def accepted(response):
            if response is None:
                return False
            self.canvas.show()
            return self._validator()

        def finish(response):
            if accepted(response):
                self.experiment.var.form_response = response
                return True
            return False

        item_type = getattr(self.item, 'item_type', None)
        text_inputs = [w for w in widgets if isinstance(w, TextInput)]
        choices = [w for w in widgets if isinstance(w, (Checkbox, RatingScale))]
        buttons = [
            w
            for w in widgets
            if isinstance(w, (Button, ImageButton)) and not isinstance(w, Checkbox)
        ]

        try:
            for coroutine in coroutines.values():
                coroutine.send(None)
            self.canvas.show()
            self.start_time = None
            response = None
            for widget in text_inputs:
                response = enter_text(widget)
                # These plugins have additional required actions. Do not let
                # an intermediate Return response bypass them.
                if item_type not in (
                    'form_text_display',
                    'form_multiple_choice',
                    'form_consent',
                ):
                    if finish(response):
                        return response

            if item_type == 'form_consent':
                # Never fall back to the decline button.
                accept_text = self.item.experiment.syntax.eval_text(
                    self.item.var.get('accept_text', _eval=False)
                )
                accept_buttons = [w for w in buttons if w.var == 'accept_status']
                if not accept_buttons:
                    accept_buttons = [w for w in buttons if w.text == accept_text]
                checkboxes = [w for w in choices if isinstance(w, Checkbox)]
                if len(accept_buttons) != 1 or len(checkboxes) != 1:
                    raise OSException(
                        'auto_response could not identify the consent '
                        'checkbox and accept button'
                    )
                # Consent requires both actions even if the checkbox itself
                # accepts clicks. Never return before the accept button.
                select_choice(checkboxes[0])
                response = send_click(accept_buttons[0])
            elif item_type == 'form_multiple_choice':
                # Select one option, not every option. Use OK when required.
                if not choices:
                    raise OSException(
                        'auto_response found no options in form_multiple_choice'
                    )
                choice = choices[0]
                response = select_choice(choice)
                if getattr(choice, 'click_accepts', False):
                    if finish(response):
                        return response
                    raise OSException(
                        'auto_response could not complete the form: the form '
                        'validator rejected the deterministic response'
                    )
                # A non-immediate choice only selects an option. Confirmation
                # is required even when the option was already selected.
                if len(buttons) != 1:
                    raise OSException(
                        'auto_response could not identify the OK button '
                        'in form_multiple_choice'
                    )
                response = send_click(buttons[0])
            else:
                if choices:
                    choice = choices[0]
                    response = select_choice(choice)
                    if getattr(choice, 'click_accepts', False):
                        if finish(response):
                            return response
                        raise OSException(
                            'auto_response could not complete the form: the '
                            'form validator rejected the deterministic '
                            'response'
                        )
                    # As above, selection alone does not confirm the form.
                    if len(buttons) != 1:
                        raise OSException(
                            'auto_response could not identify a unique '
                            'accepting button in the form'
                        )
                    response = send_click(buttons[0])
                elif buttons:
                    if len(buttons) != 1:
                        raise OSException(
                            'auto_response could not identify a unique '
                            'accepting button in the form'
                        )
                    response = send_click(buttons[0])
                elif not text_inputs:
                    raise OSException(
                        'auto_response found no interactive widgets in the form'
                    )

            if finish(response):
                return response
            raise OSException(
                'auto_response could not complete the form: the form '
                'validator rejected the deterministic response'
            )
        finally:
            for coroutine in coroutines.values():
                try:
                    coroutine.send({'type': 'stop'})
                except StopIteration:
                    pass

    def timed_out(self):
        """
        visible: False

        returns:
                desc:	True if a timeout occurred, False otherwise.
                type:	bool
        """
        if self.timeout is None:
            return False
        if self.start_time is None:
            self.start_time = self.item.clock.time()
            return False
        return self.item.clock.time() - self.start_time >= self.timeout

    def cell_index(self, pos):
        """Converts a position to a cell index. A cell index corresponds to
        the number of the cell in the form, from left-to-right, top-to-bottom.

        Parameters
        ----------
        pos : int, tuple
            A position in the form, which can be an index (int) or a (column,
            row) tuple.

        Returns
        -------
        int
            A cell index.
        """
        if type(pos) == int:
            return pos
        if type(pos) in (tuple, list) and len(pos) == 2:
            return pos[1] * len(self.cols) + pos[0]
        raise InvalidFormGeometry(f'{pos} is an invalid position in the form')

    def validate_geometry(self):
        for index1 in range(len(self.widgets)):
            if self.widgets[index1] is None:
                continue
            l = self.get_cell(index1)
            colspan, rowspan = self.span[index1]
            for col in range(l[0], l[0] + colspan):
                for row in range(l[1], l[1] + rowspan):
                    index2 = self.cell_index((col, row))
                    if index1 == index2:
                        continue
                    if len(self.widgets) <= index2:
                        raise InvalidFormGeometry(
                            f'The widget at position ({l[0]}, {l[1]}) falls '
                            f'outside of your form'
                        )
                    if self.widgets[index2] is not None:
                        raise InvalidFormGeometry(
                            f'The widget at position ({l[0]}, {l[1]}) '
                            f'overlaps with another widget'
                        )

    def get_cell(self, index):
        """
        Returns the position of a widget

        Arguments:
        index -- the index of the widget

        Returns:
        A (column, row, column_span, row_span) tuple
        """
        index = self.cell_index(index)
        col = index % len(self.cols)
        row = index // len(self.cols)
        colspan, rowspan = self.span[index]
        return col, row, colspan, rowspan

    def get_rect(self, index):
        """
        Returns the boundary area for a given cell

        Arguments:
        index -- a cell index

        Returns:
        A (left, top, width, height) tuple
        """
        col = index % len(self.cols)
        row = index // len(self.cols)
        colspan, rowspan = self.span[index]
        effective_width = self.width - self.margins[1] - self.margins[3]
        effective_height = self.height - self.margins[0] - self.margins[2]
        x1 = effective_width * sum(self.cols[:col]) + self.spacing
        y1 = effective_height * sum(self.rows[:row]) + self.spacing
        x2 = effective_width * sum(self.cols[: col + colspan]) - self.spacing
        y2 = effective_height * sum(self.rows[: row + rowspan]) - self.spacing
        w = x2 - x1
        h = y2 - y1
        if w <= 0 or h <= 0:
            raise InvalidFormGeometry(
                'There is not enough space to show '
                'some form widgets. Please modify the '
                'form geometry!'
            )
        x = x1 + self.margins[3]
        y = y1 + self.margins[0]
        x -= self.width / 2
        y -= self.height / 2
        return x, y, w, h

    def set_widget(self, widget, pos, colspan=1, rowspan=1):
        """Adds a widget to the form.

        Parameters
        ----------
        widget : widget
            The widget to add.
        pos : int, tuple
            The position to add the widget, which can be an index or a (column,
            row) tuple.
        colspan : int, optional
            The number of columns that the widget should span.
        rowspan : int, optional
            The number of rows that the widget should span.
        """
        index = self.cell_index(pos)
        if index >= len(self.widgets):
            raise InvalidFormGeometry(f'Widget position ({pos}) is outside of the form')
        if not isinstance(colspan, int) or colspan < 1 or colspan > len(self.cols):
            raise InvalidFormGeometry(
                f'Column span {colspan} is invalid (i.e. too large, too '
                f'small, or not a number)'
            )
        if not isinstance(rowspan, int) or rowspan < 1 or rowspan > len(self.rows):
            raise InvalidFormGeometry(
                f'Row span {rowspan} is invalid (i.e. too large, too '
                f'small, or not a number)'
            )
        widget = self._widget_instance(widget)
        self.widgets[index] = widget
        self.span[index] = colspan, rowspan
        widget.set_rect(self.get_rect(index))

    def xy_to_index(self, xy):
        """Converts a coordinate in pixels to a cell index. This allows you to
        determine on which widget a user has clicked.

        Parameters
        ----------
        xy : tuple
            An (x,y) coordinates tuple.

        Returns
        -------
        int
            A cell index.
        """
        for index in range(len(self.widgets)):
            x, y, w, h = self.get_rect(index)
            if x <= xy[0] and x + w >= xy[0] and y <= xy[1] and y + h >= xy[1]:
                return index
        return None

    def xy_to_widget(self, xy):

        index = self.xy_to_index(xy)
        if index is None:
            return None
        return self.widgets[index]

    def _widget_instance(self, widget):
        """Takes a Widget or WidgetFactory and returns a Widget. If a
        WidgetFactory has already been instantiated before, the Widget instance
        is retrieved and returned.
        """
        if isinstance(widget, WidgetFactory):
            widget = widget.construct(self)
        return widget


form = Form
