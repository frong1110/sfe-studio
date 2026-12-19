# SPDX-License-Identifier: GPL-3.0-or-later
"""Misc page: Gamatoto / Ototo / Cat Shrine (Phase 4 slice 6). More tabs land here later."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.pages.skills_widget import SpecialSkillsWidget
from bcsfe_studio.gui.pages.storage_widget import StorageWidget
from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.gamoto import GamotoCatalog, load_gamoto_catalog
from bcsfe_studio.service.features.misc_data import (
    load_enemy_info,
    load_medal_names,
    load_missions,
    load_rank_gifts,
    load_scheme_items,
)
from bcsfe_studio.service.features.orbs import load_orb_catalog

I32 = 2**31 - 1


def _spin(mx: int = I32) -> QSpinBox:
    sp = QSpinBox()
    sp.setRange(0, mx)
    sp.setKeyboardTracking(False)
    return sp


class GamotoWidget(QWidget):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.svc = ctx.gamoto
        self.cat = GamotoCatalog()
        self._cat_for: object | None = None
        self._loading = False
        lay = QVBoxLayout(self)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)

        # engineers
        self.engineers = _spin()
        self.btn_eng = QPushButton(tr("gamoto.apply"))
        lay.addWidget(self._group(tr("gamoto.engineers"), [self.engineers, self.btn_eng]))
        self.btn_eng.clicked.connect(lambda: self._do(
            tr("gamoto.engineers"), lambda: self.svc.set_engineers(self.engineers.value(),
                                                                    self.cat)))
        # gamatoto
        self.g_xp, self.g_level = _spin(), _spin()
        self.g_info = QLabel()
        self.btn_gxp = QPushButton(tr("gamoto.apply_xp"))
        self.btn_glv = QPushButton(tr("gamoto.apply_level"))
        lay.addWidget(self._group(tr("gamoto.gamatoto"), [
            QLabel("XP"), self.g_xp, self.btn_gxp, QLabel(tr("gamoto.level")), self.g_level,
            self.btn_glv, self.g_info]))
        self.btn_gxp.clicked.connect(lambda: self._do(
            tr("gamoto.gamatoto"), lambda: self.svc.set_gamatoto_xp(self.g_xp.value())))
        self.btn_glv.clicked.connect(lambda: self._do(
            tr("gamoto.gamatoto"), lambda: self.svc.set_gamatoto_level(self.g_level.value(),
                                                                       self.cat)))
        # shrine
        self.s_xp, self.s_level = _spin(), _spin()
        self.s_info = QLabel()
        self.btn_sxp = QPushButton(tr("gamoto.apply_xp"))
        self.btn_slv = QPushButton(tr("gamoto.apply_level"))
        self.btn_show = QPushButton(tr("gamoto.shrine_appear"))
        self.btn_hide = QPushButton(tr("gamoto.shrine_disappear"))
        lay.addWidget(self._group(tr("gamoto.shrine"), [
            QLabel("XP"), self.s_xp, self.btn_sxp, QLabel(tr("gamoto.level")), self.s_level,
            self.btn_slv, self.btn_show, self.btn_hide, self.s_info]))
        self.btn_sxp.clicked.connect(lambda: self._do(
            tr("gamoto.shrine"), lambda: self.svc.set_shrine_xp(self.s_xp.value(), self.cat)))
        self.btn_slv.clicked.connect(lambda: self._do(
            tr("gamoto.shrine"), lambda: self.svc.set_shrine_level(self.s_level.value(),
                                                                   self.cat)))
        self.btn_show.clicked.connect(lambda: self._do(
            tr("gamoto.shrine_appear"), lambda: self.svc.set_shrine_visible(True)))
        self.btn_hide.clicked.connect(lambda: self._do(
            tr("gamoto.shrine_disappear"), lambda: self.svc.set_shrine_visible(False)))
        # materials
        self.mat_box = QGroupBox(tr("gamoto.materials"))
        self.mat_form = QFormLayout(self.mat_box)
        self.mats: list[QSpinBox] = []
        lay.addWidget(self.mat_box)
        # cannons
        self.cannon = QComboBox()
        self.dev = QComboBox()
        for i, k in enumerate(("none", "foundation", "style", "effect")):
            self.dev.addItem(tr(f"gamoto.dev.{k}"), i)
        self.parts = [_spin(), _spin(), _spin()]
        self.btn_dev = QPushButton(tr("gamoto.apply_dev"))
        self.btn_parts = QPushButton(tr("gamoto.apply_levels"))
        lay.addWidget(self._group(tr("gamoto.cannons"), [
            self.cannon, self.dev, self.btn_dev, *self.parts, self.btn_parts]))
        self.cannon.currentIndexChanged.connect(lambda _: self._fill_cannon())
        self.btn_dev.clicked.connect(lambda: self._do(
            tr("gamoto.cannons"), lambda: self.svc.set_cannon(
                self.cannon.currentData(), self.cat, development=self.dev.currentData())))
        self.btn_parts.clicked.connect(lambda: self._do(
            tr("gamoto.cannons"), lambda: self.svc.set_cannon(
                self.cannon.currentData(), self.cat,
                levels=[p.value() for p in self.parts if p.isEnabled()])))
        lay.addStretch(1)

    @staticmethod
    def _group(title: str, widgets: list[QWidget]) -> QGroupBox:
        box = QGroupBox(title)
        row = QHBoxLayout(box)
        for w in widgets:
            row.addWidget(w)
        row.addStretch(1)
        return box

    # --- actions -------------------------------------------------------------------------
    def _do(self, label: str, fn: Callable[[], int]) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self.refresh()

    def _mat_commit(self, i: int, sp: QSpinBox) -> None:
        self._do(tr("gamoto.materials"), lambda: self.svc.set_materials({i: sp.value()}))

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._cat_for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def finish(cat: GamotoCatalog | None) -> None:
            if not isValid(self):
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._cat_for = opened
            if cat is not None:
                self.cat = cat
            self.refresh()

        if not self.ctx.tasks.run("gamoto.catalog", lambda: load_gamoto_catalog(save),
                                  finish, lambda _e: finish(None)):
            self._loading = False
            QTimer.singleShot(300, self.activated)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.setEnabled(has)
        if not has:
            self.hint.setText(tr("story.no_save"))
            return
        loaded = self._cat_for is self.ctx.session.opened
        self.hint.setText("" if loaded and self.cat.gamatoto_xp_needed else tr("gamoto.hint"))
        self.hint.setVisible(bool(self.hint.text()))
        svc, cat = self.svc, self.cat
        self.engineers.setRange(0, svc.engineers_limit(cat))
        self.engineers.setValue(svc.engineers())
        xp = svc.gamatoto_xp()
        self.g_xp.setValue(xp)
        gl = svc.gamatoto_level(xp, cat)
        self.g_level.setRange(1, max(1, cat.gamatoto_max_level or 1))
        self.g_level.setValue(gl or 1)
        self.g_info.setText(tr("gamoto.cur_level", level=gl) if gl else "")
        for w in (self.g_level, self.btn_glv):
            w.setEnabled(gl is not None)
        sxp = svc.shrine_xp()
        self.s_xp.setValue(sxp)
        sl = svc.shrine_level(sxp, cat)
        self.s_level.setRange(1, max(1, len(cat.shrine_boundaries or [])))
        self.s_level.setValue(sl or 1)
        self.s_info.setText(
            (tr("gamoto.cur_level", level=sl) if sl else "") + " · "
            + tr("gamoto.shrine_visible" if svc.shrine_visible() else "gamoto.shrine_hidden"))
        for w in (self.s_level, self.btn_slv):
            w.setEnabled(sl is not None)
        self._fill_materials()
        self._fill_cannons()

    def _fill_materials(self) -> None:
        vals = self.svc.materials()
        if len(self.mats) != len(vals):
            while self.mat_form.rowCount():
                self.mat_form.removeRow(0)
            self.mats = []
            mx = self.svc._i32("base_materials")
            for i in range(len(vals)):
                sp = _spin(mx)
                sp.editingFinished.connect(lambda i=i, sp=sp: self._mat_commit(i, sp))
                self.mat_form.addRow(self._mat_name(i), sp)
                self.mats.append(sp)
        for i, v in enumerate(vals):
            self.mats[i].setValue(v)
            lab = self.mat_form.itemAt(i, QFormLayout.ItemRole.LabelRole)
            if lab is not None and lab.widget() is not None:
                lab.widget().setText(self._mat_name(i))

    def _mat_name(self, i: int) -> str:
        n = self.cat.material_names
        return n[i] if i < len(n) else f"#{i}"

    def _fill_cannons(self) -> None:
        cannons = self.svc.cannons()
        cur = self.cannon.currentData()
        self.cannon.blockSignals(True)
        self.cannon.clear()
        for cid in cannons:
            self.cannon.addItem(self.cat.cannon_names.get(cid) or f"#{cid}", cid)
        if cur in cannons:
            self.cannon.setCurrentIndex(list(cannons).index(cur))
        self.cannon.blockSignals(False)
        self._fill_cannon()

    def _fill_cannon(self) -> None:
        cid = self.cannon.currentData()
        cannons = self.svc.cannons()
        ok = cid in cannons
        for w in (self.cannon, self.dev, self.btn_dev, self.btn_parts):
            w.setEnabled(ok)
        if not ok:
            for p in self.parts:
                p.setEnabled(False)
            return
        dev, levels = cannons[cid]
        self.dev.setCurrentIndex(self.dev.findData(dev) if dev in range(4) else 0)
        self.dev.setEnabled(cid != 0)
        self.btn_dev.setEnabled(cid != 0)
        names = self.cat.cannon_part_names.get(cid, [])
        for p, sp in enumerate(self.parts):
            has = p < len(levels)
            sp.setEnabled(has)
            sp.setToolTip(names[p] if p < len(names) else tr("gamoto.part", n=p + 1))
            mx = self.cat.cannon_max.get((cid, p), 0)
            sp.setRange(1 if p == 0 else 0, max(mx, 1 if p == 0 else 0))
            if has:
                sp.setValue(levels[p])


class MiscPage(Page):
    key = "misc"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.tabs = QTabWidget()
        self.gamoto = GamotoWidget(ctx)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(self.gamoto)
        self.tabs.addTab(area, tr("gamoto.tab"))
        self.data = MiscDataWidget(ctx)
        area2 = QScrollArea()
        area2.setWidgetResizable(True)
        area2.setWidget(self.data)
        self.tabs.addTab(area2, tr("misc.tab"))
        self.medals = MedalsWidget(ctx)
        self.tabs.addTab(self.medals, tr("misc.medals.tab"))
        self.enemies = EnemyGuideWidget(ctx)
        self.tabs.addTab(self.enemies, tr("misc.enemy.tab"))
        self.rank = RankRewardsWidget(ctx)
        self.tabs.addTab(self.rank, tr("misc.rank.tab"))
        self.missions = MissionsWidget(ctx)
        self.tabs.addTab(self.missions, tr("misc.mission.tab"))
        self.scheme = SchemeItemsWidget(ctx)
        self.tabs.addTab(self.scheme, tr("misc.scheme.tab"))
        self.skills = SpecialSkillsWidget(ctx)
        self.tabs.addTab(self.skills, tr("skills.tab"))
        self.orbs = OrbsWidget(ctx)
        self.tabs.addTab(self.orbs, tr("orbs.tab"))
        self.storage = StorageWidget(ctx)
        self.tabs.addTab(self.storage, tr("storage.tab"))
        self.root.addWidget(self.tabs, 1)

    def refresh(self) -> None:
        self.storage.refresh()
        self.orbs.refresh()
        self.skills.refresh()
        self.scheme.refresh()
        self.gamoto.refresh()
        self.data.refresh()
        self.medals.refresh()
        self.enemies.refresh()
        self.rank.refresh()
        self.missions.refresh()

    def activated(self) -> None:
        self.gamoto.activated()
        self.medals.activated()
        self.enemies.activated()
        self.rank.activated()
        self.missions.activated()
        self.scheme.activated()
        self.skills.activated()
        self.storage.activated()
        self.orbs.activated()



class MiscDataWidget(QWidget):
    """Play time, gacha seeds, one-click unlocks and crash fixes."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.svc = ctx.misc
        lay = QVBoxLayout(self)
        # play time
        self.h, self.m, self.s = _spin(), _spin(59), _spin(59)
        self.btn_time = QPushButton(tr("misc.apply"))
        lay.addWidget(GamotoWidget._group(tr("misc.playtime"), [
            self.h, QLabel(tr("misc.hours")), self.m, QLabel(tr("misc.minutes")),
            self.s, QLabel(tr("misc.seconds")), self.btn_time]))
        self.btn_time.clicked.connect(lambda: self._do(
            tr("misc.playtime"),
            lambda: self.svc.set_playtime(self.h.value(), self.m.value(), self.s.value())))
        # seeds (advanced)
        self.seeds: dict[str, QSpinBox] = {}
        seed_box = QGroupBox(tr("misc.seeds"))
        sl = QVBoxLayout(seed_box)
        warn = QLabel(tr("misc.seeds_warn"))
        warn.setObjectName("muted")
        warn.setWordWrap(True)
        sl.addWidget(warn)
        for name in ("rare_seed", "normal_seed", "event_seed"):
            sp = QSpinBox()
            sp.setRange(-(2**31), 2**31 - 1)      # QSpinBox is 32-bit signed; see _seed_value
            sp.setKeyboardTracking(False)
            btn = QPushButton(tr("misc.apply"))
            row = QHBoxLayout()
            row.addWidget(QLabel(tr(f"misc.{name}")))
            row.addWidget(sp, 1)
            row.addWidget(btn)
            sl.addLayout(row)
            self.seeds[name] = sp
            btn.clicked.connect(lambda _=False, n=name: self._do(
                tr(f"misc.{n}"), lambda: self.svc.set_seed(n, self._seed_value(n))))
        lay.addWidget(seed_box)
        # one-click
        self.btns: dict[str, QPushButton] = {}
        # slots
        self.slots = _spin(127)
        self.btn_slots = QPushButton(tr("misc.apply"))
        lay.addWidget(GamotoWidget._group(tr("misc.slots"), [self.slots, self.btn_slots]))
        self.btn_slots.clicked.connect(lambda: self._do(
            tr("misc.slots"), lambda: self.svc.set_unlocked_slots(self.slots.value())))
        lay.addWidget(self._buttons(tr("misc.unlocks"), [
            ("reset_gambling", self.svc.reset_gambling, "misc.confirm_gambling"),
            ("filibuster", self.svc.allow_filibuster_reclear, None),
            ("equip_menu", self.svc.unlock_equip_menu, None),
            ("restart_pack", self.svc.give_restart_pack, None)]))
        self.gp_id = _spin()
        self.gp_days = _spin(3650)
        self.gp_days.setValue(30)
        self.gp_info = QLabel()
        self.btn_gp = QPushButton(tr("misc.gp.grant"))
        self.btn_gp_off = QPushButton(tr("misc.gp.remove"))
        gp_warn = QLabel(tr("misc.gp.warn"))
        gp_warn.setObjectName("muted")
        gp_warn.setWordWrap(True)
        lay.addWidget(GamotoWidget._group(tr("misc.gp"), [
            QLabel(tr("misc.gp.id")), self.gp_id, QLabel(tr("misc.gp.days")), self.gp_days,
            self.btn_gp, self.btn_gp_off, self.gp_info]))
        lay.addWidget(gp_warn)
        self.btn_gp.clicked.connect(lambda: self._gp_grant())
        self.btn_gp_off.clicked.connect(lambda: self._click(
            "gp_remove", self.svc.remove_gold_pass, "misc.gp.confirm_remove"))
        lay.addWidget(self._buttons(tr("misc.fixes"), [
            ("fix_gamatoto", self.svc.fix_gamatoto, None),
            ("fix_time", self.svc.fix_time, None),
            ("fix_ototo", self.svc.fix_ototo, "misc.confirm_ototo"),
            ("fix_officer", self.svc.fix_officer_pass, "misc.confirm_officer")]))
        lay.addStretch(1)

    @staticmethod
    def _signed(v: int) -> int:
        return v - 2**32 if v >= 2**31 else v

    def _seed_value(self, name: str) -> int:
        return self.seeds[name].value() % 2**32      # signed spin <-> u32 bit pattern

    def _buttons(self, title: str, items: list[tuple[str, Callable[[], int], str | None]]):
        row_w: list[QWidget] = []
        for key, fn, confirm_key in items:
            b = QPushButton(tr(f"misc.btn.{key}"))
            b.setToolTip(tr(f"misc.tip.{key}"))
            b.clicked.connect(lambda _=False, k=key, f=fn, c=confirm_key: self._click(k, f, c))
            self.btns[key] = b
            row_w.append(b)
        return GamotoWidget._group(title, row_w)

    def _gp_grant(self) -> None:
        if not confirm(self, tr("misc.gp.confirm_grant")):
            return
        oid = self.gp_id.value() or None          # 0 -> random id (upstream)
        self._do(tr("misc.gp.grant"), lambda: self.svc.grant_gold_pass(oid, self.gp_days.value()))

    def _click(self, key: str, fn: Callable[[], int], confirm_key: str | None) -> None:
        if confirm_key and not confirm(self, tr(confirm_key)):
            return
        self._do(tr(f"misc.btn.{key}"), fn)

    def _do(self, label: str, fn: Callable[[], int]) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self.refresh()

    def activated(self) -> None:
        pass

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.setEnabled(has)
        if not has:
            return
        h, m, s = self.svc.playtime()
        self.h.setValue(h)
        self.m.setValue(m)
        self.s.setValue(s)
        gid = self.svc.gold_pass_id()
        self.gp_info.setText(tr("misc.gp.none") if gid == -1 else tr("misc.gp.active", id=gid))
        cur, mx = self.svc.slots()
        self.slots.setRange(0, mx)
        self.slots.setValue(cur)
        self.btn_slots.setEnabled(mx > 0)
        for name, sp in self.seeds.items():
            sp.setValue(self._signed(self.svc.seed(name)))


class MedalsWidget(QWidget):
    """Add / remove medals (names from medalname.tsv)."""

    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self.svc = ctx.misc
        self.names: dict[int, tuple[str, str]] = {}
        self._for: object | None = None
        self._loading = False
        lay = QVBoxLayout(self)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("misc.medals.search"))
        self.search.textChanged.connect(lambda _: self._filter())
        lay.addWidget(self.search)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton(tr("misc.medals.add"))
        self.btn_remove = QPushButton(tr("misc.medals.remove"))
        row.addWidget(self.btn_add)
        row.addWidget(self.btn_remove)
        row.addStretch(1)
        lay.addLayout(row)
        self.btn_add.clicked.connect(lambda: self._apply(True))
        self.btn_remove.clicked.connect(lambda: self._apply(False))

    def _checked(self) -> list[int]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def _apply(self, owned: bool) -> None:
        ids = self._checked()
        if not ids:
            return
        label = tr("misc.medals.add" if owned else "misc.medals.remove")
        try:
            n = self.svc.set_medals(ids, owned)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self.refresh()

    def _filter(self) -> None:
        q = self.search.text().strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(q) and q not in it.text().lower())

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def finish(names: dict[int, tuple[str, str]] | None) -> None:
            if not isValid(self):
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._for = opened
            self.names = names or {}
            self.refresh()

        if not self.ctx.tasks.run("misc.medals", lambda: load_medal_names(save), finish,
                                  lambda _e: finish(None)):
            self._loading = False
            QTimer.singleShot(300, self.activated)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.setEnabled(has)
        self.hint.setText("" if self.names or not has else tr("misc.medals.no_names"))
        self.hint.setVisible(bool(self.hint.text()))
        checked = set(self._checked())
        owned = self.svc.medals() if has else set()
        ids = sorted(self.names) if self.names else sorted(owned)
        self.list.clear()
        for i in ids:
            name, req = self.names.get(i, (f"#{i}", ""))
            mark = "✔ " if i in owned else ""
            it = QListWidgetItem(f"{mark}{i}  {name}  {req}".rstrip())
            it.setData(Qt.ItemDataRole.UserRole, i)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if i in checked else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        self._filter()


class _CheckList(QWidget):
    """Searchable checkable list with two action buttons; subclasses fill it."""

    task_key = ""

    def __init__(self, ctx: AppContext, btn_a: str, btn_b: str) -> None:
        super().__init__()
        self.ctx = ctx
        self.svc = ctx.misc
        self.data: Any = None
        self._for: object | None = None
        self._loading = False
        lay = QVBoxLayout(self)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        lay.addWidget(self.hint)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("misc.search"))
        self.search.textChanged.connect(lambda _: self._filter())
        lay.addWidget(self.search)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        self.extra = QHBoxLayout()
        self.btn_a, self.btn_b = QPushButton(btn_a), QPushButton(btn_b)
        self.extra.addWidget(self.btn_a)
        self.extra.addWidget(self.btn_b)
        self.extra.addStretch(1)
        lay.addLayout(self.extra)

    def load(self, save: Any) -> Any:           # blocking, overridden
        raise NotImplementedError

    def entries(self) -> list[tuple[int, str]]:    # (id, text), overridden
        return []

    def checked(self) -> list[int]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def run(self, label: str, fn: Callable[[], int]) -> None:
        try:
            n = fn()
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("story.done", action=label, n=n) if n
                        else tr("story.nochange", action=label))
        self.refresh()

    def _filter(self) -> None:
        q = self.search.text().strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(q) and q not in it.text().lower())

    def activated(self) -> None:
        s = self.ctx.session
        if not s.has_save or self._loading or self._for is s.opened:
            return
        opened, save = s.opened, s.save
        self._loading = True

        def finish(res: Any) -> None:
            if not isValid(self):
                return
            self._loading = False
            if self.ctx.session.opened is not opened:
                return
            self._for, self.data = opened, res
            self.refresh()

        if not self.ctx.tasks.run(self.task_key, lambda: self.load(save), finish,
                                  lambda _e: finish(None)):
            self._loading = False
            QTimer.singleShot(300, self.activated)

    def refresh(self) -> None:
        has = self.ctx.session.has_save
        self.setEnabled(has)
        keep = set(self.checked())
        self.list.clear()
        if has:
            for i, text in self.entries():
                it = QListWidgetItem(text)
                it.setData(Qt.ItemDataRole.UserRole, i)
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if i in keep
                                 else Qt.CheckState.Unchecked)
                self.list.addItem(it)
        self._filter()


class EnemyGuideWidget(_CheckList):
    task_key = "misc.enemies"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, tr("misc.enemy.unlock"), tr("misc.enemy.remove"))
        self.valid_only = QCheckBox(tr("misc.enemy.valid_only"))
        self.valid_only.setChecked(True)
        self.valid_only.toggled.connect(lambda _: self.refresh())
        self.btn_all = QPushButton(tr("misc.enemy.unlock_all"))
        self.extra.insertWidget(2, self.valid_only)
        self.extra.insertWidget(3, self.btn_all)
        self.btn_a.clicked.connect(lambda: self.run(
            tr("misc.enemy.unlock"), lambda: self.svc.set_enemy_guide(self.checked(), True)))
        self.btn_b.clicked.connect(lambda: self.run(
            tr("misc.enemy.remove"), lambda: self.svc.set_enemy_guide(self.checked(), False)))
        self.btn_all.clicked.connect(lambda: self.run(
            tr("misc.enemy.unlock_all"),
            lambda: self.svc.set_enemy_guide([i for i, _ in self.entries()], True)))

    def load(self, save: Any) -> Any:
        return load_enemy_info(save)

    def entries(self) -> list[tuple[int, str]]:
        guide = self.svc.enemy_guide()
        info = self.data or {}
        names, valid = info.get("names"), info.get("valid")
        ids = range(len(guide))
        if self.valid_only.isChecked() and valid:
            ids = [i for i in valid if i < len(guide)]
        out = []
        for i in ids:
            nm = names[i] if names and i < len(names) and names[i] else f"#{i}"
            out.append((i, f"{'✔ ' if guide[i] else ''}{i}  {nm}"))
        return out

    def refresh(self) -> None:
        super().refresh()
        info = self.data or {}
        self.hint.setText("" if info.get("names") else tr("misc.enemy.no_names"))
        self.hint.setVisible(bool(self.hint.text()) and self.ctx.session.has_save)


class RankRewardsWidget(_CheckList):
    task_key = "misc.rank"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, tr("misc.rank.claim"), tr("misc.rank.unclaim"))
        self.btn_fix = QPushButton(tr("misc.rank.fix"))
        self.extra.insertWidget(2, self.btn_fix)
        self.btn_a.clicked.connect(lambda: self.run(
            tr("misc.rank.claim"), lambda: self.svc.set_rank_claimed(self.checked(), True)))
        self.btn_b.clicked.connect(lambda: self.run(
            tr("misc.rank.unclaim"), lambda: self.svc.set_rank_claimed(self.checked(), False)))
        self.btn_fix.clicked.connect(lambda: self.run(
            tr("misc.rank.fix"),
            lambda: self.svc.fix_rank_claimed([(i, t) for i, t, _ in (self.data or [])])))

    def load(self, save: Any) -> Any:
        return load_rank_gifts(save)

    def entries(self) -> list[tuple[int, str]]:
        gifts = self.data or []
        claimed = self.svc.rank_claimed()
        rank = self.svc.user_rank()
        out = []
        for idx, thr, text in gifts:
            if thr > rank or idx >= len(claimed):      # upstream lists only reachable ranks
                continue
            out.append((idx, f"{'✔ ' if claimed[idx] else ''}{tr('misc.rank.row', rank=thr)}"
                             f"  {text}"))
        return out

    def refresh(self) -> None:
        super().refresh()
        has = self.ctx.session.has_save
        self.hint.setText(tr("misc.rank.hint", rank=self.svc.user_rank()) if has else "")
        self.hint.setVisible(has)
        self.btn_fix.setEnabled(bool(self.data))


class MissionsWidget(_CheckList):
    task_key = "misc.missions"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, tr("misc.mission.reward"), tr("misc.mission.claimed"))
        self.btn_c = QPushButton(tr("misc.mission.reset"))
        self.extra.insertWidget(2, self.btn_c)
        for btn, mode in ((self.btn_a, "reward"), (self.btn_b, "claimed"), (self.btn_c, "reset")):
            btn.clicked.connect(lambda _=False, m=mode, b=btn: self.run(
                b.text(), lambda: self.svc.set_missions(self.checked(), m, self._progress())))

    def _progress(self) -> dict[int, int]:
        return {i: n for i, _t, n in (self.data or [])}

    def load(self, save: Any) -> Any:
        return load_missions(save)

    def entries(self) -> list[tuple[int, str]]:
        states = self.svc.mission_states()
        label = {0: "", 2: "🎁 ", 4: "✔ "}
        return [(i, f"{label.get(states.get(i, 0), '')}{i}  {t}")
                for i, t, _n in (self.data or []) if i in states]

    def refresh(self) -> None:
        super().refresh()
        has = self.ctx.session.has_save
        self.hint.setText(tr("misc.mission.hint") if has and not self.data
                          else (tr("misc.mission.legend") if has else ""))
        self.hint.setVisible(bool(self.hint.text()))


class SchemeItemsWidget(_CheckList):
    task_key = "misc.scheme"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, tr("misc.scheme.grant"), tr("misc.scheme.remove"))
        self.btn_a.clicked.connect(lambda: self.run(
            tr("misc.scheme.grant"), lambda: self.svc.set_scheme(self.checked(), True)))
        self.btn_b.clicked.connect(lambda: self.run(
            tr("misc.scheme.remove"), lambda: self.svc.set_scheme(self.checked(), False)))

    def load(self, save: Any) -> Any:
        return load_scheme_items(save)

    def entries(self) -> list[tuple[int, str]]:
        state = self.svc.scheme_state()
        mark = {"pending": "🎁 ", "received": "✔ "}
        return [(i, f"{mark.get(state.get(i, ''), '')}{i}  {t}") for i, t in (self.data or [])]

    def refresh(self) -> None:
        super().refresh()
        has = self.ctx.session.has_save
        self.hint.setText(tr("misc.scheme.hint") if has else "")
        self.hint.setVisible(has)


class OrbsWidget(_CheckList):
    task_key = "misc.orbs"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx, tr("orbs.apply"), tr("orbs.zero"))
        self.count = QSpinBox()
        self.count.setRange(0, 32767)
        self.count.setValue(1)
        self.extra.insertWidget(0, QLabel(tr("orbs.count")))
        self.extra.insertWidget(1, self.count)
        self.btn_a.clicked.connect(lambda: self.run(
            tr("orbs.apply"), lambda: self.svc_orbs.set_counts(self.checked(), self.count.value())))
        self.btn_b.clicked.connect(lambda: self.run(
            tr("orbs.zero"), lambda: self.svc_orbs.set_counts(self.checked(), 0)))

    @property
    def svc_orbs(self) -> Any:
        return self.ctx.orbs

    def load(self, save: Any) -> Any:
        return load_orb_catalog(save)

    def entries(self) -> list[tuple[int, str]]:
        counts = self.svc_orbs.counts()
        shown = {o.id for o in (self.data.orbs if self.data else [])}
        rows = [(o.id, f"[{counts.get(o.id, 0)}]  {o.text}") for o in
                (self.data.orbs if self.data else [])]
        rows += [(i, f"[{n}]  ???  #{i}") for i, n in sorted(counts.items()) if i not in shown]
        return rows

    def refresh(self) -> None:
        super().refresh()
        has = self.ctx.session.has_save
        if has:
            self.count.setMaximum(self.svc_orbs.max_count())
        self.hint.setText(tr("orbs.hint") if has else "")
        self.hint.setVisible(has)
