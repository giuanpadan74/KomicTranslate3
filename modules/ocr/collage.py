"""Collage numerato per la trascrizione via vision-model.

Estratto da `geminiamo_ocr.py` (Stadio B del piano OCRgemini.md) per riuso da
parte del percorso browser (`modules/ocr/browser_ocr.py`, modalità secondaria
"solo trascrizione") senza duplicare il codice. Comportamento invariato per
GeminiamoOCR: i suoi metodi delegano qui.

Strategia: crop dei blocchi rilevati -> un'unica immagine con etichette rosse
numerate (max larghezza, padding) -> Gemini restituisce {"<N>": "testo"}.
"""
import json

import cv2
import numpy as np


def create_collage(crops, indices, max_width: int = 1500, padding: int = 20):
    """Cuce i crop in un'immagine sola con etichette ID rosse.

    Args:
        crops: lista di crop (np.ndarray, BGR o scala di grigi)
        indices: lista parallela degli ID da disegnare (1-based per il
            mapping con le chiavi block_N)
        max_width: larghezza massima del canvas
        padding: spazio bianco fra i crop

    Returns:
        (canvas, None) — il secondo valore resta per compatibilità con la
        firma storica di GeminiamoOCR._create_collage.
    """
    # Estimate canvas height
    canvas_width = max_width

    # First pass: calculate total height
    temp_x = padding
    temp_y = padding
    temp_row_h = 0

    for crop in crops:
        h, w = crop.shape[:2]
        # Handle case where single crop is wider than max width
        if w > canvas_width - 2 * padding:
            scale = (canvas_width - 2 * padding) / w
            w = int(w * scale)
            h = int(h * scale)

        if temp_x + w + padding > canvas_width:
            temp_x = padding
            temp_y += temp_row_h + padding
            temp_row_h = 0

        temp_row_h = max(temp_row_h, h)
        temp_x += w + padding

    canvas_height = temp_y + temp_row_h + padding

    # Create canvas (white background)
    canvas = np.ones((canvas_height, canvas_width, 3), dtype=np.uint8) * 255

    # Second pass: place images and draw labels
    current_x = padding
    current_y = padding
    row_height = 0

    for k, crop in enumerate(crops):
        h, w = crop.shape[:2]
        idx = indices[k]

        # Resize if needed (same logic as above)
        if w > canvas_width - 2 * padding:
            scale = (canvas_width - 2 * padding) / w
            new_w = int(w * scale)
            new_h = int(h * scale)
            crop = cv2.resize(crop, (new_w, new_h))
            w, h = new_w, new_h

        if current_x + w + padding > canvas_width:
            current_x = padding
            current_y += row_height + padding
            row_height = 0

        # Handle grayscale
        if len(crop.shape) == 2:
            crop = cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)

        canvas[current_y:current_y + h, current_x:current_x + w] = crop

        # Draw Label (ID)
        label = str(idx)
        font_scale = 1.0
        thickness = 2
        (text_w, text_h), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)

        # Draw background for text
        cv2.rectangle(canvas,
                      (current_x, current_y),
                      (current_x + text_w + 10, current_y + text_h + 10),
                      (0, 0, 255),
                      -1)  # Red filled

        # Draw text
        cv2.putText(canvas,
                    label,
                    (current_x + 5, current_y + text_h + 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale,
                    (255, 255, 255),
                    thickness)

        row_height = max(row_height, h)
        current_x += w + padding

    return canvas, None


def extract_crops(img, blk_list, expansion_percentage: int = 5):
    """Crop dei blocchi per il collage (stessa logica di GeminiamoOCR.process_image).

    Returns:
        (crops, positions, skipped): crop validi, posizioni 0-based nella
        blk_list data, e le posizioni scartate (box invalidi/vuoti).
    """
    from ..utils.textblock import adjust_text_line_coordinates

    crops, positions, skipped = [], [], []
    h_img, w_img = img.shape[:2]
    for i, blk in enumerate(blk_list):
        try:
            if blk.bubble_xyxy is not None:
                x1, y1, x2, y2 = blk.bubble_xyxy
            else:
                x1, y1, x2, y2 = adjust_text_line_coordinates(
                    blk.xyxy, expansion_percentage, expansion_percentage, img)
            if (x1 < x2 and y1 < y2 and x1 >= 0 and y1 >= 0
                    and x2 <= w_img and y2 <= h_img):
                crop = img[y1:y2, x1:x2]
                if crop.size > 0:
                    crops.append(crop)
                    positions.append(i)
                    continue
            skipped.append(i)
        except Exception:
            skipped.append(i)
    return crops, positions, skipped


def parse_json_response(text):
    """Estrae il dizionario {"<N>": "testo"} dalla risposta di Gemini."""
    try:
        cleaned_text = text.strip()
        if "```json" in cleaned_text:
            cleaned_text = cleaned_text.split("```json")[1].split("```")[0]
        elif "```" in cleaned_text:
            cleaned_text = cleaned_text.split("```")[1].split("```")[0]

        start_idx = cleaned_text.find('{')
        end_idx = cleaned_text.rfind('}')

        if start_idx != -1 and end_idx != -1:
            cleaned_text = cleaned_text[start_idx:end_idx + 1]

        return json.loads(cleaned_text)
    except Exception:
        # Comportamento storico: silenzio e dizionario vuoto
        return {}
