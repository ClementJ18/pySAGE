# -*- mode: python ; coding: utf-8 -*-
# Build the object browser into a single windowed exe:
#   pyinstaller sage_ui/sage-ui.spec
# The result is dist/BfMe Searcher.exe.

import os

# This spec lives in sage_ui/; anchor paths to the repo root so it builds from any cwd.
ROOT = os.path.dirname(SPECPATH)

# The shared theme's glyphs, every one: sage_utils.styles builds the stylesheet from their
# paths, and an image it names that is missing from the bundle is silently not drawn.
SHARED = os.path.join(ROOT, 'sage_utils', 'assets')
THEME_GLYPHS = [
    (os.path.join(SHARED, name), 'assets')
    for name in sorted(os.listdir(SHARED))
    if name.endswith('.svg')
]

a = Analysis(
    [os.path.join(ROOT, 'sage_ui', 'app.py')],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, 'sage_ui', 'icon.ico'), '.'),
        (os.path.join(ROOT, 'sage_utils', 'assets', 'background.png'), 'assets'),  # parchment behind portraits
        (os.path.join(ROOT, 'sage_utils', 'assets', 'active_overlay.png'), 'assets'),  # ability frames
        (os.path.join(ROOT, 'sage_utils', 'assets', 'passive_overlay.png'), 'assets'),
    ] + THEME_GLYPHS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='BfMe Searcher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(ROOT, 'sage_ui', 'icon.ico')],
)
