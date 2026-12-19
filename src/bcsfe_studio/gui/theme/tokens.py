# SPDX-License-Identifier: GPL-3.0-or-later
"""Design tokens (colors, spacing, type) and the QSS generated from them. No colors elsewhere."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str          # window
    surface: str     # sidebar / top bar
    card: str        # cards
    border: str
    text: str
    text_muted: str
    accent: str
    accent_text: str
    accent_hover: str
    hover: str       # neutral hover / selected row
    warning: str
    danger: str
    success: str


DARK = Palette("dark", "#16181d", "#1d2026", "#242831", "#333844", "#e6e8ec", "#9aa1ad",
               "#4f8cff", "#ffffff", "#6aa0ff", "#2c313c", "#f0b429", "#ef5350", "#4caf7d")
LIGHT = Palette("light", "#f3f4f7", "#ffffff", "#ffffff", "#dcdfe6", "#1f2430", "#667085",
                "#2f6fed", "#ffffff", "#4c82f0", "#e9edf5", "#b7791f", "#d32f2f", "#2e7d5b")

SPACE = {"xs": 4, "sm": 8, "md": 16, "lg": 24, "xl": 32}
RADIUS = 10
FONT_FAMILY = '"Malgun Gothic", "Segoe UI", "Noto Sans CJK KR", sans-serif'


def palette(name: str) -> Palette:
    return LIGHT if name == "light" else DARK


def build_qss(p: Palette) -> str:
    return f"""
* {{ font-family: {FONT_FAMILY}; font-size: 14px; color: {p.text}; }}
QMainWindow, QWidget#page, QStackedWidget {{ background: {p.bg}; }}
QWidget#topbar, QWidget#sidebar, QWidget#statusbar {{ background: {p.surface}; }}
QWidget#topbar {{ border-bottom: 1px solid {p.border}; }}
QWidget#statusbar {{ border-top: 1px solid {p.border}; }}
QWidget#sidebar {{ border-right: 1px solid {p.border}; }}
QLabel#appTitle {{ font-size: 16px; font-weight: 700; }}
QLabel#pageTitle {{ font-size: 22px; font-weight: 700; }}
QLabel#muted, QLabel#statusText {{ color: {p.text_muted}; }}
QLabel#badge {{ background: {p.hover}; border-radius: 10px; padding: 2px 10px; color: {p.text_muted}; }}
QLabel#badgeWarn {{ background: {p.warning}; border-radius: 10px; padding: 2px 10px; color: #000; }}
QFrame#card {{ background: {p.card}; border: 1px solid {p.border}; border-radius: {RADIUS}px; }}
QLabel#cardTitle {{ font-size: 15px; font-weight: 600; }}
QPushButton {{ background: {p.card}; border: 1px solid {p.border}; border-radius: 8px; padding: 6px 14px; }}
QPushButton:hover {{ background: {p.hover}; }}
QPushButton:disabled {{ color: {p.text_muted}; background: {p.surface}; }}
QPushButton#primary {{ background: {p.accent}; color: {p.accent_text}; border: none; }}
QPushButton#primary:hover {{ background: {p.accent_hover}; }}
QPushButton#primary:disabled {{ background: {p.hover}; color: {p.text_muted}; }}
QPushButton#navButton {{ text-align: left; border: none; border-radius: 8px; padding: 9px 12px; background: transparent; }}
QPushButton#navButton:hover {{ background: {p.hover}; }}
QPushButton#navButton:checked {{ background: {p.accent}; color: {p.accent_text}; font-weight: 600; }}
QComboBox, QLineEdit, QSpinBox {{ background: {p.bg}; border: 1px solid {p.border}; border-radius: 8px; padding: 5px 10px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{ border: 1px solid {p.accent}; }}
QPushButton:focus, QCheckBox:focus {{ outline: none; border: 1px solid {p.accent}; }}
QPushButton#navButton:focus {{ border: 1px solid {p.accent}; }}
QTabBar::tab:focus {{ border: 1px solid {p.accent}; }}
QComboBox QAbstractItemView {{ background: {p.card}; selection-background-color: {p.accent}; }}
QTableView, QTableWidget {{ background: {p.card}; alternate-background-color: {p.bg}; border: 1px solid {p.border};
  border-radius: 8px; gridline-color: {p.border}; selection-background-color: {p.accent};
  selection-color: {p.accent_text}; }}
QListView, QListWidget {{ background: {p.card}; border: 1px solid {p.border}; border-radius: 8px;
  selection-background-color: {p.accent}; selection-color: {p.accent_text}; outline: none; }}
QListView::item, QListWidget::item {{ padding: 3px 6px; }}
QListView::item:hover, QListWidget::item:hover {{ background: {p.hover}; }}
QHeaderView::section {{ background: {p.surface}; color: {p.text_muted}; border: none;
  border-bottom: 1px solid {p.border}; padding: 6px 8px; }}
QTableCornerButton::section {{ background: {p.surface}; border: none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QTabWidget::pane {{ border: 1px solid {p.border}; border-radius: 8px; top: -1px; background: transparent; }}
QTabBar::tab {{ background: {p.surface}; color: {p.text_muted}; border: 1px solid {p.border};
  border-bottom: none; border-top-left-radius: 8px; border-top-right-radius: 8px;
  padding: 7px 14px; margin-right: 3px; }}
QTabBar::tab:selected {{ background: {p.accent}; color: {p.accent_text}; border-color: {p.accent}; }}
QTabBar::tab:hover:!selected {{ background: {p.hover}; }}
QGroupBox {{ border: 1px solid {p.border}; border-radius: 8px; margin-top: 16px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 12px;
  padding: 0 6px; color: {p.text_muted}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p.border}; border-radius: 4px;
  background: {p.bg}; }}
QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; }}
QToolTip {{ background: {p.card}; border: 1px solid {p.border}; padding: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 5px; min-height: 24px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {p.border}; border-radius: 5px; min-width: 24px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
"""
