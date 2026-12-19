# SPDX-License-Identifier: GPL-3.0-or-later
"""Objects shared by the main window and pages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from bcsfe_studio.gui.tasks import TaskRunner
from bcsfe_studio.service.convert import ConvertService
from bcsfe_studio.service.core_config import CoreConfigService
from bcsfe_studio.service.features.cats import CatService
from bcsfe_studio.service.features.currency import CurrencyService
from bcsfe_studio.service.features.event_tickets import EventTicketService
from bcsfe_studio.service.features.flags import FlagService
from bcsfe_studio.service.features.gamoto import GamotoService
from bcsfe_studio.service.features.items import BattleItemService, ItemListService
from bcsfe_studio.service.features.maps import MapService
from bcsfe_studio.service.features.misc_data import MiscService
from bcsfe_studio.service.features.orbs import OrbService
from bcsfe_studio.service.features.scores import ScoreService
from bcsfe_studio.service.features.skills import SkillService
from bcsfe_studio.service.features.special_stages import SpecialStageService
from bcsfe_studio.service.features.storage import StorageService
from bcsfe_studio.service.features.story import StoryService
from bcsfe_studio.service.server import ServerService
from bcsfe_studio.service.session import SessionContext
from bcsfe_studio.settings import Settings


@dataclass
class AppContext:
    session: SessionContext
    settings: Settings
    tasks: TaskRunner
    currency: CurrencyService
    flags: FlagService
    cats: CatService
    items: ItemListService
    story: StoryService
    maps: MapService
    special: SpecialStageService
    scores: ScoreService
    gamoto: GamotoService
    misc: MiscService
    battle: BattleItemService
    skills: SkillService
    storage: StorageService
    orbs: OrbService
    core_config: CoreConfigService
    convert: ConvertService
    server: ServerService
    tickets: EventTicketService
    notify: Callable[[str], None]          # status-bar message
    reload_open_save: Callable[[], None]   # re-open the current file (after a restore)
