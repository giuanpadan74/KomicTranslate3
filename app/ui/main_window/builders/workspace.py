from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QSettings
from PySide6.QtGui import QDoubleValidator, QIntValidator

from app.ui.dayu_widgets import dayu_theme
from app.ui.dayu_widgets.browser import MDragFileButton
from app.ui.dayu_widgets.button_group import MPushButtonGroup, MToolButtonGroup
from app.ui.dayu_widgets.check_box import MCheckBox
from app.ui.dayu_widgets.combo_box import MComboBox, MFontComboBox
from app.ui.dayu_widgets.divider import MDivider
from app.ui.dayu_widgets.line_edit import MLineEdit
from app.ui.dayu_widgets.loading import MLoading
from app.ui.dayu_widgets.progress_bar import MProgressBar
from app.ui.dayu_widgets.push_button import MPushButton
from app.ui.dayu_widgets.radio_button import MRadioButton
from app.ui.dayu_widgets.spin_box import MSpinBox
from app.ui.dayu_widgets.text_edit import MTextEdit
from app.ui.dayu_widgets.tool_button import MToolButton
from app.ui.search_replace_panel import SearchReplacePanel
from app.ui.widgets.color_button import MColorToolButton
from app.ui.widgets.reorderable_sections import DraggableSection, ReorderablePanel
from app.ui.main_window.constants import supported_source_languages, supported_target_languages


class WorkspaceMixin:
    def _create_main_content(self):
        content_widget = QtWidgets.QWidget()

        # I controlli operativi possono essere mostrati nella barra in alto
        # (default) oppure nella colonna destra. Lo switch viaggia con loro.
        header_layout = QtWidgets.QHBoxLayout()
        self.operations_top_widget = QtWidgets.QWidget()
        self.operations_top_widget.setObjectName("operationsTopWidget")
        self.operations_top_widget.setLayout(header_layout)

        side_layout = QtWidgets.QVBoxLayout()
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.setSpacing(4)
        self.operations_side_widget = QtWidgets.QWidget()
        self.operations_side_widget.setObjectName("operationsSideWidget")
        self.operations_side_widget.setLayout(side_layout)

        self.undo_tool_group = MToolButtonGroup(orientation=QtCore.Qt.Horizontal, exclusive=True)
        undo_tools = [
            {"svg": "undo.svg", "checkable": False, "tooltip": self.tr("Undo")},
            {"svg": "redo.svg", "checkable": False, "tooltip": self.tr("Redo")},
        ]
        self.undo_tool_group.set_button_list(undo_tools)

        button_config_list = [
            {"text": self.tr("Detect"), "dayu_type": MPushButton.DefaultType, "enabled": False},
            {"text": self.tr("Recognize"), "dayu_type": MPushButton.DefaultType, "enabled": False},
            {"text": self.tr("Translate"), "dayu_type": MPushButton.DefaultType, "enabled": False},
            {"text": self.tr("Segment"), "dayu_type": MPushButton.DefaultType, "enabled": False},
            {"text": self.tr("Clean"), "dayu_type": MPushButton.DefaultType, "enabled": False},
            {"text": self.tr("Render"), "dayu_type": MPushButton.DefaultType, "enabled": False},
        ]

        self.hbutton_group = MPushButtonGroup()
        self.hbutton_group.set_dayu_size(dayu_theme.small)
        self.hbutton_group.set_button_list(button_config_list)
        self.hbutton_group.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        for button in self.hbutton_group.get_button_group().buttons():
            button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        # Nomi stabili per i pulsanti operativi (evidenziazione completamento).
        (
            self.detect_button,
            self.ocr_button,
            self.translate_manual_button,
            self.segment_button,
            self.clean_button,
            self.render_button,
        ) = self.hbutton_group.get_button_group().buttons()

        # Rileva / Traduci / Renderizza sono le tre azioni "principali":
        # carattere piu' grande e grassetto per distinguerle dalle altre.
        # Il nome oggetto e' agganciato a una regola dedicata in main.qss
        # (con !important, cosi' vince sul font-weight:400 globale).
        for button in (self.detect_button, self.translate_manual_button, self.render_button):
            button.setObjectName("primaryOperation")
            font = QtGui.QFont(button.font())
            font.setBold(True)
            if font.pointSizeF() > 0:
                font.setPointSizeF(font.pointSizeF() + 1)
            else:
                font.setPixelSize(font.pixelSize() + 2)
            button.setFont(font)

        self._pipeline_button_policies = [
            button.sizePolicy()
            for button in self.hbutton_group.get_button_group().buttons()
        ]

        self.progress_bar = MProgressBar().auto_color()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)

        self.loading = MLoading().small()
        self.loading.setVisible(False)

        self.manual_radio = MRadioButton(self.tr("Manual"))
        self.manual_radio.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        self.automatic_radio = MRadioButton(self.tr("Automatic"))
        self.automatic_radio.setChecked(True)
        self.automatic_radio.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        self.webtoon_toggle = MToolButton()
        self.webtoon_toggle.set_dayu_svg("webtoon-toggle.svg")
        self.webtoon_toggle.huge()
        self.webtoon_toggle.setCheckable(True)
        self.webtoon_toggle.setToolTip(
            self.tr("Toggle Webtoon Mode. " "For comics that are read in long vertical strips")
        )
        self.webtoon_toggle.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        self.detect_all_button = MPushButton(self.tr("Detect All"))
        self.detect_all_button.setEnabled(True)
        self.detect_all_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        self.translate_button = MPushButton(self.tr("Translate All"))
        self.translate_button.setEnabled(True)
        self.translate_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.cancel_button = MPushButton(self.tr("Cancel"))
        self.cancel_button.setEnabled(True)
        self.cancel_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.batch_report_button = MPushButton(self.tr("Report"))
        self.batch_report_button.setEnabled(False)
        self.batch_report_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        self.operations_layout_switch = MToolButton()
        self.operations_layout_switch.small()
        self.operations_layout_switch.setCheckable(True)
        self.operations_layout_switch.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.operations_layout_switch.toggled.connect(self.set_operations_in_sidebar)

        # Layout "alto": disposizione storica, con lo switch subito dopo Render.
        header_layout.addWidget(self.hbutton_group)
        header_layout.addWidget(self.operations_layout_switch)
        header_layout.addStretch()
        header_layout.addWidget(self.webtoon_toggle)
        header_layout.addWidget(self.manual_radio)
        header_layout.addWidget(self.automatic_radio)
        header_layout.addWidget(self.detect_all_button)
        header_layout.addWidget(self.translate_button)
        header_layout.addWidget(self.cancel_button)
        header_layout.addWidget(self.batch_report_button)

        # Layout "laterale": righe vuote, popolate in _apply_operations_layout.
        self._side_mode_row = QtWidgets.QHBoxLayout()
        self._side_mode_row.addStretch()
        self._side_batch_row = QtWidgets.QHBoxLayout()
        self._side_batch_status_row = QtWidgets.QHBoxLayout()
        side_layout.addLayout(self._side_mode_row)
        side_layout.addLayout(self._side_batch_row)
        side_layout.addLayout(self._side_batch_status_row)
        side_layout.addWidget(MDivider(self.tr("Pipeline")))

        # Pipeline in griglia 2x3: tre colonne uguali (~33% ciascuna).
        self._side_pipeline_grid = QtWidgets.QGridLayout()
        self._side_pipeline_grid.setContentsMargins(0, 0, 0, 0)
        self._side_pipeline_grid.setSpacing(2)
        for column in range(3):
            self._side_pipeline_grid.setColumnStretch(column, 1)

        self._side_pipeline_layout = QtWidgets.QVBoxLayout()
        self._side_pipeline_layout.setContentsMargins(0, 0, 0, 0)
        self._side_pipeline_layout.setSpacing(2)
        side_pipeline_host = QtWidgets.QWidget()
        side_pipeline_host.setLayout(self._side_pipeline_layout)
        grid_host = QtWidgets.QWidget()
        grid_host.setLayout(self._side_pipeline_grid)
        self._side_pipeline_layout.addWidget(grid_host)
        side_layout.addWidget(side_pipeline_host)
        side_layout.addStretch()

        self.search_panel = SearchReplacePanel(self)
        self.search_panel.setVisible(False)

        left_layout = QtWidgets.QVBoxLayout()
        left_layout.addWidget(MDivider())

        self.image_card_layout = QtWidgets.QVBoxLayout()
        self.image_card_layout.addStretch(1)

        self.page_list.setLayout(self.image_card_layout)
        left_layout.addWidget(self.page_list)
        left_layout.addWidget(self.search_panel)
        left_widget = QtWidgets.QWidget()
        left_widget.setLayout(left_layout)

        self.central_stack = QtWidgets.QStackedWidget()

        self.drag_browser = MDragFileButton(text=self.tr("Click or drag files here"), multiple=True)
        self.drag_browser.set_dayu_svg("attachment_line.svg")
        self.drag_browser.set_dayu_filters(
            [
                ".png",
                ".jpg",
                ".jpeg",
                ".webp",
                ".bmp",
                ".avif",
                ".zip",
                ".cbz",
                ".cbr",
                ".cb7",
                ".cbt",
                ".pdf",
                ".epub",
                ".ctpr",
                ".psd",
            ]
        )
        self.drag_browser.setToolTip(
            self.tr("Import Images, PDFs, Epubs or Comic Book Archive Files(cbr, cbz, etc)")
        )
        self.central_stack.addWidget(self.drag_browser)
        self.central_stack.addWidget(self.image_viewer)

        central_widget = QtWidgets.QWidget()
        central_layout = QtWidgets.QVBoxLayout(central_widget)
        central_layout.addWidget(self.central_stack)
        central_layout.setContentsMargins(10, 10, 10, 10)

        right_layout = QtWidgets.QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)

        # Tutte le aree della barra laterale sono sezioni trascinabili.
        self.sidebar_panel = ReorderablePanel("ui/right_sidebar_order")
        right_scroll = QtWidgets.QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setWidget(self.sidebar_panel)
        right_scroll.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        right_scroll.setVerticalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        right_scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        input_layout = QtWidgets.QHBoxLayout()

        s_combo_text_layout = QtWidgets.QVBoxLayout()
        self.s_combo = MComboBox().medium()
        self.s_combo.addItems([self.tr(lang) for lang in supported_source_languages])
        self.s_combo.setToolTip(self.tr("Source Language"))
        s_combo_text_layout.addWidget(self.s_combo)
        self.s_text_edit = MTextEdit()
        self.s_text_edit.setFixedHeight(120)
        s_combo_text_layout.addWidget(self.s_text_edit)

        self.open_translation_editor_button = MPushButton(self.tr("La Traduzione"))
        self.open_translation_editor_button.setToolTip(
            self.tr("Modifica tutte le traduzioni in una finestra")
        )
        self.open_translation_editor_button.setStyleSheet(
            "text-align: left; padding-left: 10px;"
        )
        s_combo_text_layout.addWidget(self.open_translation_editor_button)
        input_layout.addLayout(s_combo_text_layout)

        t_combo_text_layout = QtWidgets.QVBoxLayout()
        self.t_combo = MComboBox().medium()
        self.t_combo.addItems([self.tr(lang) for lang in supported_target_languages])
        self.t_combo.setToolTip(self.tr("Target Language"))
        t_combo_text_layout.addWidget(self.t_combo)
        self.t_text_edit = MTextEdit()
        self.t_text_edit.setFixedHeight(120)
        t_combo_text_layout.addWidget(self.t_text_edit)

        self.set_all_button = MPushButton(self.tr("Set for all"))
        self.set_all_button.setToolTip(
            self.tr("Sets the Source and Target Language on the current page for all pages")
        )
        t_combo_text_layout.addWidget(self.set_all_button)
        input_layout.addLayout(t_combo_text_layout)

        text_render_layout = QtWidgets.QVBoxLayout()
        font_settings_layout = QtWidgets.QHBoxLayout()

        self.font_dropdown = MFontComboBox().small()
        self.font_dropdown.setToolTip(self.tr("Font"))
        self.font_size_dropdown = MComboBox().small()
        self.font_size_dropdown.setToolTip(self.tr("Font Size"))
        self.font_size_dropdown.addItems(
            ["4", "6", "8", "9", "10", "11", "12", "14", "16", "18", "20", "22", "24", "28", "32", "36", "48", "72"]
        )
        self.font_size_dropdown.setCurrentText("12")
        self.font_size_dropdown.setFixedWidth(60)
        self.font_size_dropdown.set_editable(True)

        self.line_spacing_dropdown = MComboBox().small()
        self.line_spacing_dropdown.setToolTip(self.tr("Line Spacing"))
        self.line_spacing_dropdown.addItems(["1.0", "1.1", "1.2", "1.3", "1.4", "1.5"])
        self.line_spacing_dropdown.setFixedWidth(60)
        self.line_spacing_dropdown.set_editable(True)

        self.min_font_spinbox = MSpinBox().small()
        self.min_font_spinbox.setFixedWidth(60)
        self.min_font_spinbox.setMaximum(100)
        self.min_font_spinbox.setValue(5)
        self.min_font_spinbox.setToolTip(self.tr("Minimum Font Size"))

        self.max_font_spinbox = MSpinBox().small()
        self.max_font_spinbox.setFixedWidth(60)
        self.max_font_spinbox.setMaximum(100)
        self.max_font_spinbox.setValue(40)
        self.max_font_spinbox.setToolTip(self.tr("Maximum Font Size"))

        # Keep the settings-page spinboxes in sync when the user tweaks them
        # from the rendering area (workspace).
        self.min_font_spinbox.valueChanged.connect(
            lambda v: self.settings_page.ui.min_font_spinbox.setValue(v)
        )
        self.max_font_spinbox.valueChanged.connect(
            lambda v: self.settings_page.ui.max_font_spinbox.setValue(v)
        )

        font_settings_layout.addWidget(self.font_dropdown)
        font_settings_layout.addWidget(self.min_font_spinbox)
        font_settings_layout.addWidget(self.max_font_spinbox)
        font_settings_layout.addWidget(self.font_size_dropdown)
        font_settings_layout.addWidget(self.line_spacing_dropdown)
        font_settings_layout.addStretch()

        # --- Filtro dropdown dimensione carattere per min/max --------------
        self.font_size_values = ["4", "6", "8", "9", "10", "11", "12", "14", "16", "18", "20", "22", "24", "28", "32", "36", "48", "72"]

        def _update_font_size_dropdown():
            min_val = int(self.min_font_spinbox.value())
            max_val = int(self.max_font_spinbox.value())
            current_text = self.font_size_dropdown.currentText()

            self.font_size_dropdown.blockSignals(True)
            self.font_size_dropdown.clear()
            for v in self.font_size_values:
                iv = int(v)
                if min_val <= iv <= max_val:
                    self.font_size_dropdown.addItem(v)

            valid_texts = [self.font_size_dropdown.itemText(i) for i in range(self.font_size_dropdown.count())]
            if current_text in valid_texts:
                self.font_size_dropdown.setCurrentText(current_text)
            elif valid_texts:
                self.font_size_dropdown.setCurrentText(valid_texts[0])
            self.font_size_dropdown.blockSignals(False)

        self.min_font_spinbox.valueChanged.connect(lambda _: _update_font_size_dropdown())
        self.max_font_spinbox.valueChanged.connect(lambda _: _update_font_size_dropdown())
        _update_font_size_dropdown()

        main_text_settings_layout = QtWidgets.QHBoxLayout()

        settings = QSettings("ComicLabs", "ComicTranslate")
        settings.beginGroup("text_rendering")
        dflt_clr = settings.value("color", "#000000")
        dflt_outline_check = settings.value("outline", True, type=bool)
        settings.endGroup()

        self.block_font_color_button = QtWidgets.QPushButton()
        self.block_font_color_button.setToolTip(self.tr("Font Color"))
        self.block_font_color_button.setFixedSize(30, 30)
        self.block_font_color_button.setStyleSheet(f"background-color: {dflt_clr}; border: none; border-radius: 5px;")
        self.block_font_color_button.setProperty("selected_color", dflt_clr)

        self.alignment_tool_group = MToolButtonGroup(orientation=QtCore.Qt.Horizontal, exclusive=True)
        alignment_tools = [
            {"svg": "tabler--align-left.svg", "checkable": True, "tooltip": "Align Left"},
            {"svg": "tabler--align-center.svg", "checkable": True, "tooltip": "Align Center"},
            {"svg": "tabler--align-right.svg", "checkable": True, "tooltip": "Align Right"},
        ]
        self.alignment_tool_group.set_button_list(alignment_tools)
        self.alignment_tool_group.set_dayu_checked(1)

        self.bold_button = self.create_tool_button(svg="bold.svg", checkable=True)
        self.bold_button.setToolTip(self.tr("Bold"))
        self.italic_button = self.create_tool_button(svg="italic.svg", checkable=True)
        self.italic_button.setToolTip(self.tr("Italic"))
        self.underline_button = self.create_tool_button(svg="underline.svg", checkable=True)
        self.underline_button.setToolTip(self.tr("Underline"))
        self.remove_newlines_button = self.create_tool_button(svg="enter-crossed.svg", checkable=False)
        self.remove_newlines_button.setToolTip(self.tr("Remove line breaks"))
        # Tastiera: stessa dimensione di "Rimuovi a capo", subito a destra.
        self.tastiera_button = self.create_tool_button(svg="keyboard.svg", checkable=True)
        self.tastiera_button.setToolTip(self.tr(
            "Tastiera: clicca sull'immagine per inserire una casella di testo libera"
        ))
        self.tool_buttons["tastiera"] = self.tastiera_button
        self.tastiera_button.clicked.connect(self.toggle_tastiera_tool)

        main_text_settings_layout.addWidget(self.block_font_color_button)
        main_text_settings_layout.addWidget(self.alignment_tool_group)
        main_text_settings_layout.addWidget(self.bold_button)
        main_text_settings_layout.addWidget(self.italic_button)
        main_text_settings_layout.addWidget(self.underline_button)
        main_text_settings_layout.addWidget(self.remove_newlines_button)
        main_text_settings_layout.addWidget(self.tastiera_button)

        self.outline_checkbox = MCheckBox(self.tr("Outline"))
        self.outline_checkbox.setChecked(dflt_outline_check)

        self.outline_font_color_button = QtWidgets.QPushButton()
        self.outline_font_color_button.setToolTip(self.tr("Outline Color"))
        self.outline_font_color_button.setFixedSize(30, 30)
        self.outline_font_color_button.setStyleSheet("background-color: white; border: none; border-radius: 5px;")
        self.outline_font_color_button.setProperty("selected_color", "#ffffff")

        self.outline_width_dropdown = MComboBox().small()
        self.outline_width_dropdown.setFixedWidth(60)
        self.outline_width_dropdown.setToolTip(self.tr("Outline Width"))
        self.outline_width_dropdown.addItems(["1.0", "1.15", "1.3", "1.4", "1.5"])
        self.outline_width_dropdown.set_editable(True)

        # Contour (outline) controls live on the same row as the other text
        # styling tools, as shown in the rendering area.
        main_text_settings_layout.addWidget(self.outline_checkbox)
        main_text_settings_layout.addWidget(self.outline_font_color_button)
        main_text_settings_layout.addWidget(self.outline_width_dropdown)
        main_text_settings_layout.addStretch()

        text_render_layout.addLayout(font_settings_layout)
        text_render_layout.addLayout(main_text_settings_layout)

        box_tools_lay = QtWidgets.QHBoxLayout()

        self.box_button = self.create_tool_button(svg="select.svg", checkable=True)
        self.box_button.setToolTip(self.tr("Draw or Select Text Boxes"))
        self.box_button.clicked.connect(self.toggle_box_tool)
        self.tool_buttons["box"] = self.box_button

        self.delete_button = self.create_tool_button(svg="trash_line.svg", checkable=False)
        self.delete_button.setToolTip(self.tr("Delete Selected Box"))

        self.clear_rectangles_button = self.create_tool_button(svg="clear-outlined.svg")
        self.clear_rectangles_button.setToolTip(self.tr("Remove all the Boxes on the Image"))

        self.draw_blklist_blks = self.create_tool_button(svg="gridicons--create.svg")
        self.draw_blklist_blks.setToolTip(
            self.tr(
                "Draws all the Text Blocks in the existing Text Block List\n"
                "back on the Image (for further editing)"
            )
        )

        # Selezione multipla (come nella v2): icona check.svg nella riga dei box.
        self.select_all_boxes_button = self.create_tool_button(svg="check.svg", checkable=False)
        self.select_all_boxes_button.setToolTip(
            self.tr("Seleziona tutte le caselle di testo rilevate (come CTRL+click)")
        )

        box_tools_lay.addWidget(self.box_button)
        box_tools_lay.addWidget(self.delete_button)
        box_tools_lay.addWidget(self.clear_rectangles_button)
        box_tools_lay.addWidget(self.draw_blklist_blks)
        box_tools_lay.addWidget(self.select_all_boxes_button)

        self.change_all_blocks_size_dec = self.create_tool_button(svg="minus_line.svg")
        self.change_all_blocks_size_dec.setToolTip(self.tr("Reduce the size of all blocks"))

        self.change_all_blocks_size_diff = MLineEdit()
        self.change_all_blocks_size_diff.setFixedWidth(30)
        self.change_all_blocks_size_diff.setText("3")

        int_validator = QIntValidator()
        self.change_all_blocks_size_diff.setValidator(int_validator)
        self.change_all_blocks_size_diff.setAlignment(QtCore.Qt.AlignCenter)

        self.change_all_blocks_size_inc = self.create_tool_button(svg="add_line.svg")
        self.change_all_blocks_size_inc.setToolTip(self.tr("Increase the size of all blocks"))

        box_tools_lay.addStretch()
        box_tools_lay.addWidget(self.change_all_blocks_size_dec)
        box_tools_lay.addWidget(self.change_all_blocks_size_diff)
        box_tools_lay.addWidget(self.change_all_blocks_size_inc)
        box_tools_lay.addStretch()

        # --- GVB (come nella v2: barra laterale destra) --------------------
        gvb_tools_lay = QtWidgets.QHBoxLayout()

        self.gvb_region_button = self.create_tool_button(svg="magic-select.svg", checkable=False)
        self.gvb_region_button.setToolTip(
            "Seleziona una porzione dell'immagine, copiala negli appunti e apri GVB"
        )
        self.gvb_region_button.setIconSize(QtCore.QSize(26, 26))
        self.gvb_region_button.setFixedSize(30, 30)
        self.gvb_region_button.clicked.connect(self.start_region_gvb_selection)

        self.gvb_apply_region_button = self.create_tool_button(svg="stamp-post.svg", checkable=False)
        self.gvb_apply_region_button.setToolTip(
            "Applica alla tavola l'immagine finale copiata da Gemini"
        )
        self.gvb_apply_region_button.setIconSize(QtCore.QSize(26, 26))
        self.gvb_apply_region_button.setFixedSize(30, 30)
        self.gvb_apply_region_button.clicked.connect(self.apply_region_from_gvb_clipboard)

        # Stesso formato/colore di "Set for all": MPushButton senza stylesheet.
        self.prompt_side_button = MPushButton(self.tr("PROMPT"))
        self.prompt_side_button.setToolTip(
            "Modifica e salva il prompt da inviare a Gemini insieme all'immagine selezionata"
        )
        self.prompt_side_button.clicked.connect(self.open_prompt_editor_dialog)

        self.gvb_simple_side_button = MPushButton(self.tr("Gemini Browser"))
        self.gvb_simple_side_button.setToolTip(
            self.tr("Apri Gemini in browser")
        )
        self.gvb_simple_side_button.clicked.connect(self.open_simple_gemini_browser)

        gvb_tools_lay.addWidget(self.gvb_region_button)
        gvb_tools_lay.addWidget(self.gvb_apply_region_button)
        gvb_tools_lay.addWidget(self.prompt_side_button)
        gvb_tools_lay.addWidget(self.gvb_simple_side_button)
        gvb_tools_lay.addStretch()

        inp_tools_lay = QtWidgets.QHBoxLayout()

        self.brush_button = self.create_tool_button(svg="brush-fill.svg", checkable=True)
        self.brush_button.setToolTip(self.tr("Draw Brush Strokes for Cleaning Image"))
        self.brush_button.clicked.connect(self.toggle_brush_tool)
        self.tool_buttons["brush"] = self.brush_button

        self.eraser_button = self.create_tool_button(svg="eraser_fill.svg", checkable=True)
        self.eraser_button.setToolTip(self.tr("Erase Brush Strokes"))
        self.eraser_button.clicked.connect(self.toggle_eraser_tool)
        self.tool_buttons["eraser"] = self.eraser_button

        self.clear_brush_strokes_button = self.create_tool_button(svg="clear-outlined.svg")
        self.clear_brush_strokes_button.setToolTip(self.tr("Remove all the brush strokes on the Image"))

        self.brush_eraser_size_combo = MComboBox().small()
        self.brush_eraser_size_combo.setToolTip(self.tr("Brush/Eraser Size"))
        self.brush_eraser_size_combo.addItems(
            ["1", "2", "5", "10", "15", "20", "25", "30", "40", "50", "75", "100"]
        )
        self.brush_eraser_size_combo.setCurrentText("10")
        self.brush_eraser_size_combo.setFixedWidth(60)
        self.brush_eraser_size_combo.set_editable(True)
        self.brush_eraser_size_combo.currentTextChanged.connect(self.set_brush_eraser_size_from_combo)

        inp_tools_lay.addWidget(self.brush_button)
        inp_tools_lay.addWidget(self.eraser_button)
        inp_tools_lay.addWidget(self.clear_brush_strokes_button)
        inp_tools_lay.addWidget(self.brush_eraser_size_combo)
        inp_tools_lay.addStretch()

        # --- Painting (come nella v2: penna + secchiello, una riga sola) -----
        paint_tools_lay = QtWidgets.QHBoxLayout()
        paint_tools_lay.setContentsMargins(0, 0, 0, 0)
        paint_tools_lay.setSpacing(2)

        self.painting_color_button = MColorToolButton(
            self.tr("Colore Penna/Secchiello/Baloon")
        )
        self.painting_color_button.set_color(QtGui.QColor(0, 0, 0, 255))
        self.painting_color_button.colorChanged.connect(self._on_painting_color_changed)

        self.pen_button = self.create_tool_button(svg="pen-line.svg", checkable=True)
        self.pen_button.setToolTip(self.tr("Penna"))
        self.pen_button.clicked.connect(self.toggle_pen_tool)
        self.tool_buttons["pen"] = self.pen_button

        self.pen_size_spinbox = MSpinBox().small()
        self.pen_size_spinbox.setMinimum(1)
        self.pen_size_spinbox.setMaximum(50)
        self.pen_size_spinbox.setValue(5)
        self.pen_size_spinbox.setFixedWidth(55)
        self.pen_size_spinbox.setToolTip(self.tr("Dim Penna"))
        self.pen_size_spinbox.valueChanged.connect(self._on_pen_size_changed)

        self.bucket_button = self.create_tool_button(svg="paint-bucket.svg", checkable=True)
        self.bucket_button.setToolTip(self.tr("Secchiello"))
        self.bucket_button.clicked.connect(self.toggle_bucket_tool)
        self.tool_buttons["bucket"] = self.bucket_button

        self.bucket_tolerance_spinbox = MSpinBox().small()
        self.bucket_tolerance_spinbox.setMinimum(0)
        self.bucket_tolerance_spinbox.setMaximum(100)
        self.bucket_tolerance_spinbox.setValue(32)
        self.bucket_tolerance_spinbox.setFixedWidth(55)
        self.bucket_tolerance_spinbox.setToolTip(self.tr("Tol Secchiello"))
        self.bucket_tolerance_spinbox.valueChanged.connect(self._on_bucket_tolerance_changed)

        self.baloon_fill_button = self.create_tool_button(svg="baloon_fill.svg", checkable=True)
        self.baloon_fill_button.setToolTip(
            self.tr("Riempimento Baloon (usa il colore Penna/Secchiello)")
        )
        self.baloon_fill_button.clicked.connect(self.toggle_baloon_fill_tool)
        self.tool_buttons["baloon_fill"] = self.baloon_fill_button

        self.baloon_fill_tolerance_spinbox = MSpinBox().small()
        self.baloon_fill_tolerance_spinbox.setMinimum(0)
        self.baloon_fill_tolerance_spinbox.setMaximum(100)
        self.baloon_fill_tolerance_spinbox.setValue(32)
        self.baloon_fill_tolerance_spinbox.setFixedWidth(55)
        self.baloon_fill_tolerance_spinbox.setToolTip(self.tr("Tol Riempimento Baloon"))
        self.baloon_fill_tolerance_spinbox.valueChanged.connect(self._on_baloon_fill_tolerance_changed)

        # --- Strumenti di forma base (linea, rettangolo, ellisse) ---------
        self.shape_line_button = self.create_tool_button(svg="minus_line.svg", checkable=True)
        self.shape_line_button.setToolTip(self.tr("Linea retta"))
        self.shape_line_button.clicked.connect(self.toggle_line_tool)
        self.tool_buttons["line"] = self.shape_line_button

        self.shape_rect_button = self.create_tool_button(svg="rectangle_line.svg", checkable=True)
        self.shape_rect_button.setToolTip(self.tr("Rettangolo"))
        self.shape_rect_button.clicked.connect(self.toggle_rect_tool)
        self.tool_buttons["rect"] = self.shape_rect_button

        self.shape_ellipse_button = self.create_tool_button(svg="circle.svg", checkable=True)
        self.shape_ellipse_button.setToolTip(self.tr("Ellisse / Cerchio"))
        self.shape_ellipse_button.clicked.connect(self.toggle_ellipse_tool)
        self.tool_buttons["ellipse"] = self.shape_ellipse_button

        self.shape_filled_checkbox = MCheckBox(self.tr("Riempito"))
        self.shape_filled_checkbox.setChecked(True)
        self.shape_filled_checkbox.setToolTip(
            self.tr("Disegna la forma riempita (altrimenti solo contorno)")
        )

        self.shape_fill_color_button = MColorToolButton(self.tr("Colore riempimento forma"))
        self.shape_fill_color_button.set_color(QtGui.QColor(255, 255, 255, 255))
        self.shape_fill_color_button.colorChanged.connect(self._on_shape_fill_color_changed)

        paint_tools_lay.addWidget(self.painting_color_button)
        paint_tools_lay.addWidget(self.pen_button)
        paint_tools_lay.addWidget(self.pen_size_spinbox)
        paint_tools_lay.addSpacing(6)

        # Strumenti di forma base (linea, rettangolo, ellisse)
        paint_tools_lay.addWidget(self.shape_line_button)
        paint_tools_lay.addWidget(self.shape_rect_button)
        paint_tools_lay.addWidget(self.shape_ellipse_button)
        paint_tools_lay.addWidget(self.shape_filled_checkbox)
        paint_tools_lay.addWidget(self.shape_fill_color_button)
        paint_tools_lay.addSpacing(6)

        # Riempimento baloon
        paint_tools_lay.addWidget(self.baloon_fill_button)
        paint_tools_lay.addWidget(self.baloon_fill_tolerance_spinbox)
        paint_tools_lay.addSpacing(6)

        # Secchiello in fondo
        paint_tools_lay.addWidget(self.bucket_button)
        paint_tools_lay.addWidget(self.bucket_tolerance_spinbox)
        paint_tools_lay.addStretch()

        # --- Canvas & SVG (come nella v2: una riga, undici controlli) --------
        canvas_tools_lay = QtWidgets.QHBoxLayout()
        canvas_tools_lay.setContentsMargins(0, 0, 0, 0)
        canvas_tools_lay.setSpacing(2)

        self.svg_button = self.create_tool_button(
            svg="ion--image-outline.svg", checkable=True
        )
        self.svg_button.setToolTip(self.tr("Inserisci file SVG"))
        self.svg_button.clicked.connect(self.toggle_svg_tool)
        self.tool_buttons["svg"] = self.svg_button

        self.fill_color_button = MColorToolButton(self.tr("Colore riempimento"))
        self.fill_color_button.set_color(QtGui.QColor(255, 255, 255, 180))

        self.border_color_button = MColorToolButton(self.tr("Colore bordo"))
        self.border_color_button.set_color(QtGui.QColor(0, 0, 0, 255))

        self.svg_border_width_selector = MComboBox().small()
        self.svg_border_width_selector.addItems([str(i) for i in range(0, 11)])
        self.svg_border_width_selector.set_editable(True)
        self.svg_border_width_selector.setCurrentText("2")
        self.svg_border_width_selector.setFixedWidth(40)
        self.svg_border_width_selector.setToolTip(
            self.tr("Spessore bordo (0 per nascondere)")
        )

        self.reset_styles_button = self.create_tool_button(svg="undo.svg")
        self.reset_styles_button.setToolTip(self.tr("Ripristina stili originali"))

        self.width_input = MLineEdit().small()
        self.width_input.setFixedWidth(44)
        self.width_input.setPlaceholderText("W")
        self.width_input.setValidator(QDoubleValidator(0.1, 10000.0, 1))

        self.height_input = MLineEdit().small()
        self.height_input.setFixedWidth(44)
        self.height_input.setPlaceholderText("H")
        self.height_input.setValidator(QDoubleValidator(0.1, 10000.0, 1))

        self.bring_front_button = self.create_tool_button(svg="bring_to_front.svg")
        self.bring_front_button.setToolTip(self.tr("Porta in primo piano"))

        self.send_back_button = self.create_tool_button(svg="send_to_back.svg")
        self.send_back_button.setToolTip(self.tr("Porta in secondo piano"))

        self.save_svg_button = self.create_tool_button(svg="save.svg")
        self.save_svg_button.setToolTip(self.tr("Salva SVG modificato"))

        self.svg_delete_button = self.create_tool_button(svg="delete.svg")
        self.svg_delete_button.setToolTip(self.tr("Elimina Forma"))

        canvas_tools_lay.addWidget(self.svg_button)
        canvas_tools_lay.addWidget(self.fill_color_button)
        canvas_tools_lay.addWidget(self.border_color_button)
        canvas_tools_lay.addWidget(self.svg_border_width_selector)
        canvas_tools_lay.addWidget(self.reset_styles_button)
        canvas_tools_lay.addWidget(self.width_input)
        canvas_tools_lay.addWidget(self.height_input)
        canvas_tools_lay.addWidget(self.bring_front_button)
        canvas_tools_lay.addWidget(self.send_back_button)
        canvas_tools_lay.addWidget(self.save_svg_button)
        canvas_tools_lay.addWidget(self.svg_delete_button)
        canvas_tools_lay.addStretch()

        # --- Vista (come nella v2, con i colori standard v3) ---------------
        view_tools_lay = QtWidgets.QHBoxLayout()

        self.toggle_text_boxes_button = MPushButton(self.tr("Nascondi\nTesto"))
        self.toggle_text_boxes_button.setEnabled(False)
        self.toggle_text_boxes_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.toggle_text_boxes_button.setToolTip(
            "Nasconde o mostra le caselle di testo create da 'Traduci Tutto'"
        )

        self.original_button = MPushButton(self.tr("Original"))
        self.original_button.setEnabled(False)
        self.original_button.setCheckable(True)
        self.original_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

        # Stesso stile di Originale: nessuno stylesheet, subito a destra.
        self.markers_button = MPushButton(self.tr("Marcatori"))
        self.markers_button.setEnabled(False)
        self.markers_button.setCheckable(True)
        self.markers_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.markers_button.setToolTip(self.tr("Evidenzia le caselle di testo rilevate"))

        self.center_text_button = MPushButton(self.tr("Centra"))
        self.center_text_button.setEnabled(False)
        self.center_text_button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.center_text_button.setToolTip(
            self.tr("Centra il testo nei balloon")
        )

        view_tools_lay.addWidget(self.toggle_text_boxes_button)
        view_tools_lay.addWidget(self.original_button)
        view_tools_lay.addWidget(self.markers_button)
        view_tools_lay.addWidget(self.center_text_button)
        view_tools_lay.addStretch()

        # Ogni area diventa una sezione trascinabile.
        operations_section = DraggableSection(
            "operations", self.tr("Operazioni")
        )
        operations_section.add_content_widget(self.operations_side_widget)
        self._operations_section = operations_section

        languages_section = DraggableSection(
            "languages", self.tr("Lingue e testo")
        )
        languages_section.add_content_layout(input_layout)

        rendering_section = DraggableSection(
            "rendering", self.tr("Rendering del testo")
        )
        rendering_section.add_content_layout(text_render_layout)

        tool_sections = [
            DraggableSection("box", self.tr("Box Drawing")),
            DraggableSection("inpainting", self.tr("Inpainting")),
            DraggableSection("painting", self.tr("Painting")),
            DraggableSection("canvas", self.tr("Canvas")),
            DraggableSection("gvb", self.tr("GVB")),
            DraggableSection("view", self.tr("Vista")),
        ]
        for section, layout in zip(
            tool_sections,
            (
                box_tools_lay,
                inp_tools_lay,
                paint_tools_lay,
                canvas_tools_lay,
                gvb_tools_lay,
                view_tools_lay,
            ),
        ):
            section.add_content_layout(layout)

        for section in (
            operations_section,
            languages_section,
            rendering_section,
            *tool_sections,
        ):
            self.sidebar_panel.add_section(section)
        self.sidebar_panel.apply_saved_order()

        right_layout.addWidget(right_scroll)

        right_widget = QtWidgets.QWidget()
        right_widget.setLayout(right_layout)

        splitter = QtWidgets.QSplitter()
        splitter.addWidget(left_widget)
        splitter.addWidget(central_widget)
        splitter.addWidget(right_widget)

        right_widget.setMinimumWidth(240)

        splitter.setStretchFactor(0, 40)
        splitter.setStretchFactor(1, 80)
        splitter.setStretchFactor(2, 10)

        # Memorizza il riferimento per salvare/ripristinare le larghezze delle barre laterali
        self.main_splitter = splitter

        progress_row = QtWidgets.QHBoxLayout()
        progress_row.addWidget(self.loading)
        progress_row.addStretch()

        content_layout = QtWidgets.QVBoxLayout()
        content_layout.addWidget(self.operations_top_widget)
        content_layout.addLayout(progress_row)
        content_layout.addWidget(self.progress_bar)
        content_layout.addWidget(splitter)

        content_layout.setStretchFactor(self.operations_top_widget, 0)
        content_layout.setStretchFactor(splitter, 1)

        content_widget.setLayout(content_layout)

        # La barra di avanzamento resta sempre dove si trova; solo i pulsanti
        # operativi possono essere spostati su richiesta.
        settings = QSettings("ComicLabs", "ComicTranslate")
        self._apply_operations_layout(
            settings.value("ui/operations_in_sidebar", False, type=bool)
        )

        return content_widget

    def create_tool_button(self, text: str = "", svg: str = "", checkable: bool = False):
        if text:
            button = MToolButton().svg(svg).text_beside_icon()
            button.setText(text)
        else:
            button = MToolButton().svg(svg)

        button.setCheckable(True) if checkable else button.setCheckable(False)

        return button

    # --- Pulsanti operativi: barra superiore <-> barra laterale -------------

    def _operation_widgets(self):
        return [
            self.hbutton_group,
            self.operations_layout_switch,
            self.webtoon_toggle,
            self.manual_radio,
            self.automatic_radio,
            self.detect_all_button,
            self.translate_button,
            self.cancel_button,
            self.batch_report_button,
        ]

    def set_operations_in_sidebar(self, checked: bool) -> None:
        """Slot dello switch: sposta i controlli e ricorda la preferenza."""
        in_side = bool(checked)
        settings = QSettings("ComicLabs", "ComicTranslate")
        settings.setValue("ui/operations_in_sidebar", in_side)
        self._apply_operations_layout(in_side)

    def _sync_operations_switch(self, in_side: bool) -> None:
        button = self.operations_layout_switch
        with QtCore.QSignalBlocker(button):
            button.setChecked(in_side)
            button.set_dayu_svg("arrow-left.svg" if in_side else "arrow-right.svg")
        button.setToolTip(
            self.tr("Riporta i pulsanti operativi nella barra superiore")
            if in_side
            else self.tr("Sposta i pulsanti operativi nella barra laterale destra")
        )

    def _cleanup_pipeline_cells(self) -> None:
        """Rimuove le celle pipeline (pulsante + dropdown) create in precedenza."""
        for cell in getattr(self, "_pipeline_cells", []):
            try:
                cell.setParent(None)
                cell.deleteLater()
            except Exception:
                pass
        self._pipeline_cells = []
        # Pulisci anche il contenitore della barra superiore se esiste
        container = getattr(self, 'pipeline_header_container', None)
        if container is not None:
            try:
                container.setParent(None)
                container.deleteLater()
            except Exception:
                pass
            self.pipeline_header_container = None

    def _equalize_manual_button_widths(self) -> None:
        """Forza tutti e 6 i pulsanti manuali ad avere la stessa larghezza
        e a espandersi per occupare tutta la larghezza della barra."""
        buttons = self.hbutton_group.get_button_group().buttons()
        if len(buttons) < 6:
            return
        # Calcola la larghezza massima necessaria
        max_width = max(b.sizeHint().width() for b in buttons)
        max_width = max(max_width, 110)
        for b in buttons:
            # Rimuovi fixed width, usa Expanding per occupare tutto lo spazio
            b.setMinimumWidth(max_width)
            b.setMaximumWidth(16777215)
            b.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Expanding,
                QtWidgets.QSizePolicy.Policy.Fixed,
            )

    def _equalize_dropdown_widths(self) -> None:
        """Forza i dropdown di Riconosci e Traduci ad avere la stessa larghezza."""
        ocr_combo = getattr(self, "pipeline_ocr_combo", None)
        tr_combo = getattr(self, "pipeline_translator_combo", None)
        if ocr_combo is None or tr_combo is None:
            return
        w_ocr = ocr_combo.sizeHint().width()
        w_tr = tr_combo.sizeHint().width()
        max_w = max(w_ocr, w_tr, 150)
        for combo in (ocr_combo, tr_combo):
            combo.setMinimumWidth(max_w)
            combo.setMaximumWidth(16777215)
            combo.setSizePolicy(
                QtWidgets.QSizePolicy.Policy.Expanding,
                QtWidgets.QSizePolicy.Policy.Fixed,
            )

    def _load_pipeline_setting(self, key: str, default: str = "") -> str:
        """Legge un valore salvato per un dropdown della Pipeline."""
        settings = QSettings("ComicLabs", "ComicTranslate")
        settings.beginGroup("pipeline")
        value = settings.value(key, default)
        settings.endGroup()
        return value or default

    def _save_pipeline_setting(self, key: str, value: str) -> None:
        """Salva un valore per un dropdown della Pipeline."""
        settings = QSettings("ComicLabs", "ComicTranslate")
        settings.beginGroup("pipeline")
        settings.setValue(key, value)
        settings.endGroup()

    def _apply_operations_layout(self, in_side: bool) -> None:
        """Riparenta i controlli operativi nella barra scelta dall'utente."""
        if getattr(self, "_operations_in_sidebar", None) == in_side:
            self._sync_operations_switch(in_side)
            return

        self._operations_in_sidebar = in_side

        if in_side:
            self._side_mode_row.insertWidget(0, self.manual_radio)
            self._side_mode_row.insertWidget(1, self.automatic_radio)
            self._side_mode_row.addWidget(self.webtoon_toggle)
            self._side_batch_row.addWidget(self.detect_all_button)
            self._side_batch_row.addWidget(self.translate_button)
            self._side_batch_status_row.addWidget(self.cancel_button)
            self._side_batch_status_row.addWidget(self.batch_report_button)

            # Rileva/Riconosci/Traduci, poi Segmenta/Pulisci/Renderizza.
            # Ogni cella contiene il pulsante e, sotto, il dropdown corrispondente
            # (o uno spazio vuoto per i pulsanti senza dropdown dedicato).
            self._cleanup_pipeline_cells()
            self._pipeline_cells = []
            buttons = self.hbutton_group.get_button_group().buttons()
            dropdown_specs = [
                None,                                                                    # Rileva -> vuoto
                (self.settings_page.ui.ocr_engines, self.tr("Riconoscimento testo")),   # Riconosci -> OCR
                (self.settings_page.ui.supported_translators, self.tr("Traduttore")),   # Traduci -> Traduttore
                (self.settings_page.ui.inpainters, self.tr("Inpainter")),               # Segmenta -> Inpainter
                None,                                                                    # Pulisci -> vuoto
                None,                                                                    # Renderizza -> vuoto
            ]
            for index, button in enumerate(buttons):
                cell = QtWidgets.QWidget()
                cell_layout = QtWidgets.QVBoxLayout(cell)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                cell_layout.setSpacing(2)
                cell_layout.addWidget(button)

                spec = dropdown_specs[index]
                if spec is not None:
                    combo_list, _label = spec
                    combo = MComboBox()
                    combo.addItems(combo_list)
                    # Stessa larghezza del pulsante sopra
                    combo.setSizePolicy(
                        QtWidgets.QSizePolicy.Policy.Expanding,
                        QtWidgets.QSizePolicy.Policy.Fixed,
                    )
                    cell_layout.addWidget(combo)
                    # Carica valore salvato e connetti segnale di salvataggio persistente
                    combo_key = {1: "ocr_combo", 2: "translator_combo", 3: "inpainter_combo"}.get(index)
                    if combo_key:
                        saved_value = self._load_pipeline_setting(combo_key)
                        if saved_value:
                            combo.setCurrentText(saved_value)
                        combo.currentIndexChanged.connect(
                            lambda _, k=combo_key, c=combo: self._save_pipeline_setting(k, c.currentText())
                        )
                    # Riferimenti per accesso esterno
                    if index == 1:
                        self.pipeline_ocr_combo = combo
                    elif index == 2:
                        self.pipeline_translator_combo = combo
                    elif index == 3:
                        self.pipeline_inpainter_combo = combo
                else:
                    cell_layout.addSpacerItem(
                        QtWidgets.QSpacerItem(
                            20, 40,
                            QtWidgets.QSizePolicy.Policy.Minimum,
                            QtWidgets.QSizePolicy.Policy.Expanding,
                        )
                    )
                cell_layout.addStretch()
                self._pipeline_cells.append(cell)
                self._side_pipeline_grid.addWidget(cell, index // 3, index % 3)
                button.setSizePolicy(
                    QtWidgets.QSizePolicy.Policy.Expanding,
                    QtWidgets.QSizePolicy.Policy.Fixed,
                )
            self._side_pipeline_layout.addWidget(self.operations_layout_switch)
        else:
            self._cleanup_pipeline_cells()
            
            # Crea celle pipeline (pulsante + dropdown) anche per la barra superiore.
            self._pipeline_cells = []
            buttons = self.hbutton_group.get_button_group().buttons()
            dropdown_specs = [
                (self.settings_page.ui.ocr_engines, self.tr("Riconoscimento testo")),
                None,
                (self.settings_page.ui.supported_translators, self.tr("Traduttore")),
                (self.settings_page.ui.inpainters, self.tr("Inpainter")),
                None,
                None,
            ]
            for index, button in enumerate(buttons):
                cell = QtWidgets.QWidget()
                cell_layout = QtWidgets.QVBoxLayout(cell)
                cell_layout.setContentsMargins(0, 0, 0, 0)
                cell_layout.setSpacing(2)
                cell_layout.addWidget(button)

                spec = dropdown_specs[index]
                if spec is not None:
                    combo_list, _label = spec
                    combo = MComboBox()
                    combo.addItems(combo_list)
                    combo.setSizePolicy(
                        QtWidgets.QSizePolicy.Policy.Expanding,
                        QtWidgets.QSizePolicy.Policy.Fixed,
                    )
                    cell_layout.addWidget(combo)
                    # Carica valore salvato e connetti segnale di salvataggio persistente
                    combo_key = {1: "ocr_combo", 2: "translator_combo", 3: "inpainter_combo"}.get(index)
                    if combo_key:
                        saved_value = self._load_pipeline_setting(combo_key)
                        if saved_value:
                            combo.setCurrentText(saved_value)
                        combo.currentIndexChanged.connect(
                            lambda _, k=combo_key, c=combo: self._save_pipeline_setting(k, c.currentText())
                        )
                    if index == 1:
                        self.pipeline_ocr_combo = combo
                    elif index == 2:
                        self.pipeline_translator_combo = combo
                    elif index == 3:
                        self.pipeline_inpainter_combo = combo
                else:
                    cell_layout.addSpacerItem(
                        QtWidgets.QSpacerItem(
                            20, 40,
                            QtWidgets.QSizePolicy.Policy.Minimum,
                            QtWidgets.QSizePolicy.Policy.Expanding,
                        )
                    )
                cell_layout.addStretch()
                self._pipeline_cells.append(cell)

            # Contenitore orizzontale per la barra superiore
            self.pipeline_header_container = QtWidgets.QWidget()
            header_container_layout = QtWidgets.QHBoxLayout(self.pipeline_header_container)
            header_container_layout.setContentsMargins(0, 0, 0, 0)
            header_container_layout.setSpacing(4)
            for cell in self._pipeline_cells:
                header_container_layout.addWidget(cell)

            header_layout = self.operations_top_widget.layout()
            header_layout.insertWidget(0, self.pipeline_header_container)
            header_layout.insertWidget(1, self.operations_layout_switch)
            header_layout.insertWidget(3, self.webtoon_toggle)
            header_layout.insertWidget(4, self.manual_radio)
            header_layout.insertWidget(5, self.automatic_radio)
            header_layout.insertWidget(6, self.detect_all_button)
            header_layout.insertWidget(7, self.translate_button)
            header_layout.insertWidget(8, self.cancel_button)
            header_layout.insertWidget(9, self.batch_report_button)

        # Rendi tutti i 6 pulsanti manuali della stessa larghezza (entrambe le modalità)
        self._equalize_manual_button_widths()
        # Rendi i dropdown Riconosci e Traduci della stessa larghezza
        self._equalize_dropdown_widths()

        self.operations_top_widget.setVisible(not in_side)
        self._operations_section.setVisible(in_side)
        for widget in self._operation_widgets():
            widget.show()
        self._sync_operations_switch(in_side)
