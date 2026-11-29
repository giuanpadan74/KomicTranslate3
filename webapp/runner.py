"""Headless page runner for the web app.

MVP strategy: one API call per page performs OCR + translation at once
(the same idea as the desktop "single-pass" mode). The model returns
normalised bounding boxes, the original text and its translation; the
runner then renders the translated text back into the image with Pillow.

This keeps the server lightweight: no GPU, no ONNX detector and no
pywebview window are required. The desktop app remains the full-featured
editor; the web app is the "translate & download" frontend for phones.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from pathlib import Path
from typing import Callable, Iterable

import requests
from PIL import Image, ImageDraw, ImageFont

ProgressCB = Callable[[int, int, str], None]


class RunnerError(RuntimeError):
    """Raised when a page cannot be processed."""


SYSTEM_PROMPT = """You are an expert comic and manga translator.
Analyse the page image, find EVERY visible text balloon or text region,
read the original text and translate it accurately into {target}.

Return ONLY a compact JSON array, no markdown fences, no commentary:
[{{"bbox":[x1,y1,x2,y2],"orig":"original text","translation":"translated text"}}]

Rules:
- Coordinates are integers 0-1000, normalised to image width/height.
- Keep the natural reading order and include onomatopoeia.
- Translate into {target}; preserve tone and character voices.
- If a region has no text, omit it. If the page has no text, return [].
"""


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _extract_json(text: str) -> list[dict]:
    """Strip fences and recover the first JSON array from a model answer."""
    text = re.sub(r"```(?:json)?", "", text, flags=re.IGNORECASE).strip()
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        # Last resort: salvage individual objects.
        data = []
        for chunk in re.findall(r"\{[^{}]*\}", text[start : end + 1]):
            try:
                data.append(json.loads(chunk))
            except json.JSONDecodeError:
                continue
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict)]


class JobRunner:
    """Translate pages through an LLM API, then render the result."""

    MODELS = {
        "gemini": os.getenv("KT3_GEMINI_MODEL", "gemini-2.5-flash"),
        "gpt": os.getenv("KT3_GPT_MODEL", "gpt-4.1-mini"),
        "claude": os.getenv("KT3_CLAUDE_MODEL", "claude-sonnet-4-5"),
    }

    def __init__(self, source_lang: str, target_lang: str, translator: str = "gemini") -> None:
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.translator = (translator or "gemini").lower()
        if self.translator not in self.MODELS:
            raise RunnerError(f"Unsupported translator: {translator}")
        self.api_key = os.getenv(self._key_env(), "").strip()
        if not self.api_key:
            raise RunnerError(f"Missing API key: set {self._key_env()} on the server")

    def _key_env(self) -> str:
        return {
            "gemini": "GEMINI_API_KEY",
            "gpt": "OPENAI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
        }[self.translator]

    # ------------------------------------------------------------------ API
    def _call_api(self, image: Image.Image) -> str:
        prompt = SYSTEM_PROMPT.format(target=self.target_lang)
        prefix = f"Source language: {self.source_lang}.\n"
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        if self.translator == "gemini":
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{self.MODELS['gemini']}:generateContent?key={self.api_key}"
            )
            payload = {
                "contents": [{"parts": [{"inline_data": {"mime_type": "image/jpeg", "data": b64}}, {"text": prefix + prompt}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
            }
            response = requests.post(url, json=payload, timeout=300)
            response.raise_for_status()
            data = response.json()
            parts = data["candidates"][0]["content"].get("parts", [])
            return "".join(p.get("text", "") for p in parts)

        if self.translator == "gpt":
            payload = {
                "model": self.MODELS["gpt"],
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prefix + prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        ],
                    }
                ],
                "max_tokens": 4096,
            }
            response = requests.post(
                "https://api.openai.com/v1/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=300,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"] or ""

        # Claude
        payload = {
            "model": self.MODELS["claude"],
            "max_tokens": 4096,
            "system": prefix + prompt,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                        {"type": "text", "text": "Translate every text region in this comic page."},
                    ],
                }
            ],
        }
        response = requests.post(
            "https://api.anthropic.com/v1/messages",
            json=payload,
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            timeout=300,
        )
        response.raise_for_status()
        return "".join(b.get("text", "") for b in response.json().get("content", []))

    # --------------------------------------------------------------- render
    @staticmethod
    def _render(image: Image.Image, items: list[dict]) -> Image.Image:
        if not items:
            return image
        canvas = image.convert("RGBA")
        draw = ImageDraw.Draw(canvas)
        w, h = canvas.size
        for item in items:
            raw = item.get("bbox") or item.get("box") or []
            if len(raw) != 4:
                continue
            try:
                x1, y1, x2, y2 = (float(v) for v in raw)
            except (TypeError, ValueError):
                continue
            # Gemini returns 0-1000 coords; accept pixel coords too.
            if max(x1, y1, x2, y2) <= 1000:
                x1, x2 = x1 * w / 1000, x2 * w / 1000
                y1, y2 = y1 * h / 1000, y2 * h / 1000
            x1, y1 = max(0, int(x1)), max(0, int(y1))
            x2, y2 = min(w, int(x2)), min(h, int(y2))
            if x2 - x1 < 8 or y2 - y1 < 8:
                continue

            # Cover the original text with a clean white balloon.
            draw.rectangle((x1, y1, x2, y2), fill=(255, 255, 255, 245))

            text = str(item.get("translation") or item.get("transl") or item.get("text") or "").strip()
            if not text:
                continue
            box_w, box_h = x2 - x1 - 8, y2 - y1 - 6
            size = max(10, min(48, int(box_h / max(1, len(text.split())) * 1.6)))
            font = _font(size)
            words, lines, current = text.split(), [], ""
            for word in words:
                candidate = f"{current} {word}".strip()
                if current and draw.textlength(candidate, font=font) > box_w:
                    lines.append(current)
                    current = word
                else:
                    current = candidate
            if current:
                lines.append(current)
            line_h = size + 4
            if len(lines) * line_h > box_h:
                size = max(9, int(box_h / max(1, len(lines))) - 3)
                font = _font(size)
                line_h = size + 3
            y = y1 + 3 + max(0, (box_h - len(lines) * line_h) // 2)
            for line in lines:
                tw = draw.textlength(line, font=font)
                draw.text((x1 + 4 + max(0, (box_w - tw) / 2), y), line, fill=(10, 10, 10, 255), font=font)
                y += line_h
        return canvas.convert("RGB")

    # ------------------------------------------------------------ public API
    def process(self, images: Iterable[Path], progress: ProgressCB | None = None) -> list[Image.Image]:
        paths = list(images)
        results: list[Image.Image] = []
        for index, path in enumerate(paths, 1):
            if progress:
                progress(index - 1, len(paths), f"Translating page {index}/{len(paths)}…")
            with Image.open(path) as raw:
                image = raw.convert("RGB")
            try:
                answer = self._call_api(image)
                items = _extract_json(answer)
            except requests.RequestException as exc:
                raise RunnerError(f"API request failed on page {index}: {exc}") from exc
            results.append(self._render(image, items))
            if progress:
                progress(index, len(paths), f"Page {index}/{len(paths)} done ({len(items)} block(s))")
        return results
