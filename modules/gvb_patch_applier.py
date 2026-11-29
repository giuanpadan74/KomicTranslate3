import numpy as np
from PySide6 import QtCore, QtGui

from app.ui.messages import Messages
from modules.gvb_image_state import image_to_base64, qimage_signature
from modules.region_patch_service import apply_patch_to_qimage


class GvbPatchApplier:
    def __init__(self, host, session, current_qimage_getter, result_qimage_getter, current_qimage_setter):
        self.host = host
        self.session = session
        self.current_qimage_getter = current_qimage_getter
        self.result_qimage_getter = result_qimage_getter
        self.current_qimage_setter = current_qimage_setter

    def store_result_image(self, image: QtGui.QImage):
        self.session.edited_png_base64 = image_to_base64(image)
        self.session.edited_signature = qimage_signature(image)

    def apply_result(self):
        if not self.session.has_result() or not self.session.source_rect:
            return
        source_image = self.current_qimage_getter()
        patch_image = self.result_qimage_getter()
        rect = QtCore.QRect(*self.session.source_rect)
        result_image = apply_patch_to_qimage(source_image, rect, patch_image)
        if result_image.isNull():
            Messages.show_error(self.host, 'Patch fallita', 'Impossibile applicare la patch alla tavola.')
            return
        self.current_qimage_setter(result_image)

        # Aggiorna anche l'immagine di sfondo del controller e la history:
        # senza questo la patch resta solo sul pixmap visivo e sparisce al
        # cambio pagina (che ricarica da image_data) e al salvataggio progetto
        # (che imballa i blob da image_history, non image_data).
        try:
            rgb = result_image.convertToFormat(QtGui.QImage.Format.Format_RGB888)
            w, h = rgb.width(), rgb.height()
            ptr = rgb.bits()
            arr = np.array(ptr).reshape(h, rgb.bytesPerLine())[:, :w * 3]
            arr = arr.reshape(h, w, 3).copy()
            image_ctrl = getattr(self.host, 'image_ctrl', None)
            if image_ctrl is not None and self.host.curr_img_idx >= 0:
                file_path = self.host.image_files[self.host.curr_img_idx]
                # Registra una nuova versione su disco (temp file + history),
                # cosi' la patch sopravvive anche a save/riapertura del progetto.
                # SetImageCommand.__init__ chiama gia' update_image_history.
                from app.ui.commands.image import SetImageCommand
                SetImageCommand(self.host, file_path, arr, display=False)
        except Exception:
            pass

        self.session.status = 'applied'
        saver = getattr(self.host, '_schedule_save_current_image_state', None)
        if callable(saver):
            saver(100)
        else:
            image_ctrl = getattr(self.host, 'image_ctrl', None)
            if image_ctrl is not None:
                image_ctrl.save_current_image_state()
        Messages.show_info(self.host, 'Patch applicata', 'La porzione modificata è stata reintegrata.', duration=4)
