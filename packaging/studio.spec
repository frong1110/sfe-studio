# SPDX-License-Identifier: GPL-3.0-or-later
# PyInstaller spec (onedir). Build: pyinstaller packaging/studio.spec --noconfirm
# -*- mode: python -*-
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules
import sys

SPEC_DIR = Path(SPECPATH)
ROOT = SPEC_DIR.parent
_src = (ROOT / "src" / "bcsfe_studio" / "__init__.py").read_text(encoding="utf-8")
VERSION = re.search(r'__version__\s*=\s*"([^"]+)"', _src).group(1)
_nums = [int(x) for x in re.findall(r"\d+", VERSION)[:4]]
_nums += [0] * (4 - len(_nums))
version_info = None
if sys.platform == "win32":      # the version resource only exists on Windows (needs pefile)
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
    )

    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=tuple(_nums), prodvers=tuple(_nums)),
        kids=[
            StringFileInfo([StringTable("041204b0", [   # Korean, Unicode
                StringStruct("FileDescription", "BCSFE Studio"),
                StringStruct("ProductName", "BCSFE Studio"),
                StringStruct("ProductVersion", VERSION),
                StringStruct("FileVersion", VERSION),
                StringStruct("OriginalFilename", "BCSFEStudio.exe"),
                StringStruct("LegalCopyright", "GPL-3.0-or-later. Based on BCSFE-Python by fieryhenry."),
            ])]),
            VarFileInfo([VarStruct("Translation", [0x0412, 1200])]),
        ],
    )

datas = collect_data_files("bcsfe") + collect_data_files("bcsfe_studio")
datas += [(str(ROOT / "LICENSE"), "bcsfe_studio/assets")]   # shown in-app (GPL notice)
# bcsfe imports its own subpackages dynamically via package __init__ files
hiddenimports = collect_submodules("bcsfe") + collect_submodules("bcsfe_studio")

a = Analysis(
    ["../src/bcsfe_studio/__main__.py"],
    pathex=["../src"],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter"],  # upstream CLI file dialogs only; GUI uses Qt dialogs
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="BCSFEStudio",
    console=False,  # no terminal window
    icon=str(SPEC_DIR / "icon.ico"),
    version=version_info,
)
coll = COLLECT(exe, a.binaries, a.datas, name="BCSFEStudio")
