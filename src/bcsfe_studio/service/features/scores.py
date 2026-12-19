# SPDX-License-Identifier: GPL-3.0-or-later
"""Challenge battle and Dojo (냥코도) scores (upstream `challenge.py:74`, `dojo.py:358`).

Upstream `edit_score` for the challenge also sets `shown_popup` and clears stage (0,0,0) of the
challenge chapters; Studio reproduces those fields as tracked edits. The dojo score lives on
`dojo.chapters.get_stage(0, 0).score`.
"""

from __future__ import annotations

from typing import Any

from bcsfe_studio.i18n import tr
from bcsfe_studio.service.changes import Composite
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.cats import _attr, _Plan
from bcsfe_studio.service.session import SessionContext

I32_MAX = 2**31 - 1


class ScoreService:
    def __init__(self, session: SessionContext) -> None:
        self.session = session

    def _check(self, v: int) -> int:
        if v < 0 or v > I32_MAX:
            raise StudioError("error.value.range", str(v), min=0, max=I32_MAX)
        return v

    def _run(self, label: str, plan: _Plan) -> int:
        cmds = plan.commands()
        if cmds:
            self.session.tracker.execute(Composite(tr(f"scores.op.{label}"), cmds))
        return len(cmds)

    def challenge_score(self) -> int:
        sc = self.session.save.challenge.scores
        return int(sc[0]) if sc else 0

    def dojo_score(self) -> int:
        return int(self.session.save.dojo.chapters.get_stage(0, 0).score)

    def set_challenge_score(self, value: int) -> int:
        v = self._check(value)
        ch: Any = self.session.save.challenge
        plan = _Plan()
        plan.set("scores.challenge", lambda: list(ch.scores),
                 lambda x: setattr(ch, "scores", list(x)), [v] + list(ch.scores[1:]))
        plan.set("scores.challenge.popup", *_attr(ch, "shown_popup"), True)
        # upstream also runs chapters.clear_stage(0, 0, 0, False) -> these three fields
        groups = ch.chapters.chapters
        if groups and groups[0].chapters and groups[0].chapters[0].stages:
            c0 = groups[0].chapters[0]
            plan.set("scores.challenge.progress", *_attr(c0, "clear_progress"),
                     max(c0.clear_progress, 1))
            plan.set("scores.challenge.unlock", *_attr(c0, "chapter_unlock_state"), 3)
            plan.set("scores.challenge.clear", *_attr(c0.stages[0], "clear_times"), 0)
        return self._run("challenge", plan)

    def set_dojo_score(self, value: int) -> int:
        v = self._check(value)
        st = self.session.save.dojo.chapters.get_stage(0, 0)
        plan = _Plan()
        plan.set("scores.dojo", *_attr(st, "score"), v)
        return self._run("dojo", plan)
