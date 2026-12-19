# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe_studio.service.changes import ChangeTracker, Composite, SetValue


class Box:
    a = 1
    b = 10


def cmd(box, attr, new):
    return SetValue(f"box.{attr}", attr, lambda: getattr(box, attr),
                    lambda v: setattr(box, attr, v), new)


def test_apply_undo_redo_and_modified():
    t, b = ChangeTracker(), Box()
    assert not t.modified
    t.execute(cmd(b, "a", 5))
    assert b.a == 5 and t.modified and t.can_undo
    t.undo()
    assert b.a == 1 and not t.modified and t.can_redo
    t.redo()
    assert b.a == 5 and t.modified


def test_net_change_detection_returning_to_original_is_not_modified():
    t, b = ChangeTracker(), Box()
    t.execute(cmd(b, "a", 5))
    t.execute(cmd(b, "a", 1))
    assert not t.modified and t.changes() == []


def test_changes_report_original_and_current():
    t, b = ChangeTracker(), Box()
    t.execute(cmd(b, "a", 5))
    t.execute(cmd(b, "a", 7))
    (c,) = t.changes()
    assert (c.original, c.current) == (1, 7)


def test_new_edit_clears_redo_and_composite_is_one_step():
    t, b = ChangeTracker(), Box()
    t.execute(Composite("both", [cmd(b, "a", 2), cmd(b, "b", 20)]))
    assert (b.a, b.b) == (2, 20)
    t.undo()
    assert (b.a, b.b) == (1, 10)
    t.execute(cmd(b, "a", 3))
    assert not t.can_redo


def test_clear_makes_current_state_the_baseline_and_notifies():
    t, b = ChangeTracker(), Box()
    calls = []
    t.subscribe(lambda: calls.append(1))
    t.execute(cmd(b, "a", 5))
    t.clear()
    assert not t.modified and not t.can_undo and len(calls) == 2
