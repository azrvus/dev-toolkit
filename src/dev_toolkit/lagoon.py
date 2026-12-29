"""A quiet, two-pixels-per-cell backdrop for unused terminal space."""

from functools import lru_cache
from math import sin

from rich.cells import cell_len
from rich.segment import Segment
from rich.style import Style
from textual.strip import Strip
from textual.widgets import Static

# Facing right. The tail moves independently of the body.
KOI = (
    "       ++",
    "+    +oooo++",
    "oo  +owwwwooo",
    " ooowwwowww@w+",
    "oo  owwwoooww",
    "+    +oowww+",
    "        ++",
)
FRY = ("    ++", "+ +www+", " oowwo@+", "+ +ooo+", "    +")
SCALES = (
    {"w": "#fff3d6", "o": "#ff836e", "+": "#ffb391", "@": "#241631"},
    {"w": "#b9fffa", "o": "#45ccdf", "+": "#7eb3ff", "@": "#152040"},
)


def shoal(width, height, frame):
    """Place fish in separate swimming lanes below the last occupied line."""
    pixels = {}
    if width < 32 or height < 3:
        return pixels
    lead = KOI if height >= 4 else FRY
    for i, (sprite, offset) in enumerate(((lead, 0.65), (FRY, 0.31), (FRY, 0.17))):
        if i and (height < 7 or width < 65):
            break
        left = (
            round(
                (width + 16)
                * ((offset + frame * (0.35 if not i else -0.24) / (width + 16)) % 1)
            )
            - 14
        )
        water = 2 * height
        center = water * (0.68 if height >= 7 else 0.5) if not i else water * 0.25
        top = max(
            0,
            min(
                water - len(sprite) - 1,
                round(center - len(sprite) / 2 + sin(frame * 0.16 + i)),
            ),
        )
        for y, row in enumerate(sprite):
            for x, mark in enumerate(row):
                if mark == " ":
                    continue
                tail = round(sin(frame * 0.65 + i)) if x < 2 else 0
                pixels[left + (7 - x if i else x), max(0, top + y + tail)] = SCALES[
                    bool(i)
                ][mark]
    return pixels


@lru_cache(maxsize=4096)
def shade(hue, intensity):
    stops = ((85, 244, 220), (91, 157, 255), (162, 112, 255), (255, 127, 201))
    index = min(2, hue // 12)
    t = hue / 12 - index
    return "#" + "".join(
        f"{round(base + (a + (b - a) * t - base) * intensity / 32):02x}"
        for base, a, b in zip((16, 17, 27), stops[index], stops[index + 1])
    )


@lru_cache(maxsize=8192)
def tile(upper, lower):
    return Segment("▀", Style(color=upper, bgcolor=lower))


class Lagoon(Static):
    """Leave every text cell untouched, with a soft safety margin around it."""

    def render_line(self, y):
        line = super().render_line(y)
        width, height = self.size
        if width < 22 or height < 2 or y >= self.parent.size.height + 1:
            return line
        if (
            y == 0
            or getattr(self, "_bounds", None) != self.size
            or self._phase != self.app.frame
        ):
            self._bounds = self.size
            self._phase = self.app.frame
            read = super().render_line
            self._ends = [
                cell_len(read(i).text.rstrip())
                for i in range(min(height, self.parent.size.height + 1))
            ]
            self._start = max(
                (i + 1 for i, end in enumerate(self._ends) if end), default=0
            )
            self._fish = shoal(width, len(self._ends) - self._start, self._phase)
        if y >= len(self._ends):
            return line
        edge = max(self._ends[max(0, y - 1) : y + 2]) if y < self._start else 0
        start = max(edge + 2 if edge else 0, cell_len(line.text.rstrip()))
        if width - start < 8:
            return line
        phase = self._phase * 0.035
        segments = []
        for x in range(start, width):
            u = x / width
            hue = round(30 * u + 3 + 3 * sin(phase + u * 5))
            wave = 0.58 + 0.21 * sin(u * 7 - phase) + 0.09 * sin(u * 13 + phase)
            fade = (
                min(1, (x - start) / 12)
                if edge
                else min(1, (y - self._start + 1) / 4)
                if y >= self._start
                else 0
            )
            pair = []
            for k in (0, 1):
                dy = 2 * (y - self._start) + k
                color = self._fish.get((x, dy))
                if not color:
                    v = (2 * y + k) / max(1, 2 * len(self._ends) - 1)
                    light = (
                        3
                        + 13 * max(0, 1 - abs(v - wave) * 3) ** 2
                        + 6 * max(0, 1 - abs(v - 0.85 + 0.12 * sin(8 * u + phase)) * 5)
                    )
                    color = shade(hue, round(light * fade))
                pair.append(color)
            segments.append(tile(*pair))
        return Strip.join(
            [
                line.adjust_cell_length(start, self.visual_style.rich_style),
                Strip(segments, width - start),
            ]
        )
