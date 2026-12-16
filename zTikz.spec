# -*- mode: python ; coding: utf-8 -*-
# Builds a folder (dist/zTikz) holding the program and everything it needs. A folder starts much
# faster than a single .exe, which unpacks itself on every launch. On Windows, installer/build.ps1
# runs this and wraps the folder into a setup program.
import os
import re
import sys

with open(os.path.join(SPECPATH, 'zTikz', '__init__.py'), encoding='utf-8') as f:
    version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)

datas = [
    ('zTikz/resources/*.json', 'zTikz/resources'),
    ('zTikz/resources/*.txt', 'zTikz/resources'),
    ('zTikz/resources/*.tex', 'zTikz/resources'),
    ('zTikz/resources/icons/*', 'zTikz/resources/icons'),
    ('zTikz/resources/snippets_icons/*', 'zTikz/resources/snippets_icons'),
]

# Optional extras of PyMuPDF and PyInstaller hooks that zTikz never uses. They are picked up
# only because a conda base environment happens to contain them.
excludes = ['numpy', 'PIL', 'lxml', 'fontTools', 'brotlicffi', 'tkinter', 'pdf2image']

icon = None
version_info = None
if sys.platform == 'win32':
    from PyInstaller.utils.win32.versioninfo import (
        VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct)
    icon = 'installer/zTikz.ico'
    numbers = tuple(([int(n) for n in re.findall(r'\d+', version)] + [0, 0, 0, 0])[:4])
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable('040904B0', [
                StringStruct('CompanyName', 'Paulo Loma Marconi'),
                StringStruct('FileDescription', 'zTikz'),
                StringStruct('FileVersion', version),
                StringStruct('LegalCopyright', 'Paulo Loma Marconi. GNU GPL v3.'),
                StringStruct('OriginalFilename', 'zTikz.exe'),
                StringStruct('ProductName', 'zTikz'),
                StringStruct('ProductVersion', version),
            ])]),
            VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),
        ])

a = Analysis(
    ['zTikz_run.py'],
    pathex=[],
    datas=datas,
    hiddenimports=['pymupdf', 'antlr4'],
    excludes=excludes,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='zTikz',
    console=False,
    upx=False,              # compressed programs often trigger antivirus false alarms
    argv_emulation=(sys.platform == 'darwin'),
    icon=icon,
    version=version_info,
)
coll = COLLECT(exe, a.binaries, a.datas, name='zTikz', upx=False)

if sys.platform == 'darwin':
    app = BUNDLE(
        coll,
        name='zTikz.app',
        icon=None,
        version=version,
        bundle_identifier='com.paulomarconi.ztikz',
    )
