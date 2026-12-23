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
from qtpy.QtWidgets import QSizePolicy, QTabWidget, QVBoxLayout, QWidget
import ast
from libopensesame.inline_script import InlineScript as InlineScriptRuntime
from libopensesame.oslogging import oslogger
from libqtopensesame.items.qtitem import QtItem
from libqtopensesame.misc.translate import translation_context
from pyqt_code_editor.code_editors import create_editor
from pyqt_code_editor.environment_manager import environment_manager
_ = translation_context('inline_script', category='item')


# This import prefix helps Jedi know about the Python workspace API. It also
# tells ruff to ignore certain errors, such as imports not at the top (E402)
# which do not make sense in the context of OpenSesame.
IMPORT_PREFIX = '''# ruff: noqa: E402
# ruff: noqa: F401
from libopensesame.python_workspace_api import (
    # Core factory functions
    Experiment, Form, Canvas, Keyboard, Mouse, Sampler, Synth,
    # Canvas elements
    Rect, Line, Text, Ellipse, Circle, FixDot, Gabor, NoisePatch, Image, Arrow,
    Polygon,
    # Widget factories
    Label, Button, ImageWidget, ImageButton, TextInput, RatingScale, Checkbox,
    # Utility functions
    copy_sketchpad, reset_feedback, set_subject_nr, sometimes, pause,
    register_cleanup_function, xy_from_polar, xy_to_polar, xy_distance,
    xy_circle, xy_grid, xy_random
)

# Available objects with type hints for Jedi
from libopensesame.experiment import Experiment
exp: Experiment = None  # type: ignore
from libopensesame.var_store import VarStore
var: VarStore = None # type: ignore
from libopensesame.item_store import ItemStore
items: ItemStore = None  # type: ignore
from openexp._clock.clock import Clock
clock: Clock = None  # type: ignore
from openexp._log.log import Log
log: Log = None  # type: ignore
from libopensesame.response_store import ResponseStore
responses: ResponseStore = None  # type: ignore
data_files: list = None  # type: ignore
AbortCoroutines: Exception = None  # type: ignore
from libopensesame.file_pool_store import FilePoolStore
pool: FilePoolStore = None  # type: ignore
win: object = None  # type: ignore
eyetracker: object = None  # type: ignore
width: int = None  # type: ignore
height: int = None  # type: ignore
subject_nr: int = None  # type: ignore
subject_parity: int = None  # type: ignore
foreground: str = None  # type: ignore
background: str = None  # type: ignore
average_response_time: float = None  # type: ignore
avg_rt: float = None  # type: ignore
accuracy: float = None  # type: ignore
acc: float = None  # type: ignore
correct: bool = None  # type: ignore
response: str = None  # type: ignore
response_time: float = None  # type: ignore
'''


class InlineScript(InlineScriptRuntime, QtItem):
    """The inline_script GUI controls"""
    reference_doc = '''# Instructions for Python in inline_script items in OpenSesame

- Stimulus preparation should be done in Prepare phase. Stimulus presentation, response collection, etc. should be done in Run phase. The Prepare and Run phase are tabs in the `inline_script` GUI item. When providing scripts to the user, use the START_PREPARE_PHASE and START_RUN_PHASE comments to clearly indicate what goes where.
- Canvas, Keyboard, FixDot, Rect, Circle, xy_random, responses, clock, etc. are always available and do not need to be imported.
- The code comments and the API documentation are for you. You don't need to include this verbatim in your responses.
- Variables defined in loop item are globals in inline_script

# Canvas class API Reference

Canvas is used for visual stimulus presentation. Create canvases, draw on them, and show them on screen. Drawing methods accept applicable style keywords, such as `color`, `background_color`, `fill`, `penwidth`, `font_family`, `font_size`, `font_bold`, `font_italic`, `font_underline`, and `html`. Colors can be names, hex, RGB tuples, or CSS strings.

## Examples
```python
# Basic drawing and display
canvas = Canvas()
canvas.fixdot(color='black')
canvas.circle(0, -100, 50, fill=True, color='red')
canvas.text('Hello', y=100, font_size=24)
timestamp = canvas.show()

# Named elements with interaction
canvas = Canvas()
canvas['target'] = Circle(100, 0, 30, color='green')
canvas['feedback'] = Text('Click the circle!')
canvas.show()
mouse = Mouse()
button, (x, y), time = mouse.get_click()
if 'target' in canvas.elements_at(x, y):
    canvas['feedback'].text = 'Hit!'
    canvas.show()
```

## API
```python
Canvas(color=None, background_color=None, **style_args) -> Canvas
canvas.line(sx: float, sy: float, ex: float, ey: float, **style_args) -> str
canvas.arrow(sx: float, sy: float, ex: float, ey: float, body_length: float = 0.8, body_width: float = 0.5, head_width: float = 30, **style_args) -> str
canvas.rect(x: float, y: float, w: float, h: float, **style_args) -> str
canvas.circle(x: float, y: float, r: float, **style_args) -> str
canvas.ellipse(x: float, y: float, w: float, h: float, **style_args) -> str
canvas.polygon(vertices: List[Tuple[float, float]], **style_args) -> str
canvas.text(text: str, center: bool = True, x: float = None, y: float = None, max_width: float = None, **style_args) -> str
canvas.text_size(text: str, center: bool = True, max_width: float = None, **style_args) -> Tuple[float, float]
canvas.image(fname: str, center: bool = True, x: float = None, y: float = None, scale: float = None, rotation: float = None) -> str
canvas.fixdot(x: float = None, y: float = None, style: str = 'default', **style_args) -> str
canvas.gabor(x: float, y: float, orient: float, freq: float, env: str = 'gaussian', size: int = 96, stdev: float = 12, phase: float = 0, col1: str = 'white', col2: str = 'black', bgmode: str = 'avg') -> str
canvas.noise_patch(x: float, y: float, env: str = 'gaussian', size: int = 96, stdev: float = 12, col1: str = 'white', col2: str = 'black', bgmode: str = 'avg') -> str
canvas.show() -> float
canvas.prepare() -> None
canvas.clear(**style_args) -> None
canvas.elements_at(x: float, y: float) -> List[str]
canvas.width: int
canvas.height: int
canvas.size: Tuple[int, int]
```

# Keyboard Class API Reference

Keyboard collects key presses from participants. Create instances with `Keyboard()`. Response keywords `timeout` and `keylist` can be passed to constructor or methods. Key names are case-insensitive and include letters, numbers, arrow keys ('up', 'down', 'left', 'right'), and special keys ('space', 'return', 'escape').

## Examples
```python
# Basic response collection
kb = Keyboard()
start_time = clock.time()
key, end_time = kb.get_key()
rt = end_time - start_time

# Multiple choice with timeout
kb = Keyboard(keylist=['1', '2', '3'], timeout=5000)
key, time = kb.get_key()
if key is None:
    print('No response!')

# Check modifiers
key, time = kb.get_key()
if 'shift' in kb.get_mods():
    print('Shift was pressed!')
```

## API
```python
Keyboard(timeout: int = None, keylist: List[str] = None) -> Keyboard
keyboard.get_key(**resp_args) -> Tuple[str, float]
keyboard.get_key_release(**resp_args) -> Tuple[str, float]
keyboard.get_mods() -> List[str]
keyboard.flush() -> bool
keyboard.timeout: int
keyboard.keylist: List[str]
```

# Mouse Class API Reference

Mouse collects mouse input including clicks, position, and button states. Create instances with `Mouse()`. Button numbers: 1=left, 2=middle, 3=right, 4=scroll up, 5=scroll down. Response keywords: `timeout`, `buttonlist`, `visible`.

## Examples
```python
# Get click with coordinates
mouse = Mouse()
button, (x, y), timestamp = mouse.get_click()
print(f'Clicked button {button} at ({x}, {y})')

# Track cursor movement
mouse = Mouse()
canvas = Canvas()
for t in clock.loop_for(5000):
    (x, y), timestamp = mouse.get_pos()
    canvas.clear()
    canvas.fixdot(x, y)
    canvas.show()
```

## API
```python
Mouse(timeout: int = None, buttonlist: List[int] = None) -> Mouse
mouse.get_click(**resp_args) -> Tuple[int, Tuple[float, float], float]
mouse.get_click_release(**resp_args) -> Tuple[int, Tuple[float, float], float]
mouse.get_pos() -> Tuple[Tuple[float, float], float]
mouse.get_pressed() -> Tuple[bool, bool, bool]
mouse.flush() -> bool
mouse.show_cursor(show: bool = True) -> None
mouse.set_pos(pos: Tuple[float, float] = (0, 0)) -> None
mouse.synonyms(button: Union[int, str]) -> List[Union[int, str]]
```

# Sampler Class API Reference

Sampler plays sound files from the file pool. Supports WAV, MP3, and OGG formats. Playback keywords: `volume` (0-1), `pitch` (speed multiplier), `pan` (-1 to 1), `duration` (ms), `fade_in` (ms), `block` (bool).

## Examples
```python
# Play a sound
sound = Sampler(pool['beep.wav'])
sound.play()

# Background music with control
music = Sampler(pool['music.ogg'], volume=0.3)
music.play(block=False)
clock.sleep(5000)
music.stop()

# Stereo and pitch effects
sound = Sampler(pool['tone.wav'])
sound.play(pan='left', pitch=1.5)
```

## API
```python
Sampler(src: str, **playback_args) -> Sampler
sampler.play(**playback_args) -> None
sampler.stop() -> None
sampler.pause() -> None
sampler.resume() -> None
sampler.is_playing() -> bool
sampler.wait() -> None
sampler.volume: float
sampler.pitch: float
sampler.pan: float
sampler.duration: float
sampler.fade_in: float
sampler.block: bool
```

# clock Object API Reference

The `clock` singleton provides timing functions. All times are in milliseconds.

## Examples
```python
# Measure reaction time
kb = Keyboard()
t0 = clock.time()
key, t1 = kb.get_key()
rt = t1 - t0

# Create timed displays
fixation = Canvas()
fixation.fixdot()
fixation.show()
clock.sleep(500)
stimulus = Canvas()
stimulus.text('Stimulus')
stimulus.show()

# Poll for a response during a 5000 ms interval
kb = Keyboard(timeout=100)
for ms in clock.loop_for(5000):
    key, timestamp = kb.get_key()
    if key is not None:
        print(f'Response at {timestamp} ms')
        break
```

## API
```python
clock.time() -> float
clock.sleep(ms: float) -> None
clock.loop_for(ms: float, throttle: float = None, t0: float = None) -> Iterator[float]
clock.once_in_a_while(ms: float = 1000) -> bool
```

# log Object API Reference

The `log` singleton handles data logging to files. Write individual messages or all experiment variables.

## Examples
```python
# Write all variables (like logger item)
log.write_vars()

# Write specific variables
log.write_vars(['response_time', 'correct', 'subject_nr'])

# Write custom messages
log('Trial started')
log.write(f'RT: {rt}')
```

## API
```python
log.write(msg: str, newline: bool = True) -> None
log.write_vars(var_list: List[str] = None) -> None
log.open(path: str) -> None
log.close() -> None
log(msg: str) -> None
```

# responses Object API Reference

The `responses` singleton stores response history and calculates accuracy/RT feedback. Responses are stored in reverse chronological order (newest first). Adding responses automatically updates variables like `response`, `correct`, `acc`, and `avg_rt`.

## Examples
```python
# Add a response
kb = Keyboard()
start = clock.time()
key, end = kb.get_key()
correct = 1 if key == correct_response else 0
responses.add(response=key, correct=correct, response_time=end-start)

# Check performance
print(f"Accuracy: {acc}%")

# Analyze recent responses
for r in responses[:10]:
    if r.correct == 1 and r.response_time < 500:
        print("Fast correct!")
```

## API
```python
responses.add(response=None, correct: int = None, response_time: float = None, item: str = None, feedback: bool = True) -> None
responses.clear() -> None
responses.reset_feedback() -> None
len(responses) -> int
responses[index] -> Response
for response in responses: ...
response.response: Any
response.correct: int
response.response_time: float
response.item: str
response.feedback: bool
```

# pool Object API Reference

The `pool` singleton provides dict-like access to the file pool. Files can be in the temporary pool folder or the __pool__ subfolder of the experiment.

## Examples
```python
# Get file paths
image_path = pool['stimulus.png']
sound_path = pool['beep.wav']

# Check existence
if 'image.png' in pool:
    canvas.image(pool['image.png'])

# Add external file
pool.add('/home/user/photo.jpg', 'stimulus.jpg')
```

## API
```python
pool[filename: str] -> str
filename in pool -> bool
del pool[filename] -> None
len(pool) -> int
for filename in pool: ...
pool.add(path: str, new_name: str = None) -> None
pool.rename(old_path: str, new_path: str) -> None
pool.folder() -> str
pool.folders(include_fallback_folder: bool = True, include_experiment_path: bool = False) -> List[str]
pool.fallback_folder() -> str
pool.files() -> List[str]
pool.size() -> int
pool.in_folder(path: str) -> bool
```

# Miscellaneous Functions API Reference

# Synthesize a tone and return it as a Sampler object.
Synth(osc: Literal['sine','saw','square','white_noise'] = 'sine', freq: Union[int, str] = 440, length: int = 100, attack: int = 0, decay: int = 5, **playback_args) -> Sampler
# Return a copy of a sketchpad's canvas by the item name.
copy_sketchpad(name: str) -> Canvas
# Pause the experiment until externally resumed.
pause() -> None
# Register a function to be executed after the experiment ends (incl. crashes).
register_cleanup_function(fnc: Callable[[], None]) -> None
# Mark all existing responses as excluded from future feedback calculations.
# This does not clear the response history or reset acc/avg_rt directly.
reset_feedback() -> None
# Set the subject number and derived parity (even/odd).
set_subject_nr(nr: int) -> None
# Return True with probability p.
sometimes(p: float = 0.5) -> bool
# Generate n (x,y) coordinates arranged on a circle.
xy_circle(n: int, rho: float, phi0: float = 0, pole: Tuple[float, float] = (0, 0)) -> List[Tuple[float, float]]
# Compute Euclidean distance between two points.
xy_distance(x1: float, y1: float, x2: float, y2: float) -> float
# Convert polar (rho, phi° clockwise) to Cartesian (x,y).
xy_from_polar(rho: float, phi: float, pole: Tuple[float, float] = (0, 0)) -> Tuple[float, float]
# Generate (x,y) coordinates in a grid arrangement.
xy_grid(n: Union[int, Tuple[int, int]], spacing: Union[float, Tuple[float, float]], pole: Tuple[float, float] = (0, 0)) -> List[Tuple[float, float]]
# Generate n random (x,y) coordinates with a minimum inter-point distance.
xy_random(n: int, width: float, height: float, min_dist: float = 0, pole: Tuple[float, float] = (0, 0)) -> List[Tuple[float, float]]
# Convert Cartesian (x,y) to polar (rho, phi counterclockwise).
xy_to_polar(x: float, y: float, pole: Tuple[float, float] = (0, 0)) -> Tuple[float, float]

# Complete inline_script example. The phase markers are instructions for the
# editing tools, not code that needs to be included in the item.
# START_PREPARE_PHASE
search_canvas = Canvas()  # Uppercase. Never pass exp. Do not import from openexp.
search_canvas += FixDot()
for x, y in xy_random(6, width=200, height=200, min_dist=40):
    search_canvas += Rect(x=x-10, y=y+10, w=20, h=20, fill=True)
my_keyboard = Keyboard(keylist=['z', 'm'], timeout=2000)  # Timeout after 2000 ms.
# END_PREPARE_PHASE
# START_RUN_PHASE
t0 = search_canvas.show()
key, t1 = my_keyboard.get_key()  # key is None when a timeout occurs.
response_time = t1 - t0
correct = 1 if key == correct_response else 0  # Assumes correct_response exists.
responses.add(response=key, correct=correct, response_time=response_time)
# END_RUN_PHASE
'''
    
    description = _('Executes Python code')
    help_url = 'manual/python/about'
    language = 'python'

    def __init__(self, name, experiment, string=None):
        self._var_cache = None
        InlineScriptRuntime.__init__(self, name, experiment, string)
        QtItem.__init__(self)

    def apply_edit_changes(self):
        sp = self._prepare_editor.toPlainText()
        sr = self._run_editor.toPlainText()
        self._prepare_editor.set_modified(False)
        self._run_editor.set_modified(False)
        self.var._prepare = sp
        self.var._run = sr
        self._var_cache = None
        super().apply_edit_changes()
        
    def _prepare_modified(self, editor, modified):
        self._tab_widget.setTabText(
            0, ('* ' if modified else '') + _('Prepare'))
        
    def _run_modified(self, editor, modified):
        self._tab_widget.setTabText(
            1, ('* ' if modified else '') + _('Run'))

    def set_focus(self):
        self._tab_widget.setFocus()

    def init_edit_widget(self):
        super().init_edit_widget(stretch=False)
        
        # Create tab widget manually since pyqt_code_editor doesn't provide one
        self._tab_widget = QTabWidget()
        self._tab_widget.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Expanding
        )
        self._tab_widget.setTabsClosable(False)
        self._tab_widget.currentChanged.connect(self.update_script_prefix)
        
        # Create prepare phase editor
        prepare_container = QWidget()
        prepare_layout = QVBoxLayout(prepare_container)
        prepare_layout.setContentsMargins(0, 0, 0, 0)
        self._prepare_editor = create_editor(language=self.language,
                                             parent=prepare_container)
        self._prepare_editor.modification_changed.connect(self._prepare_modified)
        prepare_layout.addWidget(self._prepare_editor)
        
        # Create run phase editor
        run_container = QWidget()
        run_layout = QVBoxLayout(run_container)
        run_layout.setContentsMargins(0, 0, 0, 0)
        self._run_editor = create_editor(language=self.language,
                                         parent=run_container)
        self._run_editor.modification_changed.connect(self._run_modified)
        run_layout.addWidget(self._run_editor)
        
        # Add tabs
        self._tab_widget.addTab(prepare_container, _('Prepare'))
        self._tab_widget.addTab(run_container, _('Run'))
        
        # Set up focus out events
        self._run_editor.lost_focus.connect(self._editor_focus_out)
        self._prepare_editor.lost_focus.connect(self._editor_focus_out)
        
        self.edit_vbox.addWidget(self._tab_widget)
        
        # Set initial tab
        if not self.var._run and self.var._prepare:
            self._tab_widget.setCurrentIndex(0)
        else:
            self._tab_widget.setCurrentIndex(1)

    def edit_widget(self):
        super().edit_widget()
        _prepare = safe_decode(self.var._prepare)
        if _prepare != self._prepare_editor.toPlainText():
            self._prepare_editor.setPlainText(_prepare)
        _run = safe_decode(self.var._run)
        if _run != self._run_editor.toPlainText():
            self._run_editor.setPlainText(_run)

    def get_ready(self):
        if self.container_widget is None:
            return
        self.apply_edit_changes()
        
    def update_script_prefix(self):
        """Determines the prefix for the inline script. This consists of a set of
        manually crafted import statements and object definitions as specified
        in IMPORT_PREFIX, followed by the prepare and run scripts of all items
        except the phase of the current one.
        """
        scripts = [IMPORT_PREFIX]
        index = self._tab_widget.currentIndex()
        for item in self.experiment.items.values():
            # For inline_scripts, we simply include the scripts
            if item.item_type == 'inline_script':
                if item != self or index == 1:
                    scripts.append(f'''
# START_PREPARE_PHASE (item: {item.name})
{item.var._prepare}
# END_PREPARE_PHASE (item: {item.name})
''')        
                if item != self or index == 0:
                    scripts.append(f'''
# START_RUN_PHASE (item: {item.name})
{item.var._run}
# END_RUN_PHASE (item: {item.name})
''')
            # For loop items, we include directions to ignore the variables
            # offered by that item
            else:
                scripts.append(
                    f'# Variables defined in {item.name}')
                for colname, value in item.var_info():
                    scripts.append(
                        f'{colname}: {(value).__class__.__name__} = None  # type: ignore')
        environment_manager.prefix = '\n'.join(scripts)
        print(environment_manager.prefix)
        
    def open_tab(self, select_in_tree=True, **kwargs):
        super().open_tab(select_in_tree=select_in_tree, **kwargs)
        if 'phase' not in kwargs:
            return
        tab_index = 1 if kwargs['phase'] == 'run' else 0
        self._tab_widget.setCurrentIndex(tab_index)
        # The line number is always passed as the first optional argument
        if 'args' in kwargs:
            line = int(kwargs['args'][0])
            edit = self._prepare_editor if tab_index == 0 else self._run_editor
            # Move cursor to the specified line
            cursor = edit.textCursor()
            cursor.movePosition(cursor.Start)
            cursor.movePosition(cursor.Down, cursor.MoveAnchor, line - 1)
            edit.setTextCursor(cursor)
            edit.centerCursor()
            
    def show_tab(self):
        self.update_script_prefix()
        super().show_tab()

    def var_info(self):
        if self._var_cache is None:
            script = self.var.get('_prepare', _eval=False, default='') + \
                self.var.get('_run', _eval=False, default='')
            self._var_cache = [
                (key, None) for key in self._extract_assignments(script)]
        return super().var_info() + self._var_cache
    
    @staticmethod
    def _extract_assignments(script):
        """Extracts variables that are assigned in the script.
        
        Parameters
        ----------
        script: str
        
        Returns
        -------
        list
            A list of extracted variable names
        """
        def inner(body, only_globals=False):
            assignments = []
            for element in body:
                if isinstance(element, ast.Attribute):
                    assignments += [target.attr for target in element.targets
                                    if element.value == 'var']
                elif isinstance(element, ast.Assign) and not only_globals:
                    for target in element.targets:
                        if isinstance(target, ast.Attribute):
                            # Oldschool assignments to variable store
                            if target.value.id == 'var':
                                assignments.append(target.attr)
                        else:
                            assignments.append(target.id)
                elif isinstance(element, ast.Global):
                    assignments += element.names
                elif hasattr(element, 'body'):
                    assignments += inner(
                        element.body,
                        only_globals=isinstance(element, ast.FunctionDef))
            return assignments
        
        try:
            return inner(ast.parse(script).body)
        except Exception as e:
            oslogger.debug(f'failed to extract assignments: {e}')
            return []


# Alias for backwards compatibility
inline_script = InlineScript