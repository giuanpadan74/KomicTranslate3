from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QT_TRANSLATE_NOOP


@dataclass(frozen=True)
class ShortcutDefinition:
    id: str
    label: str
    description: str
    default: str


SHORTCUT_DEFINITIONS: tuple[ShortcutDefinition, ...] = (
    ShortcutDefinition(
        id="save_project",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Save Project"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Save the current project file."),
        default="Ctrl+S",
    ),
    ShortcutDefinition(
        id="save_current_image",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Save Current Image"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Save the currently loaded image."),
        default="Ctrl+E",
    ),
    ShortcutDefinition(
        id="undo",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Undo"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Undo the last editing action."),
        default="Ctrl+Z",
    ),
    ShortcutDefinition(
        id="redo",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Redo"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Redo the previously undone action."),
        default="Ctrl+Y",
    ),
    ShortcutDefinition(
        id="delete_selected_box",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Delete Selected Box"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Delete the currently selected text box."),
        default="Delete",
    ),
    ShortcutDefinition(
        id="restore_text_blocks",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Restore Text Blocks"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Draw saved text blocks back onto the image for editing."),
        default="Ctrl+Shift+R",
    ),
    ShortcutDefinition(
        id="toggle_brush_strokes",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Toggle Brush Strokes"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Toggle brush stroke drawing on or off."),
        default="Ctrl+D",
    ),
    ShortcutDefinition(
        id="svg_tool",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Insert SVG Shape"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Activate the SVG insertion tool."),
        default="S",
    ),
    ShortcutDefinition(
        id="delete_shape",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Delete Shape"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Delete the selected SVG shape."),
        default="Shift+Delete",
    ),
    ShortcutDefinition(
        id="bring_shape_front",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Bring Shape to Front"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Raise the selected SVG shape."),
        default="Ctrl+F",
    ),
    ShortcutDefinition(
        id="send_shape_back",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Send Shape to Back"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Lower the selected SVG shape."),
        default="Ctrl+B",
    ),
    ShortcutDefinition(
        id="center_text",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Center Text"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Center all text boxes on their balloons."),
        default="Ctrl+Shift+C",
    ),
    ShortcutDefinition(
        id="comic_info",
        label=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Comic Info Card"),
        description=QT_TRANSLATE_NOOP("ShortcutDefinitions", "Open the comic info card (ComicInfo.xml)."),
        default="Ctrl+I",
    ),
)


def get_shortcut_definitions() -> tuple[ShortcutDefinition, ...]:
    return SHORTCUT_DEFINITIONS


def get_default_shortcuts() -> dict[str, str]:
    return {definition.id: definition.default for definition in SHORTCUT_DEFINITIONS}
