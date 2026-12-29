"""Crisp nearest-neighbor HD pixel canvas and 5x7 bitmap font renderer."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage


# Crisp 5x7 retro pixel bitmap font for high-definition UI badges & overlays
PIXEL_FONT: dict[str, list[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "I": ["111", "010", "010", "010", "010", "010", "111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "z": ["0000", "0000", "1111", "0010", "0100", "1000", "1111"],
    "!": ["11", "11", "11", "11", "11", "00", "11"],
    "?": ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
    ">": ["1000", "0100", "0010", "0001", "0010", "0100", "1000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    " ": ["000", "000", "000", "000", "000", "000", "000"],
    "✓": ["0000001", "0000011", "0000110", "1101100", "0111000", "0010000", "0000000"],
    "♪": ["000111", "000101", "000100", "000100", "011100", "111100", "011000"],
}


class PixelCanvas:
    """Offscreen logical pixel grid rendered strictly without smoothing."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.image = QImage(width, height, QImage.Format.Format_ARGB32)
        self.clear()

    def clear(self) -> None:
        self.image.fill(Qt.GlobalColor.transparent)

    def px(self, x: int, y: int, color: QColor) -> None:
        """Set a single logical pixel with alpha blending if translucent."""
        if 0 <= x < self.width and 0 <= y < self.height:
            a = color.alpha()
            if a == 0:
                return
            if a == 255:
                self.image.setPixelColor(x, y, color)
            else:
                dst = self.image.pixelColor(x, y)
                da = dst.alpha()
                if da == 0:
                    self.image.setPixelColor(x, y, color)
                else:
                    inv = 255 - a
                    out_a = a + (da * inv) // 255
                    if out_a == 0:
                        return
                    r = (color.red() * a + dst.red() * da * inv // 255) // out_a
                    g = (color.green() * a + dst.green() * da * inv // 255) // out_a
                    b = (color.blue() * a + dst.blue() * da * inv // 255) // out_a
                    self.image.setPixelColor(x, y, QColor(r, g, b, out_a))

    def rect(self, x: int, y: int, w: int, h: int, color: QColor) -> None:
        if w <= 0 or h <= 0:
            return
        for dy in range(h):
            py = y + dy
            if 0 <= py < self.height:
                for dx in range(w):
                    px_x = x + dx
                    if 0 <= px_x < self.width:
                        self.px(px_x, py, color)

    def hline(self, x: int, y: int, length: int, color: QColor) -> None:
        self.rect(x, y, length, 1, color)

    def vline(self, x: int, y: int, length: int, color: QColor) -> None:
        self.rect(x, y, 1, length, color)

    def line(self, x0: int, y0: int, x1: int, y1: int, color: QColor) -> None:
        """Bresenham integer pixel line (ideal for crisp parachute cords & fishing line)."""
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self.px(x, y, color)
            if x == x1 and y == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def blit(
        self,
        x: int,
        y: int,
        rows: list[str],
        color_map: dict[str, QColor],
        flip_x: bool = False,
        scale: int = 1,
    ) -> None:
        """Draw a string-art pixel sprite using a character-to-color table."""
        for dy, row in enumerate(rows):
            src = row[::-1] if flip_x else row
            for dx, ch in enumerate(src):
                col = color_map.get(ch)
                if col is not None:
                    if scale == 1:
                        self.px(x + dx, y + dy, col)
                    else:
                        self.rect(x + dx * scale, y + dy * scale, scale, scale, col)

    def measure_text(self, text: str, spacing: int = 1) -> int:
        if not text:
            return 0
        width = 0
        for i, ch in enumerate(text):
            glyph = PIXEL_FONT.get(ch, PIXEL_FONT[" "])
            width += len(glyph[0])
            if i < len(text) - 1:
                width += spacing
        return width

    def text(
        self,
        x: int,
        y: int,
        text: str,
        color: QColor,
        spacing: int = 1,
        shadow: QColor | None = None,
    ) -> None:
        cursor_x = x
        for ch in text:
            glyph = PIXEL_FONT.get(ch, PIXEL_FONT[" "])
            if shadow is not None:
                for dy, row in enumerate(glyph):
                    for dx, bit in enumerate(row):
                        if bit == "1":
                            self.px(cursor_x + dx + 1, y + dy + 1, shadow)
            for dy, row in enumerate(glyph):
                for dx, bit in enumerate(row):
                    if bit == "1":
                        self.px(cursor_x + dx, y + dy, color)
            cursor_x += len(glyph[0]) + spacing

    def is_opaque_at(self, lx: int, ly: int, radius: int = 2) -> bool:
        """Check whether a logical pixel (or small neighbor radius) is clickable."""
        for dy in range(-radius, radius + 1):
            py = ly + dy
            if 0 <= py < self.height:
                for dx in range(-radius, radius + 1):
                    px_x = lx + dx
                    if 0 <= px_x < self.width:
                        if self.image.pixelColor(px_x, py).alpha() > 16:
                            return True
        return False

    def scaled_image(self, pixel_size: int) -> QImage:
        """Return an integer-scaled nearest-neighbor QImage with zero blur."""
        if pixel_size <= 1:
            return self.image
        return self.image.scaled(
            self.width * pixel_size,
            self.height * pixel_size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
