# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH).parent
TRANSLATIONS = ('recipes_zh_cn.json', 'items_zh_cn.json', 'recovered_ids_zh_cn.json', 'translation_risks.json')
datas = [(str(ROOT / 'data/translations' / name), 'data/translations') for name in TRANSLATIONS]
datas += [
    (str(ROOT / 'assets/recipe_mascot.ico'), 'assets'),
    (str(ROOT / 'docs/操作手册.html'), 'docs'),
    (str(ROOT / 'build/windows-package/build-info.json'), '.'),
    (str(ROOT / 'LICENSE'), '.'),
    (str(ROOT / 'THIRD_PARTY_NOTICES.md'), '.'),
]
a = Analysis([str(ROOT / 'desktop_entry.py')], pathex=[str(ROOT)], binaries=[], datas=datas,
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[],
             noarchive=False, optimize=0)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='僵毁信息查询',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=False,
          icon=str(ROOT / 'assets/recipe_mascot.ico'),
          version=str(ROOT / 'packaging/version_info.txt'))
collect = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='僵毁信息查询')
