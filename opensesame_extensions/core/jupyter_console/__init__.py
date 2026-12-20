"""A Jupyter console"""

label = "Show console"
tooltip = "Show the Jupyter console and the workspace explorer"
priority = 101
icon = "os-debug"
settings = {
    "jupyter_visible": True,
    "jupyter_focus_shortcut": "Ctrl+3"
}
shortcut = "Ctrl+Shift+J"
checkable = True
menu = {
    "index": 8,
    "submenu": "View"
}
toolbar = {
    "index": 13
}
modes = ["default", "ide"]
