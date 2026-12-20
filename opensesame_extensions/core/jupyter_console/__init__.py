"""A Jupyter console, and a workspace explorer"""

label = "Show console"
tooltip = "Show the Jupyter console"
priority = 101
icon = "os-debug"
settings = {
    "jupyter_visible": True,
    "workspace_explorer_visible": True,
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
