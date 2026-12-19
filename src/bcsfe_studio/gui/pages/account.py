# SPDX-License-Identifier: GPL-3.0-or-later
"""Account / server page (Phase 4, slice 21; ROADMAP D1). Everything that talks to the official
servers is behind an explicit opt-in (see `service/server.py`)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from bcsfe_studio.gui.context import AppContext
from bcsfe_studio.gui.dialogs import confirm, show_error
from bcsfe_studio.gui.pages.base import Page
from bcsfe_studio.gui.widgets.card import Card
from bcsfe_studio.i18n import tr
from bcsfe_studio.service import server as srv
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.event_tickets import TicketRow, load_event_tickets


class AccountPage(Page):
    key = "account"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.gate = ctx.server.gate
        self.rows: list[TicketRow] = []
        self.ticket_spins: dict[int, QSpinBox] = {}
        self._revealed = False

        # --- opt-in card -------------------------------------------------------------------
        self.status_card = Card(tr("account.title"))
        warn = QLabel(tr("account.warning"))
        warn.setWordWrap(True)
        warn.setObjectName("muted")
        self.status_card.body.addWidget(warn)
        self.state_label = QLabel()
        self.status_card.body.addWidget(self.state_label)
        bar = QHBoxLayout()
        self.btn_enable = QPushButton(tr("account.enable"))
        self.btn_disable = QPushButton(tr("account.disable"))
        self.btn_enable.clicked.connect(self._enable)
        self.btn_disable.clicked.connect(self._disable)
        bar.addWidget(self.btn_enable)
        bar.addWidget(self.btn_disable)
        bar.addStretch(1)
        self.status_card.body.addLayout(bar)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(self.root.spacing())
        bl.addWidget(self.status_card)

        # --- actions -------------------------------------------------------------------------
        self.btn_upload = self._action_card(bl, "upload", self._upload)
        self.btn_account = self._action_card(bl, "newaccount", self._new_account)
        self.btn_items = self._action_card(bl, "items", self._upload_items)

        # --- receive a save by transfer code --------------------------------------------------------
        self.recv_card = Card(tr("account.receive.title"))
        rt = QLabel(tr("account.receive.text"))
        rt.setWordWrap(True)
        rt.setObjectName("muted")
        self.recv_card.body.addWidget(rt)
        rform = QFormLayout()
        self.recv_code = QLineEdit()
        self.recv_pin = QLineEdit()
        self.recv_pin.setEchoMode(QLineEdit.EchoMode.Password)
        self.recv_region = QComboBox()
        from bcsfe_studio.service.convert import regions
        for cc in regions():
            self.recv_region.addItem(cc.upper(), cc)
        self.recv_version = QLineEdit("16.0.0")
        rform.addRow(tr("account.receive.code"), self.recv_code)
        rform.addRow(tr("account.receive.pin"), self.recv_pin)
        rform.addRow(tr("account.receive.region"), self.recv_region)
        rform.addRow(tr("account.receive.version"), self.recv_version)
        self.recv_card.body.addLayout(rform)
        self.btn_receive = QPushButton(tr("account.receive.button"))
        self.btn_receive.clicked.connect(self._receive)
        self.recv_card.body.addWidget(self.btn_receive)
        bl.addWidget(self.recv_card)

        # --- event tickets ---
        self.ticket_card = Card(tr("account.tickets.title"))
        hint = QLabel(tr("account.tickets.hint"))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        self.ticket_card.body.addWidget(hint)
        self.btn_tickets = QPushButton(tr("account.tickets.load"))
        self.btn_tickets.clicked.connect(self._load_tickets)
        self.ticket_card.body.addWidget(self.btn_tickets)
        self.ticket_form = QFormLayout()
        self.ticket_card.body.addLayout(self.ticket_form)
        self.btn_tickets_apply = QPushButton(tr("account.tickets.apply"))
        self.btn_tickets_apply.clicked.connect(self._apply_tickets)
        self.btn_tickets_apply.setVisible(False)
        self.ticket_card.body.addWidget(self.btn_tickets_apply)
        bl.addWidget(self.ticket_card)

        # --- account fields (local edit) ----------------------------------------------------------
        self.fields_card = Card(tr("account.fields.title"))
        fl = QLabel(tr("account.fields.warning"))
        fl.setWordWrap(True)
        fl.setObjectName("muted")
        self.fields_card.body.addWidget(fl)
        self.field_edits: dict[str, QLineEdit] = {}
        form = QFormLayout()
        for name in ("inquiry_code", "password_refresh_token"):
            e = QLineEdit()
            e.setReadOnly(True)
            self.field_edits[name] = e
            form.addRow(tr(f"account.fields.{name}"), e)
        self.fields_card.body.addLayout(form)
        frow = QHBoxLayout()
        self.btn_reveal = QPushButton(tr("account.fields.reveal"))
        self.btn_edit_fields = QPushButton(tr("account.fields.edit"))
        self.btn_save_fields = QPushButton(tr("account.fields.apply"))
        self.btn_save_fields.setEnabled(False)
        self.btn_reveal.clicked.connect(self._toggle_reveal)
        self.btn_edit_fields.clicked.connect(self._start_edit)
        self.btn_save_fields.clicked.connect(self._apply_fields)
        for w in (self.btn_reveal, self.btn_edit_fields, self.btn_save_fields):
            frow.addWidget(w)
        frow.addStretch(1)
        self.fields_card.body.addLayout(frow)
        bl.addWidget(self.fields_card)
        bl.addStretch(1)

        from PySide6.QtWidgets import QScrollArea
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(body)
        self.root.addWidget(scroll, 1)
        self.refresh()

    def _action_card(self, layout: QVBoxLayout, name: str, slot: Callable[[], None]) -> QPushButton:
        card = Card(tr(f"account.{name}.title"))
        text = QLabel(tr(f"account.{name}.text"))
        text.setWordWrap(True)
        text.setObjectName("muted")
        card.body.addWidget(text)
        btn = QPushButton(tr(f"account.{name}.button"))
        btn.clicked.connect(slot)
        card.body.addWidget(btn)
        layout.addWidget(card)
        return btn

    # --- opt-in ---------------------------------------------------------------------------------
    def _enable(self) -> None:
        if confirm(self, tr("account.consent_text")):
            self.gate.grant()
            self.refresh()

    def _disable(self) -> None:
        self.gate.revoke()
        self.refresh()

    def refresh(self) -> None:
        allowed = self.gate.policy().allowed
        has = self.ctx.session.has_save and not self.ctx.tasks.busy
        self.state_label.setText(tr("account.state_on") if allowed else tr("account.state_off"))
        self.btn_enable.setVisible(not allowed)
        self.btn_disable.setVisible(allowed)
        for b in (self.btn_upload, self.btn_account, self.btn_items, self.btn_tickets,
                  self.btn_receive):
            b.setEnabled(allowed and has)
        self.btn_receive.setEnabled(allowed and not self.ctx.tasks.busy)
        self.btn_tickets_apply.setEnabled(self.ctx.session.has_save and bool(self.rows))
        for b in (self.btn_reveal, self.btn_edit_fields):
            b.setEnabled(self.ctx.session.has_save)
        self._show_fields()

    # --- running server operations --------------------------------------------------------------
    def _run(self, key: str, confirm_key: str, op: Callable[[Any], Any],
             success: Callable[[Any, Any], None]) -> None:
        """UI thread: gate + confirm + deep copy; worker: op(copy); UI thread: success(copy, result)."""
        if not self.ctx.session.has_save or not confirm(self, tr(confirm_key)):
            return
        try:
            work = self.ctx.server.prepare()
        except StudioError as e:
            show_error(self, e)
            self.refresh()
            return
        opened = self.ctx.session.opened
        self.ctx.notify(tr("account.working"))

        def done(result: Any) -> None:
            if not isValid(self):
                return
            if self.ctx.session.opened is not opened:
                return                       # another save was opened meanwhile: drop the result
            self.ctx.notify(tr("account.finished"))
            success(work, result)
            self.refresh()

        def failed(e: BaseException) -> None:
            if isValid(self):
                self.ctx.notify(tr("status.ready"))
                show_error(self, e)

        if not self.ctx.tasks.run(key, lambda: op(work), done, failed):
            self.ctx.notify(tr("status.busy"))

    def _upload(self) -> None:
        def ok(work: Any, res: srv.UploadResult) -> None:
            self.ctx.server.apply(work, "account.op.upload")
            self._show_codes(res)

        self._run("server.upload", "account.upload.confirm", srv.op_upload_save, ok)

    def _show_codes(self, res: srv.UploadResult) -> None:
        box = QMessageBox(QMessageBox.Icon.Information, tr("account.upload.result_title"),
                          tr("account.upload.result", code=res.transfer_code,
                             pin=res.confirmation_code), parent=self)
        copy_btn = box.addButton(tr("account.copy"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if box.clickedButton() is copy_btn:
            QApplication.clipboard().setText(f"{res.transfer_code} {res.confirmation_code}")

    def _new_account(self) -> None:
        def ok(work: Any, _r: Any) -> None:
            self.ctx.server.apply(work, "account.op.newaccount")
            self.ctx.notify(tr("account.newaccount.done"))

        self._run("server.account", "account.newaccount.confirm", srv.op_new_account, ok)

    def _upload_items(self) -> None:
        def ok(work: Any, _r: Any) -> None:
            self.ctx.server.apply(work, "account.op.items")
            self.ctx.notify(tr("account.items.done"))

        self._run("server.items", "account.items.confirm", srv.op_upload_items, ok)

        # --- receive a save by transfer code ------------------------------------------------------------
    def _receive(self) -> None:
        from bcsfe_studio.service import server as srv
        from bcsfe_studio.service.convert import parse_version

        try:
            self.ctx.server.require_download()
            code, pin = srv.clean_transfer_codes(self.recv_code.text(), self.recv_pin.text())
            gv = parse_version(self.recv_version.text())
        except StudioError as e:
            show_error(self, e)
            self.refresh()
            return
        if not confirm(self, tr("account.receive.confirm")):
            return
        cc = self.recv_region.currentData()
        self.ctx.notify(tr("account.working"))

        def done(dl: Any) -> None:
            if not isValid(self):
                return
            self.recv_code.clear()
            self.recv_pin.clear()
            self.ctx.notify(tr("account.receive.done"))
            self._save_received(dl)
            self.refresh()

        def failed(e: BaseException) -> None:
            if isValid(self):
                self.ctx.notify(tr("status.ready"))
                show_error(self, e)

        ok = self.ctx.tasks.run("server.receive",
                                lambda: srv.op_download_save(code, pin, cc, gv), done, failed)
        if not ok:
            self.ctx.notify(tr("status.busy"))

    def _save_received(self, dl: Any) -> None:
        """Ask where to store the received save (never the open one) and offer to open it."""
        path, _ = QFileDialog.getSaveFileName(self, tr("account.receive.save_as"), "SAVE_DATA")
        if not path:
            self.ctx.notify(tr("account.receive.kept"))
            # the data is still in the backup folder; keep it even if the user cancels
            try:
                self.ctx.session.backups.create(dl.data, "transfer", "SAVE_DATA")
            except Exception as e:  # noqa: BLE001
                show_error(self, e)
            return
        try:
            target = self.ctx.server.store_download(dl, path, self.ctx.session.backups)
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("account.receive.saved", name=target.name))
        win = self.window()
        if hasattr(win, "open_path") and confirm(self, tr("account.receive.open")):
            win.open_path(target)


    # --- event tickets ----------------------------------------------------------------------------
    def _load_tickets(self) -> None:
        def op(work: Any) -> list[TicketRow]:
            raw = srv.op_download_event_data(work)
            return load_event_tickets(work, raw)

        def ok(_work: Any, rows: list[TicketRow]) -> None:
            self.rows = rows
            self._build_tickets()
            if not rows:
                self.ctx.notify(tr("account.tickets.none"))

        self._run("server.tickets", "account.tickets.confirm", op, ok)

    def _build_tickets(self) -> None:
        while self.ticket_form.rowCount():
            self.ticket_form.removeRow(0)
        self.ticket_spins.clear()
        svc = self.ctx.tickets
        for r in self.rows:
            cur = svc.amount(r.item_id)
            if cur is None:
                continue
            sp = QSpinBox()
            sp.setRange(0, svc.max_amount())
            sp.setValue(cur)
            sp.setToolTip("\n".join(r.events))
            self.ticket_spins[r.item_id] = sp
            self.ticket_form.addRow(f"{r.name}  ({r.events[0] if r.events else ''})", sp)
        self.btn_tickets_apply.setVisible(bool(self.ticket_spins))

    def _apply_tickets(self) -> None:
        try:
            n = self.ctx.tickets.set_amounts({i: s.value() for i, s in self.ticket_spins.items()})
        except StudioError as e:
            show_error(self, e)
            return
        self.ctx.notify(tr("account.tickets.done", n=n))

    # --- account fields -------------------------------------------------------------------------
    def _show_fields(self) -> None:
        has = self.ctx.session.has_save
        editing = self.btn_save_fields.isEnabled()
        if editing:
            return
        vals = self.ctx.server.account() if has else ("", "")
        for e, v in zip(self.field_edits.values(), vals, strict=True):
            e.setText(v if self._revealed else srv.mask(v))

    def _toggle_reveal(self) -> None:
        self._revealed = not self._revealed
        self.btn_reveal.setText(tr("account.fields.hide" if self._revealed
                                   else "account.fields.reveal"))
        self._show_fields()

    def _start_edit(self) -> None:
        if not self.ctx.session.has_save or not confirm(self, tr("account.fields.confirm")):
            return
        vals = self.ctx.server.account()
        for e, v in zip(self.field_edits.values(), vals, strict=True):
            e.setReadOnly(False)
            e.setText(v)
        self.btn_save_fields.setEnabled(True)

    def _apply_fields(self) -> None:
        try:
            for name, e in self.field_edits.items():
                self.ctx.server.set_account_field(name, e.text())
        except StudioError as ex:
            show_error(self, ex)
            return
        for e in self.field_edits.values():
            e.setReadOnly(True)
        self.btn_save_fields.setEnabled(False)
        self.ctx.notify(tr("account.fields.done"))
        self._show_fields()
