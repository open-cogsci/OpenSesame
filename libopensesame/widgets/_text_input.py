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
from libopensesame.encoding import safe_decode
from libopensesame.widgets._label import Label


class TextInput(Label):

    """The text_input widget allows the participant to enter multi-character
    responses. (This widget has no relation to the text_input plug-in, which
    was created before forms where added to OpenSesame.)

    __Example (OpenSesame
    script):__

    ~~~
    widget 0 0 1 1 text_input var='response'
    return_accepts='yes'
    ~~~

    __Example (Python):__

    ~~~ .python
    form = Form()
    text_input = TextInput(var='response', return_accepts=True)
    form.set_widget(text_input, (0,0))
    form._exec()
    ~~~

    [TOC]
    """
    def __init__(
            self,
            form,
            text='',
            frame=True,
            center=False,
            stub='Type here ...',
            return_accepts=False,
            var=None,
            key_filter=None
    ):
        """Constructor to create a new `TextInput` object. You do not
        generally
        call this constructor directly, but use the `TextInput()`
        factory
        function, which is described here: [/python/common/]().

        Parameters
        ----------
        form : form
            The parent form.
        text : str, unicode, optional
            The text to start with.
        frame : bool, optional
            Indicates whether a frame should be drawn around the widget.
        center : bool, optional
            Indicates whether the text should be centered.
        stub : str, unicode, optional
            A text string that should be shown whenever the user has not
            entered any text.
        return_accepts : bool, optional
            Indicates whether a return press should accept and close the form.
        var : str, unicode, NoneType, optional
            The name of the experimental variable that should be used to log
            the widget status.
        key_filter : FunctionType, NoneType, optional
            A function that takes a key as a single argument and return True if
            the key should be accepted and False otherwise. This can also
            filter out keys such as return and backspace, but not Escape.
        """
        if isinstance(return_accepts, str):
            return_accepts = return_accepts == 'yes'
        Label.__init__(self, form, text, frame=frame, center=center)
        self.type = 'text_input'
        self.stub = safe_decode(stub)
        self.prompt = '\u2038'
        self.html = False
        self.return_accepts = return_accepts
        self.var = var
        self.text = safe_decode(text)
        self.set_var(text)
        self.caret_pos = len(self.text)
        self._key_filter = (
            lambda k: True) if key_filter is None else key_filter

    def _update(self):
        """Draws the widget."""
        if self.frame:
            if self.focus:
                self._update_frame(self.rect, style='active')
            else:
                self._update_frame(self.rect, style='light')
        if self.text == '' and not self.focus:
            self._update_text(self.stub)
        elif self.focus:
            self._update_text(
                self.text[:self.caret_pos] +
                self.prompt +
                self.text[self.caret_pos:]
            )
        else:
            self._update_text(self.text)

    def _insert(self, txt):

        self.text = (
            self.text[:self.caret_pos] +
            txt +
            self.text[self.caret_pos:]
        )
        self.caret_pos += len(txt)

    def coroutine(self):
        """Implements the interaction."""
        self.caret_pos = len(self.text)
        retval = None
        while True:
            d = yield retval
            retval = None
            if d['type'] == 'stop':
                break
            if d['type'] != 'key':
                continue
            key = d['key']
            if not self._key_filter(key):
                continue
            if key == 'space':
                self._insert(' ')
            elif key == 'backspace':
                self.text = (
                    self.text[:self.caret_pos - 1] +
                    self.text[self.caret_pos:]
                )
                self.caret_pos = max(0, self.caret_pos - 1)
            elif key == 'delete':
                self.text = (
                    self.text[:self.caret_pos] +
                    self.text[self.caret_pos + 1:]
                )
            elif key in ('return', 'enter'):
                if self.return_accepts:
                    retval = self.text
                else:
                    self._insert('\n')
            elif key in ('home', 'page up'):
                self.caret_pos = 0
            elif key in ('end', 'page down'):
                self.caret_pos = len(self.text)
            elif key == 'left':
                self.caret_pos = max(0, self.caret_pos - 1)
            elif key == 'right':
                self.caret_pos = min(len(self.text), self.caret_pos + 1)
            elif len(key) == 1:
                self._insert(key)
            self._update()
            self.set_var(self.text)


text_input = TextInput
