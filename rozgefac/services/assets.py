"""Asset preview: decode images (PNG/JPEG/GIF/BMP/IFF) via Pillow + HAS tools."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

from .tool_loader import load_tool

log = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".iff", ".ilbm", ".lbm"}
AUDIO_SUFFIXES = {".wav", ".mp3", ".mod", ".iff", ".8svx", ".raw"}


@dataclass
class ImagePreview:
    path: Path
    width: int
    height: int
    rgba_bytes: bytes  # raw RGBA8888
    palette: Optional[Sequence[Tuple[int, int, int]]] = None
    format_label: str = ""


class AssetPreviewService:
    """Host-side decode for the asset browser and future scene editors."""

    def is_image(self, path: Path) -> bool:
        return path.suffix.lower() in IMAGE_SUFFIXES

    def is_audio(self, path: Path) -> bool:
        suffix = path.suffix.lower()
        if suffix in {".wav", ".mp3", ".mod", ".8svx", ".raw"}:
            return True
        if suffix == ".iff":
            return self._iff_is_8svx(path)
        return False

    def classify(self, path: Path) -> str:
        path = Path(path)
        if not path.is_file():
            return "missing"
        suffix = path.suffix.lower()
        if suffix == ".iff":
            if self._iff_is_8svx(path):
                return "audio"
            return "image"
        if suffix in IMAGE_SUFFIXES:
            return "image"
        if suffix in {".wav", ".mp3", ".mod", ".8svx", ".raw"}:
            return "audio"
        if suffix == ".has":
            return "has"
        if suffix in {".rozproj", ".json", ".toml", ".md", ".txt", ".s"}:
            return "text"
        return "other"

    def load_image(self, path: Path) -> ImagePreview:
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix not in IMAGE_SUFFIXES:
            raise ValueError(f"Not an image: {path}")

        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("Pillow is required for image preview (pip install -e '.[ide]')") from exc

        palette: Optional[list[Tuple[int, int, int]]] = None
        format_label = suffix.lstrip(".").upper()

        if suffix in (".iff", ".ilbm", ".lbm"):
            iff = load_tool("iff_importer", "iff_importer.py")
            ilbm = iff.parse_iff_ilbm(str(path))
            rgba_img = self._decode_ilbm_rgba(ilbm, iff)
            if getattr(ilbm, "palette", None):
                palette = [(int(r), int(g), int(b)) for r, g, b in ilbm.palette]
            if getattr(ilbm, "is_ham6", False):
                format_label = "IFF ILBM HAM6"
            elif getattr(ilbm, "is_ham8", False):
                format_label = "IFF ILBM HAM8"
            else:
                format_label = f"IFF ILBM {getattr(ilbm, 'planes', '?')}pl"
        else:
            img = Image.open(str(path))
            if img.mode == "P":
                raw_pal = img.getpalette() or []
                palette = [
                    (raw_pal[i], raw_pal[i + 1], raw_pal[i + 2])
                    for i in range(0, min(len(raw_pal), 768), 3)
                ]
            rgba_img = img.convert("RGBA")

        width, height = rgba_img.size
        return ImagePreview(
            path=path,
            width=width,
            height=height,
            rgba_bytes=rgba_img.tobytes(),
            palette=palette,
            format_label=format_label,
        )

    def to_qimage(self, preview: ImagePreview):
        from PySide6.QtGui import QImage

        img = QImage(
            preview.rgba_bytes,
            preview.width,
            preview.height,
            preview.width * 4,
            QImage.Format.Format_RGBA8888,
        )
        return img.copy()  # detach from Python buffer lifetime

    def _decode_ilbm_rgba(self, ilbm: Any, iff_mod: Any):
        """HAM-aware ILBM → Pillow RGBA (mirrors tools/image_importer._iff_to_rgba)."""
        from PIL import Image

        if getattr(ilbm, "is_ham6", False) or getattr(ilbm, "is_ham8", False):
            rows = iff_mod.decode_ham_rgb_rows(ilbm)
            pixels = []
            for row in rows:
                for r, g, b in row:
                    if ilbm.is_ham6:
                        pixels.append((r * 17, g * 17, b * 17, 255))
                    else:
                        pixels.append(
                            (
                                min(255, (r << 2) | (r >> 4)),
                                min(255, (g << 2) | (g >> 4)),
                                min(255, (b << 2) | (b >> 4)),
                                255,
                            )
                        )
            out = Image.new("RGBA", (ilbm.width, ilbm.height))
            out.putdata(pixels)
            return out

        if not getattr(ilbm, "indices_by_row", None):
            ilbm.indices_by_row = iff_mod.ilbm_to_indices(ilbm)
        pixels = []
        for row in ilbm.indices_by_row:
            for idx in row:
                if idx < len(ilbm.palette):
                    r, g, b = ilbm.palette[idx]
                else:
                    r = g = b = 0
                pixels.append((r, g, b, 255))
        out = Image.new("RGBA", (ilbm.width, ilbm.height))
        out.putdata(pixels)
        return out

    @staticmethod
    def _iff_is_8svx(path: Path) -> bool:
        try:
            data = Path(path).read_bytes()[:12]
        except OSError:
            return False
        return len(data) >= 12 and data[0:4] == b"FORM" and data[8:12] == b"8SVX"
