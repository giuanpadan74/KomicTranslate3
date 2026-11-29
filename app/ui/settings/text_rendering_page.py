import os

from PySide6 import QtWidgets, QtGui
from PySide6.QtCore import Signal

from modules.utils.paths import get_user_data_dir
from ..dayu_widgets.label import MLabel
from ..dayu_widgets.spin_box import MSpinBox
from ..dayu_widgets.browser import MClickBrowserFileToolButton
from ..dayu_widgets.check_box import MCheckBox
from ..dayu_widgets.push_button import MPushButton

FONT_EXTENSIONS = (".ttf", ".ttc", ".otf", ".woff", ".woff2")


class TextRenderingPage(QtWidgets.QWidget):
    selected_fonts_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QtWidgets.QVBoxLayout(self)

        # Font section
        font_layout = QtWidgets.QVBoxLayout()
        min_font_layout = QtWidgets.QHBoxLayout()
        max_font_layout = QtWidgets.QHBoxLayout()
        min_font_label = MLabel(self.tr("Minimum Font Size:"))
        max_font_label = MLabel(self.tr("Maximum Font Size:"))

        self.min_font_spinbox = MSpinBox().small()
        self.min_font_spinbox.setFixedWidth(60)
        self.min_font_spinbox.setMaximum(100)
        self.min_font_spinbox.setValue(9)

        self.max_font_spinbox = MSpinBox().small()
        self.max_font_spinbox.setFixedWidth(60)
        self.max_font_spinbox.setMaximum(100)
        self.max_font_spinbox.setValue(40)

        min_font_layout.addWidget(min_font_label)
        min_font_layout.addWidget(self.min_font_spinbox)
        min_font_layout.addStretch()

        max_font_layout.addWidget(max_font_label)
        max_font_layout.addWidget(self.max_font_spinbox)
        max_font_layout.addStretch()

        font_label = MLabel(self.tr("Font:")).h4()

        font_browser_layout = QtWidgets.QHBoxLayout()
        import_font_label = MLabel(self.tr("Import Font:"))
        self.font_browser = MClickBrowserFileToolButton(multiple=True)
        self.font_browser.set_dayu_filters([".ttf", ".ttc", ".otf", ".woff", ".woff2"])
        self.font_browser.setToolTip(self.tr("Import the Font to use for Rendering Text on Images"))

        font_browser_layout.addWidget(import_font_label)
        font_browser_layout.addWidget(self.font_browser)
        font_browser_layout.addStretch()

        font_layout.addWidget(font_label)
        font_layout.addLayout(font_browser_layout)
        font_layout.addLayout(min_font_layout)
        font_layout.addLayout(max_font_layout)

        # Available fonts: one checkbox per family currently known to Qt.
        self.system_fonts_label = MLabel(self.tr("Available Fonts:")).h4()
        self.system_fonts_container = QtWidgets.QWidget()
        self.system_fonts_layout = QtWidgets.QVBoxLayout(self.system_fonts_container)

        self.font_scroll_area = QtWidgets.QScrollArea()
        self.font_scroll_area.setWidgetResizable(True)
        self.font_scroll_area.setWidget(self.system_fonts_container)
        self.font_scroll_area.setMinimumHeight(500)

        self.font_checkboxes: dict[str, MCheckBox] = {}
        self._populate_fonts()

        font_button_layout = QtWidgets.QHBoxLayout()
        self.select_all_fonts_button = MPushButton(self.tr("Select All"))
        self.deselect_all_fonts_button = MPushButton(self.tr("Deselect All"))
        self.select_all_fonts_button.clicked.connect(self._select_all_fonts)
        self.deselect_all_fonts_button.clicked.connect(self._deselect_all_fonts)
        font_button_layout.addWidget(self.select_all_fonts_button)
        font_button_layout.addWidget(self.deselect_all_fonts_button)
        font_button_layout.addStretch()

        font_layout.addWidget(self.system_fonts_label)
        font_layout.addLayout(font_button_layout)
        font_layout.addWidget(self.font_scroll_area, 1)

        # Uppercase
        self.uppercase_checkbox = MCheckBox(self.tr("Render Text in UpperCase"))

        layout.addWidget(self.uppercase_checkbox)
        layout.addSpacing(10)
        # Let the font list take all the remaining vertical space instead of
        # leaving it to a trailing spacer.
        layout.addLayout(font_layout, 1)
        layout.addSpacing(10)

    # ------------------------------------------------------------------
    # Available fonts
    # ------------------------------------------------------------------
    def _populate_fonts(self, auto_select=None):
        """(Re)build the checkbox list.

        Imported fonts live in the user data directory and are registered
        lazily by the main window, so register them here before enumerating
        the families; otherwise they would be missing on startup.
        """
        auto_select = set(auto_select or ())
        previously_checked = (
            set(self.get_selected_fonts()) if self.font_checkboxes else None
        )

        for checkbox in self.font_checkboxes.values():
            checkbox.stateChanged.disconnect(self._on_font_checkbox_changed)
            checkbox.deleteLater()
        self.font_checkboxes.clear()

        user_font_dir = os.path.join(get_user_data_dir(), "fonts")
        if os.path.isdir(user_font_dir):
            for name in sorted(os.listdir(user_font_dir)):
                if name.lower().endswith(FONT_EXTENSIONS):
                    QtGui.QFontDatabase.addApplicationFont(
                        os.path.join(user_font_dir, name)
                    )

        for family in QtGui.QFontDatabase().families():
            checkbox = MCheckBox(family)
            checkbox.setFont(QtGui.QFont(family))
            # Set before connecting: rebuilding must not emit the signal.
            if previously_checked is None:
                checkbox.setChecked(True)  # first run: everything enabled
            else:
                checkbox.setChecked(family in previously_checked or family in auto_select)
            checkbox.stateChanged.connect(self._on_font_checkbox_changed)
            self.font_checkboxes[family] = checkbox
            self.system_fonts_layout.addWidget(checkbox)

    def refresh_fonts(self, auto_select=None):
        """Public wrapper used after importing new font files."""
        self._populate_fonts(auto_select)

    def get_selected_fonts(self) -> list[str]:
        return [
            family for family, checkbox in self.font_checkboxes.items()
            if checkbox.isChecked()
        ]

    def _select_all_fonts(self):
        for checkbox in self.font_checkboxes.values():
            checkbox.setChecked(True)
        self.selected_fonts_changed.emit()

    def _deselect_all_fonts(self):
        for checkbox in self.font_checkboxes.values():
            checkbox.setChecked(False)
        self.selected_fonts_changed.emit()

    def _on_font_checkbox_changed(self):
        self.selected_fonts_changed.emit()
