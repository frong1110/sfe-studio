# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.theme.tokens import SPACE
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr

KEY_CURRENCIES = ("catfood", "xp", "normal_tickets", "rare_tickets", "np")


def _change_name(key: str) -> str:
    """Field key -> readable name. Cat fields look like `cat.<id>.<field>[.<n>]`."""
    parts = key.split(".")
    if parts[0] == "cat" and len(parts) >= 3 and parts[1].isdigit():
        return tr(f"change.cat.{parts[2]}", id=parts[1])
    if parts[0] == "story" and len(parts) >= 3 and parts[1].isdigit():
        what = parts[3] if len(parts) > 3 else parts[2]
        return tr(f"change.story.{what}", ch=int(parts[1]) + 1, stage=(int(parts[2]) + 1
                  if parts[2].isdigit() else 0))
    if parts[0] == "map" and len(parts) >= 3:
        nums = ",".join(x for x in parts[2:] if x.isdigit())
        return f"{tr('map.group.' + parts[1])} [{nums}] {parts[-1] if not parts[-1].isdigit() else ''}".strip()
    if parts[0] == "misc" and len(parts) >= 2:
        return tr("misc.group." + parts[1])
    if parts[0] == "gamoto":
        return tr("gamoto." + {"gamatoto": "gamatoto", "shrine": "shrine", "cannon": "cannons",
                               "material": "materials", "engineers": "engineers"}.get(parts[1], "tab"))
    if parts[0] == "scores":
        return tr(f"scores.op.{parts[1]}")
    if parts[0] == "special" and len(parts) >= 2:
        nums = ",".join(x for x in parts[2:] if x.isdigit())
        return f"{tr('special.group.' + parts[1].replace('current', 'outbreak'))} [{nums}]"
    if parts[0] == "story":
        return tr(f"change.story.{parts[1]}")
    if parts[0] == "items" and len(parts) == 3:
        return f"{tr('items.' + parts[1])} #{parts[2]}"
    return tr(key)


def _fmt(v) -> str:
    if isinstance(v, bool):
        return tr("value.on") if v else tr("value.off")
    return f"{v:,}" if isinstance(v, int) else str(v)


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)  # detach now so no ghost is painted
            w.deleteLater()
        elif item.layout():
            _clear(item.layout())


class DashboardPage(Page):
    key = "dashboard"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.empty = Card()
        msg = QLabel(tr("page.dashboard.empty"))
        msg.setObjectName("muted")
        self.empty.body.addWidget(msg)
        self.root.addWidget(self.empty)

        self.grid_host = QWidget()
        self.grid_host.setObjectName("page")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(SPACE["md"])
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)
        self.grid.setRowStretch(3, 1)
        self.root.addWidget(self.grid_host)
        self.finish()
        self.refresh()

    @staticmethod
    def _line(card: Card, text: str, muted: bool = False) -> None:
        label = QLabel(text)
        label.setWordWrap(True)
        if muted:
            label.setObjectName("muted")
        card.body.addWidget(label)

    def refresh(self) -> None:
        s = self.ctx.session
        has = s.has_save
        self.empty.setVisible(not has)
        self.grid_host.setVisible(has)
        _clear(self.grid)
        if not has:
            return
        save = s.save

        c = Card(tr("dashboard.region"))
        self._line(c, tr("topbar.region", cc=str(save.cc).upper(), version=save.game_version.to_string()))
        c2 = Card(tr("dashboard.file"))
        self._line(c2, str(s.path) if s.path else "-", muted=True)
        self.grid.addWidget(c, 0, 0)
        self.grid.addWidget(c2, 0, 1)

        cur = Card(tr("dashboard.currency"))
        for k in KEY_CURRENCIES:
            self._line(cur, f"{tr('currency.' + k)}: {self.ctx.currency.get(k):,}")
        cats = Card(tr("dashboard.cats"))
        all_cats = save.cats.cats
        owned = len(save.cats.get_unlocked_cats())
        self._line(cats, tr("dashboard.cats_value", owned=owned, total=len(all_cats)))
        self._line(cats, tr("dashboard.stage_progress"), muted=True)
        self.grid.addWidget(cur, 1, 0)
        self.grid.addWidget(cats, 1, 1)

        ch = Card(tr("dashboard.changes"))
        changes = s.tracker.changes()
        if not changes:
            self._line(ch, tr("dashboard.no_changes"), muted=True)
        for fc in changes[:8]:
            self._line(ch, tr("dashboard.change_line", name=_change_name(fc.key),
                              original=_fmt(fc.original), current=_fmt(fc.current)))
        if len(changes) > 8:
            self._line(ch, tr("dashboard.more_changes", n=len(changes) - 8), muted=True)
        bk = Card(tr("dashboard.backups"))
        backups = s.backups.list()[:4]
        if not backups:
            self._line(bk, tr("dashboard.no_backups"), muted=True)
        for b in backups:
            self._line(bk, f"{b.time:%Y-%m-%d %H:%M:%S}  {tr('backup.kind.' + b.label)}", muted=True)
        self.grid.addWidget(ch, 2, 0)
        self.grid.addWidget(bk, 2, 1)
