# SPDX-License-Identifier: GPL-3.0-or-later
"""Stages (clear counts / progress) and Treasures pages share one chapter table."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.pages.map_widget import MapGroupWidget
from bcsfe_studio.gui.pages.special_widgets import (
    AkuWidget,
    EnigmaWidget,
    ItfWidget,
    OutbreakWidget,
    ScoresWidget,
)
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.maps import BY_KEY, GROUPS
from bcsfe_studio.service.features.story import (
    CHAPTERS,
    STAGES,
    chapter_type,
    load_story_names,
    load_treasure_groups,
)


class _ChapterTablePage(Page):
    value_header = ""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.names: dict[str, Any] = {}
        self._names_for: object | None = None
        self._loading = False
        self.hint = QLabel(tr("story.no_save"))
        self.hint.setObjectName("muted")
        self.root.addWidget(self.hint)
        bar = QHBoxLayout()
        self.chapter = QComboBox()
        for i in range(CHAPTERS):
            self.chapter.addItem(self._chapter_label(i), i)
        bar.addWidget(self.chapter, 1)
        self.extra_bar = QHBoxLayout()
        bar.addLayout(self.extra_bar)
        self.root.addLayout(bar)
        self.info = QLabel()
        self.info.setObjectName("muted")
        self.root.addWidget(self.info)
        self.table = QTableWidget(STAGES, 3)
        self.table.setHorizontalHeaderLabels(
            [tr("story.col.no"), tr("story.col.name"), self.value_header])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.resizeSection(0, 50)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hh.resizeSection(2, 130)
        self.spins: list[QSpinBox] = []
        for i in range(STAGES):
            it = QTableWidgetItem(str(i + 1))
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(""))
            sp = QSpinBox()
            sp.setKeyboardTracking(False)
            sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.setAlignment(Qt.AlignmentFlag.AlignRight)
            sp.editingFinished.connect(lambda idx=i, s=sp: self._commit(idx, s))
            self.table.setCellWidget(i, 2, sp)
            self.spins.append(sp)
        self.root.addWidget(self.table, 1)
        self.chapter.currentIndexChanged.connect(lambda _: self.refresh())

    # --- names ----------------------------------------------------------------------------
    def _chapter_label(self, i: int) -> str:
        names = self.names.get("chapters") or []
        return names[i] if i < len(names) else tr("story.chapter_n", n=i + 1)

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._names_for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def done(names: dict[str, Any]) -> None:
            self._loading = False
            if self.ctx.session.opened is not opened:
                self.activated()
                return
            self.names, self._names_for = names, opened
            self._relabel()
            self.refresh()

        def failed(_e: BaseException) -> None:
            self._loading = False
            self._names_for = opened

        if not self.ctx.tasks.run("story.names", lambda: load_story_names(save), done, failed):
            self._loading = False

    def _relabel(self) -> None:
        cur = self.chapter.currentIndex()
        self.chapter.blockSignals(True)
        for i in range(CHAPTERS):
            self.chapter.setItemText(i, self._chapter_label(i))
        self.chapter.setCurrentIndex(cur)
        self.chapter.blockSignals(False)

    def stage_names(self, chapter_idx: int) -> list[str]:
        return (self.names.get("stages") or {}).get(chapter_type(chapter_idx), [])

    # --- to be provided by subclasses ----------------------------------------------------------
    def values(self, ch: int) -> list[int]:
        raise NotImplementedError

    def max_value(self) -> int:
        raise NotImplementedError

    def commit_value(self, ch: int, stage: int, value: int) -> None:
        raise NotImplementedError

    def update_info(self, ch: int) -> str:
        return ""

    # --- shared behaviour ------------------------------------------------------------------------
    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.hint.setVisible(not has)
        self.table.setEnabled(has)
        self.chapter.setEnabled(has)
        if not has:
            self._names_for = None
            self.info.setText("")
            return
        ch = self.chapter.currentIndex()
        names = self.stage_names(ch)
        vals = self.values(ch)
        mx = self.max_value()
        for i, sp in enumerate(self.spins):
            sp.blockSignals(True)
            sp.setRange(0, mx)
            sp.setValue(vals[i])
            sp.blockSignals(False)
            self.table.item(i, 1).setText(names[i] if i < len(names) else "")
        self.info.setText(self.update_info(ch))

    def _commit(self, stage: int, spin: QSpinBox) -> None:
        try:
            self.commit_value(self.chapter.currentIndex(), stage, spin.value())
        except StudioError as e:
            show_error(self, e)
        self.refresh()

    def _do(self, label: str, fn) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n else tr("story.nochange",
                                                                        action=label))
        self.refresh()


class StagesPage(_ChapterTablePage):
    key = "stages"

    def __init__(self, ctx: AppContext) -> None:
        self.value_header = tr("story.col.clear")
        super().__init__(ctx)
        self.prereq = QCheckBox(tr("story.prereq"))
        self.prereq.setChecked(True)
        self.progress_spin = QSpinBox()
        self.progress_spin.setRange(0, STAGES)
        btn_clear = QPushButton(tr("story.btn.clear_chapter"))
        btn_prog = QPushButton(tr("story.btn.set_progress"))
        btn_reset = QPushButton(tr("story.btn.reset"))
        btn_tut = QPushButton(tr("story.btn.tutorial"))
        for w in (self.prereq, btn_clear, self.progress_spin, btn_prog, btn_reset, btn_tut):
            self.extra_bar.addWidget(w)
        btn_clear.clicked.connect(self._clear_chapter)
        btn_prog.clicked.connect(lambda: self._do(
            tr("story.btn.set_progress"), lambda: ctx.story.set_progress(
                self.chapter.currentIndex(), self.progress_spin.value())))
        btn_reset.clicked.connect(self._reset)
        btn_tut.clicked.connect(lambda: self._do(
            tr("story.btn.tutorial"), ctx.story.clear_tutorial))
        self.buttons = {"clear": btn_clear, "progress": btn_prog, "reset": btn_reset,
                        "tutorial": btn_tut}
        # --- category switch: story (this table) or any map group (events, gauntlets, ...) ---
        self.category = QComboBox()
        self.category.addItem(tr("map.group.story"), None)
        for g in GROUPS:
            self.category.addItem(tr(f"map.group.{g.key}"), g.key)
        self.root.insertWidget(1, self.category)
        self.map_widget = MapGroupWidget(ctx)
        self.map_widget.setVisible(False)
        self.root.insertWidget(self.root.indexOf(self.table) + 1, self.map_widget, 1)
        self._story_widgets = [self.chapter, self.info, self.table, self.prereq,
                               self.progress_spin, *self.buttons.values()]
        for key in ("enigma", "aku", "outbreak", "itf", "scores"):
            self.category.addItem(tr(f"special.group.{key}"), key)
        self.specials: dict[str, Any] = {
            "enigma": EnigmaWidget(ctx), "aku": AkuWidget(ctx),
            "outbreak": OutbreakWidget(ctx, lambda ch: self.stage_names(ch)),
            "itf": ItfWidget(ctx, lambda ch: self.stage_names(ch)),
            "scores": ScoresWidget(ctx),
        }
        for w in self.specials.values():
            w.setVisible(False)
            self.root.insertWidget(self.root.indexOf(self.table) + 1, w, 1)
        self.category.currentIndexChanged.connect(lambda _: self._category_changed())

    def _map_mode(self) -> bool:
        return self.category.currentData() in BY_KEY

    def _special(self) -> Any:
        return self.specials.get(self.category.currentData())

    def _category_changed(self) -> None:
        mm, sp = self._map_mode(), self._special()
        story = not mm and sp is None
        for w in self._story_widgets:
            w.setVisible(story)
        self.map_widget.setVisible(mm)
        for w in self.specials.values():
            w.setVisible(w is sp)
        if mm:
            self.hint.setVisible(False)
            self.map_widget.set_group(BY_KEY[self.category.currentData()])
        elif sp is not None:
            self.hint.setVisible(False)
            sp.activated()
            sp.refresh()
        else:
            self.refresh()

    def activated(self) -> None:
        if self._map_mode():
            self.map_widget.activated()
        elif self._special() is not None:
            super().activated()          # story names (outbreak stage labels)
            self._special().activated()
        else:
            super().activated()

    def values(self, ch: int) -> list[int]:
        return self.ctx.story.clear_times(ch)

    def max_value(self) -> int:
        return self.ctx.story.max_clear_count()

    def commit_value(self, ch: int, stage: int, value: int) -> None:
        self.ctx.story.set_stage_clear(ch, stage, value)

    def update_info(self, ch: int) -> str:
        return tr("story.progress_info", p=self.ctx.story.progress(ch), total=STAGES)

    def refresh(self) -> None:
        if self._map_mode():
            self.map_widget.refresh()
            return
        if self._special() is not None:
            self._special().refresh()
            return
        super().refresh()
        has = self.ctx.session.has_save
        for b in self.buttons.values():
            b.setEnabled(has)
        self.progress_spin.setEnabled(has)

    def _clear_chapter(self) -> None:
        ch = self.chapter.currentIndex()
        self._do(tr("story.btn.clear_chapter"),
                 lambda: self.ctx.story.clear_chapters([ch], self.prereq.isChecked()))

    def _reset(self) -> None:
        if confirm(self, tr("story.confirm_reset")):
            self._do(tr("story.btn.reset"),
                     lambda: self.ctx.story.reset_chapter(self.chapter.currentIndex()))


class TreasuresPage(_ChapterTablePage):
    key = "treasures"

    def __init__(self, ctx: AppContext) -> None:
        self.value_header = tr("story.col.treasure")
        super().__init__(ctx)
        self.level_btns: list[QPushButton] = []
        for lv in (0, 1, 2, 3):
            b = QPushButton(tr("story.btn.all_level", n=lv))
            b.clicked.connect(lambda _=False, v=lv: self._do(
                tr("story.btn.all_level", n=v),
                lambda: ctx.story.set_treasure([self.chapter.currentIndex()], None, v)))
            self.extra_bar.addWidget(b)
            self.level_btns.append(b)
        self.all_chapters = QPushButton(tr("story.btn.all_chapters_max"))
        self.all_chapters.clicked.connect(self._all_chapters)
        self.extra_bar.addWidget(self.all_chapters)
        # treasure groups (per chapter type; loaded lazily from game data)
        self.groups: dict[int, list[tuple[str, list[int]]]] = {}
        self._groups_for: object | None = None
        self._groups_loading = False
        grow = QHBoxLayout()
        self.group_box = QComboBox()
        self.group_level = QSpinBox()
        self.group_level.setRange(0, ctx.story.max_treasure())
        self.group_level.setValue(3)
        self.group_apply = QPushButton(tr("story.group.apply"))
        self.group_apply.clicked.connect(self._apply_group)
        grow.addWidget(QLabel(tr("story.group.label")))
        grow.addWidget(self.group_box, 1)
        grow.addWidget(QLabel(tr("story.col.treasure")))
        grow.addWidget(self.group_level)
        grow.addWidget(self.group_apply)
        self.root.insertLayout(self.root.indexOf(self.info), grow)
        self.chapter.currentIndexChanged.connect(lambda _: self._load_groups())

    def values(self, ch: int) -> list[int]:
        return self.ctx.story.treasures(ch)

    def max_value(self) -> int:
        return self.ctx.story.max_treasure()

    def commit_value(self, ch: int, stage: int, value: int) -> None:
        self.ctx.story.set_treasure([ch], [stage], value)

    def update_info(self, ch: int) -> str:
        tt = self.names.get("treasure") or []
        legend = ", ".join(f"{i + 1}={t}" for i, t in enumerate(tt))
        return tr("story.treasure_info", legend=legend or "1, 2, 3")

    def activated(self) -> None:
        super().activated()
        self._load_groups()

    def _group_key(self) -> int:
        if self._groups_for is not self.ctx.session.opened:      # another save -> drop cache
            self._groups_for = self.ctx.session.opened
            self.groups = {}
        return chapter_type(self.chapter.currentIndex())

    def _load_groups(self) -> None:
        s = self.ctx.session
        if not s.has_save:
            return
        key = self._group_key()
        if key in self.groups:
            self._fill_groups()
            return
        if self._groups_loading:
            return
        save, ctype, opened = s.save, key, s.opened
        self._groups_loading = True

        def done(res: dict[str, Any]) -> None:
            if not isValid(self):
                return
            self._groups_loading = False
            if self.ctx.session.opened is not opened:
                return
            self.groups[key] = res["groups"]
            self._fill_groups()

        def failed(_e: BaseException) -> None:
            if not isValid(self):
                return
            self._groups_loading = False
            if self.ctx.session.opened is not opened:
                return
            self.groups[key] = []
            self._fill_groups()

        if not self.ctx.tasks.run("story.groups", lambda: load_treasure_groups(save, ctype),
                                  done, failed):
            self._groups_loading = False
            QTimer.singleShot(300, self._load_groups)

    def _fill_groups(self) -> None:
        groups = self.groups.get(self._group_key(), [])
        self.group_box.clear()
        for i, (name, ids) in enumerate(groups):
            self.group_box.addItem(f"{name or tr('story.group.n', n=i + 1)} ({len(ids)})", ids)
        self.refresh()

    def _apply_group(self) -> None:
        ids = self.group_box.currentData()
        if ids is not None:
            self._do(tr("story.group.apply"), lambda: self.ctx.story.set_treasure_group(
                self.chapter.currentIndex(), ids, self.group_level.value()))

    def refresh(self) -> None:
        super().refresh()
        for b in (*self.level_btns, self.all_chapters):
            b.setEnabled(self.ctx.session.has_save)
        ok = self.ctx.session.has_save and self.group_box.count() > 0
        self.group_box.setEnabled(ok)
        self.group_level.setEnabled(ok)
        self.group_apply.setEnabled(ok)

    def _all_chapters(self) -> None:
        if confirm(self, tr("story.confirm_all_treasure")):
            self._do(tr("story.btn.all_chapters_max"),
                     lambda: self.ctx.story.set_treasure(list(range(CHAPTERS)), None, 3))
