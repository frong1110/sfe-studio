# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import logging
from enum import Enum

from PySide6.QtWidgets import QMessageBox, QWidget

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.errors import StudioError

log = logging.getLogger(__name__)


def error_text(e: BaseException) -> str:
    if isinstance(e, StudioError):
        text = tr(e.message_key, **e.params)
        return text if text != e.message_key else f"{e.message_key}: {e.detail}"
    return str(e)


def show_error(parent: QWidget | None, e: BaseException) -> None:
    log.error("error shown to user: %r", e, exc_info=not isinstance(e, StudioError))
    box = QMessageBox(QMessageBox.Icon.Critical, tr("dialog.error_title"), error_text(e), parent=parent)
    if isinstance(e, StudioError) and e.detail:
        box.setDetailedText(e.detail)
    box.exec()


def confirm(parent: QWidget | None, text: str, title_key: str = "dialog.warning_title") -> bool:
    box = QMessageBox(QMessageBox.Icon.Warning, tr(title_key), text, parent=parent)
    ok = box.addButton(tr("dialog.continue"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(tr("dialog.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is ok


class UnsavedChoice(Enum):
    SAVE = "save"
    DISCARD = "discard"
    CANCEL = "cancel"


def ask_unsaved(parent: QWidget | None) -> UnsavedChoice:
    box = QMessageBox(QMessageBox.Icon.Warning, tr("topbar.unsaved_title"),
                      tr("dialog.unsaved_text"), parent=parent)
    save = box.addButton(tr("dialog.save"), QMessageBox.ButtonRole.AcceptRole)
    discard = box.addButton(tr("dialog.discard"), QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(tr("dialog.cancel"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    if clicked is save:
        return UnsavedChoice.SAVE
    if clicked is discard:
        return UnsavedChoice.DISCARD
    return UnsavedChoice.CANCEL


class RecoveryChoice(Enum):
    EXPORT = "export"
    KEEP = "keep"
    DELETE = "delete"


def ask_recovery(parent: QWidget | None, original: str, when: str) -> RecoveryChoice:
    box = QMessageBox(QMessageBox.Icon.Question, tr("recovery.title"),
                      tr("recovery.text", name=original or "SAVE_DATA", time=when), parent=parent)
    export = box.addButton(tr("recovery.export"), QMessageBox.ButtonRole.AcceptRole)
    keep = box.addButton(tr("recovery.keep"), QMessageBox.ButtonRole.ActionRole)
    delete = box.addButton(tr("recovery.delete"), QMessageBox.ButtonRole.DestructiveRole)
    box.setDefaultButton(keep)
    box.exec()
    clicked = box.clickedButton()
    if clicked is export:
        return RecoveryChoice.EXPORT
    if clicked is delete:
        return RecoveryChoice.DELETE
    return RecoveryChoice.KEEP        # closing the dialog keeps the data (backup list)
