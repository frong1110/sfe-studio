# SPDX-License-Identifier: GPL-3.0-or-later
# PyInstaller spec (onedir). Build: pyinstaller packaging/studio.spec --noconfirm
# -*- mode: python -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("bcsfe") + collect_data_files("bcsfe_studio")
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
    # icon="packaging/icon.ico",  # TODO Phase 6: app icon
)
coll = COLLECT(exe, a.binaries, a.datas, name="BCSFEStudio")
