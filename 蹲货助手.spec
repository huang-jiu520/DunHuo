# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import ssl

# This runtime extends SSLContext with a local distrust list next to ssl.py.
ssl_policy = Path(ssl.__file__).with_name('codex-rejected-cas.pem')
ssl_data = [(str(ssl_policy), '.')] if ssl_policy.is_file() else []


a = Analysis(
    ['app.py'],
    pathex=['.packages'],
    binaries=[],
    datas=ssl_data,
    hiddenimports=['win32timezone'],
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
    [],
    exclude_binaries=True,
    name='蹲货助手',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['bag.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='蹲货助手',
)
