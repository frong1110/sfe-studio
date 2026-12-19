# SPDX-License-Identifier: GPL-3.0-or-later
"""Tiny built-in SVG icon set (24x24, stroke), recolored to the active palette."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_P = {
    "dashboard": '<rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="5" rx="1"/><rect x="13" y="10" width="8" height="11" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/>',
    "currency": '<circle cx="12" cy="12" r="9"/><path d="M14.5 9a2.5 2 0 0 0-2.5-1.5c-1.5 0-2.5.8-2.5 2s1 1.7 2.5 2 2.5.8 2.5 2-1 2-2.5 2A2.5 2 0 0 1 9.5 15M12 6v1.5M12 16.5V18"/>',
    "cats": '<path d="M4 4l4 3h8l4-3v9a8 7 0 0 1-16 0z"/><circle cx="9" cy="12" r=".8"/><circle cx="15" cy="12" r=".8"/>',
    "stages": '<path d="M4 21V4M4 4h12l-2 4 2 4H4"/>',
    "treasures": '<rect x="3" y="9" width="18" height="11" rx="2"/><path d="M3 13h18M5 9V7a7 4 0 0 1 14 0v2M12 12v3"/>',
    "items": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 8v8l9 5 9-5V8M12 13v8"/>',
    "misc": '<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>',
    "account": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 7 0 0 1 16 0"/>',
    "save_manager": '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v6h8V3M8 21v-7h8v7"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
    "open": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "save": '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v6h8V3"/>',
    "save_as": '<path d="M5 3h11l3 3v7M5 3v18h8M8 3v6h8V3"/><path d="M16 21l5-5 2 2-5 5h-2z"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H10a6 6 0 0 0 0 12h3"/>',
    "backup": '<path d="M4 12a8 8 0 1 0 3-6.2L4 8M4 3v5h5"/><path d="M12 8v4l3 2"/>',
}


def icon_scale() -> int:
    """Render icons at the screen's pixel ratio (at least 2x) so they stay crisp at 150-300%."""
    import math

    screen = QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen is not None else 1.0
    return max(2, math.ceil(ratio))


def make_icon(name: str, color: str, size: int = 20) -> QIcon:
    body = _P.get(name, "")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
           f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    scale = icon_scale()
    img = QImage(size * scale, size * scale, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    pm = QPixmap.fromImage(img)
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)


def app_icon() -> QIcon:
    """Application icon (original artwork shipped as package data)."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "assets" / "icon.svg"
    return QIcon(str(path)) if path.is_file() else QIcon()
