# SPDX-License-Identifier: GPL-3.0-or-later
"""One-time initialisation of bcsfe.core for GUI use, without modifying upstream.

* points core at Studio's data dir (paths.core_dir)
* copies upstream's packaged `files/` (locales, themes) into it, like upstream's migrate()
* installs the interactive guard: terminal input raises, terminal output goes to logging
"""

from __future__ import annotations

import logging
from importlib import resources
from typing import Any

from bcsfe_studio import paths
from bcsfe_studio.service.errors import InteractiveCallError

log = logging.getLogger("bcsfe.upstream")

# Names we patch in upstream. tests/contract verifies they still exist.
GUARDED_COLOR_FUNCS = ("color_input", "color_input_key", "color_print", "color_print_key")

_initialised = False


def _no_input(name: str):
    def guard(*_a: Any, **_k: Any) -> str:
        raise InteractiveCallError(name)

    guard.__name__ = f"guarded_{name}"
    return guard


def _log_print(*args: Any, **kwargs: Any) -> None:
    # color_print(text, end) / color_print_key(key, end, escape, **fmt): keep only a readable trace
    if args:
        log.info("upstream output: %s", args[0])


def install_guard() -> None:
    from bcsfe.cli import color

    color.color_input = _no_input("color_input")  # type: ignore[assignment]
    color.color_input_key = _no_input("color_input_key")  # type: ignore[assignment]
    color.color_print = _log_print  # type: ignore[assignment]
    color.color_print_key = _log_print  # type: ignore[assignment]


def init_core() -> None:
    """Idempotent. Never imports bcsfe.__main__ (it runs the CLI at import time)."""
    global _initialised
    if _initialised:
        return
    import bcsfe
    from bcsfe import core

    data = paths.core_dir()
    core.set_data_dir_path(core.Path(str(data)))
    core.set_config_path(core.Path(str(data / "config.yaml")))
    core.set_log_path(core.Path(str(paths.logs_dir() / "bcsfe-core.log")))

    marker = data / "version.txt"
    if not marker.exists() or marker.read_text(encoding="utf-8").strip() != bcsfe.__version__:
        base = resources.files("bcsfe").joinpath("files")
        bcsfe.copy_to_data_dir(base, base)
        marker.write_text(bcsfe.__version__, encoding="utf-8")

    core.core_data.init_data()
    install_guard()
    _initialised = True
    log.info("bcsfe core %s initialised at %s", bcsfe.__version__, data)
