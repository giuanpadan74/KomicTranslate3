from dataclasses import dataclass


@dataclass
class RegionEditSession:
    source_image_path: str = ""
    source_rect: tuple[int, int, int, int] | None = None
    cropped_png_base64: str = ""
    edited_png_base64: str = ""
    cropped_signature: str = ""
    edited_signature: str = ""
    status: str = "idle"

    def reset(self):
        self.source_image_path = ""
        self.source_rect = None
        self.cropped_png_base64 = ""
        self.edited_png_base64 = ""
        self.cropped_signature = ""
        self.edited_signature = ""
        self.status = "idle"

    def is_ready(self) -> bool:
        return bool(self.source_image_path and self.source_rect and self.cropped_png_base64)

    def has_result(self) -> bool:
        return bool(self.edited_png_base64)
