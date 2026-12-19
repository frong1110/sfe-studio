# SPDX-License-Identifier: GPL-3.0-or-later
"""Model/View for the cat list: thousands of rows, only visible rows are rendered/loaded."""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QIcon, QPixmap

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.features.cats import RARITY_KEYS, CatService
from bcsfe_studio.service.images import CatImageStore

COLS = ("id", "icon", "name", "rarity", "owned", "form", "level", "guide")
SORT_ROLE = Qt.ItemDataRole.UserRole + 1
ICON_W, ICON_H = 56, 42


class IconCache:
    """LRU cache of scaled icons, loaded lazily from the local image store."""

    def __init__(self, store: CatImageStore, capacity: int = 600) -> None:
        self.store, self.capacity = store, capacity
        self._cache: OrderedDict[tuple[int, int], QIcon | None] = OrderedDict()

    def get(self, cat_id: int, form: int) -> QIcon | None:
        key = (cat_id, form)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        path = self.store.find(cat_id, form)
        icon = None
        if path is not None:
            pm = QPixmap(str(path))
            if not pm.isNull():
                icon = QIcon(pm.scaled(ICON_W, ICON_H, Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        self._cache[key] = icon
        if len(self._cache) > self.capacity:
            self._cache.popitem(last=False)
        return icon

    def clear(self) -> None:
        self._cache.clear()


class CatTableModel(QAbstractTableModel):
    def __init__(self, service: CatService, icons: IconCache) -> None:
        super().__init__()
        self.service, self.icons = service, icons
        self._rows = 0   # row count last announced to the views

    # --- helpers ----------------------------------------------------------------------
    def _cat(self, row: int):
        return self.service.cats[row]

    def cat_id(self, row: int) -> int:
        return self._cat(row).id

    def _live_rows(self) -> int:
        return len(self.service.cats) if self.service.session.has_save else 0

    def sync(self) -> None:
        """Tell the views about the current save: reset if the row count changed, else
        just repaint values."""
        if self._live_rows() != self._rows:
            self.beginResetModel()
            self._rows = self._live_rows()
            self.endResetModel()
        elif self._rows:
            self.dataChanged.emit(self.index(0, 0), self.index(self._rows - 1, len(COLS) - 1))

    refresh_values = sync

    # --- Qt API -----------------------------------------------------------------------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else self._rows

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(f"cats.col.{COLS[section]}")
        return None

    def rarity_text(self, rarity: int) -> str:
        key = RARITY_KEYS[rarity] if 0 <= rarity < len(RARITY_KEYS) else "unknown"
        return tr(f"cats.rarity.{key}")

    def _value(self, cat, meta, col: str):
        if col == "id":
            return cat.id
        if col == "name":
            return meta.display_name(cat.current_form if cat.unlocked else 0)
        if col == "rarity":
            return meta.rarity
        if col == "owned":
            return int(bool(cat.unlocked))
        if col == "form":
            return cat.current_form + 1
        if col == "level":
            return cat.upgrade.get_base() * 1000 + cat.upgrade.plus
        if col == "guide":
            return int(bool(cat.catguide_collected))
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        cat = self._cat(index.row())
        meta = self.service.catalog.get(cat.id)
        col = COLS[index.column()]
        if role == SORT_ROLE:
            v = self._value(cat, meta, col)
            return (v or "") if col == "name" else v
        if role == Qt.ItemDataRole.DecorationRole and col == "icon":
            return self.icons.get(cat.id, cat.current_form if cat.unlocked else 0)
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignVCenter | (
                Qt.AlignmentFlag.AlignLeft if col == "name" else Qt.AlignmentFlag.AlignHCenter))
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if col == "id":
            return str(cat.id)
        if col == "name":
            return meta.display_name(cat.current_form if cat.unlocked else 0) or f"#{cat.id}"
        if col == "rarity":
            return self.rarity_text(meta.rarity)
        if col == "owned":
            return tr("cats.owned_yes") if cat.unlocked else tr("cats.owned_no")
        if col == "form":
            return tr("cats.form_fmt", n=cat.current_form + 1) if cat.unlocked else ""
        if col == "level":
            return (tr("cats.level_fmt", base=cat.upgrade.get_base(), plus=cat.upgrade.plus)
                    if cat.unlocked else "")
        if col == "guide":
            return "✓" if cat.catguide_collected else ""
        return None


class CatFilterProxy(QSortFilterProxyModel):
    """Search by name/ID, rarity and ownership; sorts on raw values (SORT_ROLE)."""

    def __init__(self) -> None:
        super().__init__()
        self.text = ""
        self.rarity = -2      # -2 = all
        self.owned = 0        # 0 all, 1 owned, 2 not owned
        self.setSortRole(SORT_ROLE)

    def set_filters(self, text: str | None = None, rarity: int | None = None,
                    owned: int | None = None) -> None:
        begin = getattr(self, "beginFilterChange", None)  # Qt >= 6.9
        if begin:
            begin()
        if text is not None:
            self.text = text.strip().lower()
        if rarity is not None:
            self.rarity = rarity
        if owned is not None:
            self.owned = owned
        if begin:
            self.endFilterChange()
        else:
            self.invalidateFilter()

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:
        model: CatTableModel = self.sourceModel()  # type: ignore[assignment]
        cat = model._cat(row)
        meta = model.service.catalog.get(cat.id)
        if self.owned == 1 and not cat.unlocked:
            return False
        if self.owned == 2 and cat.unlocked:
            return False
        if self.rarity != -2 and meta.rarity != self.rarity:
            return False
        if self.text:
            if self.text.lstrip("#").isdigit() and int(self.text.lstrip("#")) == cat.id:
                return True
            return any(self.text in n.lower() for n in meta.names)
        return True
