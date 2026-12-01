"""Build and archive the Windows x64 folder distribution in an isolated venv."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app_paths import APP_VERSION, write_json
from build_manual import render


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True, encoding='utf-8').strip()


def build():
    if os.name != 'nt' or struct.calcsize('P') != 8:
        raise RuntimeError('Build with a 64-bit Windows Python environment')
    if metadata.version('pyinstaller') != '6.16.0':
        raise RuntimeError('Install packaging/requirements-build.txt first')
    render()
    build_dir = ROOT / 'build/windows-package'
    build_dir.mkdir(parents=True, exist_ok=True)
    sources = sorted(ROOT.glob('*.py'))
    resources = [ROOT / 'assets/recipe_mascot.ico', ROOT / 'docs/操作手册.html', ROOT / 'docs/操作手册.md', ROOT / 'LICENSE', ROOT / 'THIRD_PARTY_NOTICES.md']
    resources += [ROOT / 'data/translations' / name for name in ('recipes_zh_cn.json', 'items_zh_cn.json', 'recovered_ids_zh_cn.json', 'translation_risks.json')]
    manifest = {
        'appVersion': APP_VERSION, 'target': 'Windows-x64', 'builtAt': datetime.now(timezone.utc).isoformat(),
        'python': platform.python_version(), 'pyinstaller': metadata.version('pyinstaller'),
        'sourceCommit': git('rev-parse', 'HEAD'), 'workingTreeDirty': bool(git('status', '--porcelain')),
        'sourceSelection': 'game root; discover same-library workshop and current-user mods; optional extra folders',
        'sources': {path.name: sha256(path) for path in sources},
        'resources': {path.relative_to(ROOT).as_posix(): sha256(path) for path in resources},
        'buildDependencies': {dist.metadata['Name']: dist.version for dist in metadata.distributions()},
    }
    write_json(build_dir / 'build-info.json', manifest)
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--distpath', str(build_dir / 'output'), '--workpath', str(build_dir / 'work'),
               str(ROOT / 'packaging/windows.spec')]
    log_path = ROOT / 'logs/build-windows.log'
    log_path.parent.mkdir(exist_ok=True)
    with log_path.open('w', encoding='utf-8') as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError('PyInstaller failed; read ' + str(log_path))
    stem = f'僵毁信息查询-{APP_VERSION}-Windows-x64'
    if (ROOT / 'dist' / stem).exists():
        stem += '-' + datetime.now().strftime('%Y%m%d-%H%M%S')
    release = ROOT / 'dist' / stem
    shutil.copytree(build_dir / 'output/僵毁信息查询', release)
    for name in ('操作手册.html', '操作手册.md'):
        shutil.copy2(ROOT / 'docs' / name, release / name)
    shutil.copy2(ROOT / 'LICENSE', release / 'LICENSE')
    shutil.copy2(ROOT / 'THIRD_PARTY_NOTICES.md', release / 'THIRD_PARTY_NOTICES.md')
    shutil.copy2(build_dir / 'build-info.json', release / 'build-info.json')
    (release / '开始使用.txt').write_text(
        '僵毁信息查询 ' + APP_VERSION + '\n\n'
        '1. 完整解压本程序包。\n2. 双击“僵毁信息查询.exe”。\n'
        '3. 选择游戏目录，保持默认的自动查找 MOD 设置。\n4. 点击“保存并自动扫描”，完成后即可查询。\n\n'
        '无需安装 Python。请保留 _internal 文件夹，详细步骤见“操作手册.html”。\n'
        '自动读取同一 Steam 库的创意工坊和当前用户本地 MOD；其他位置可选填，不遍历各个磁盘。\n'
        '配置与数据保存在 %LOCALAPPDATA%\\ZomboidInfoQuery。\n', encoding='utf-8-sig')
    licenses = release / 'licenses'
    licenses.mkdir()
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.is_file():
        raise RuntimeError('Python license not found')
    shutil.copy2(python_license, licenses / 'Python-LICENSE.txt')
    for name in ('tcl8.6', 'tk8.6'):
        source = Path(sys.base_prefix) / 'tcl' / name / 'license.terms'
        if source.is_file():
            shutil.copy2(source, licenses / (name + '-license.terms'))
    dist = metadata.distribution('pyinstaller')
    for file in dist.files or ():
        if 'license' in str(file).casefold() and str(file).endswith(('.txt', '.rst')):
            source = Path(dist.locate_file(file))
            if source.is_file():shutil.copy2(source, licenses / ('PyInstaller-' + source.name))
    files = sorted(path for path in release.rglob('*') if path.is_file())
    forbidden = {'recipes.json', 'crops.json', 'query.sqlite3', 'settings.json', 'scan_state.json', 'farming_state.json', 'agents.md', 'projectzomboid.jar'}
    assert not any(path.name.casefold() in forbidden for path in files), 'Machine-specific data in release'
    checksums = release / 'SHA256SUMS.txt'
    checksums.write_text(''.join(sha256(path) + '  ' + path.relative_to(release).as_posix() + '\n' for path in files), encoding='utf-8')
    archive_path = release.with_name(release.name + '.zip')
    with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(release.rglob('*')):
            if path.is_file():archive.write(path, Path(release.name) / path.relative_to(release))
    zip_hash = sha256(archive_path)
    checksum_path = release.with_name(release.name + '.zip.sha256')
    checksum_path.write_text(zip_hash + '  ' + archive_path.name + '\n', encoding='utf-8')
    result = {'appVersion': manifest['appVersion'], 'release': str(release), 'zip': str(archive_path), 'zipSha256': zip_hash,
              'checksumFile': str(checksum_path), 'zipBytes': archive_path.stat().st_size,
              'unpackedBytes': sum(path.stat().st_size for path in release.rglob('*') if path.is_file()),
              'fileCount': sum(1 for path in release.rglob('*') if path.is_file()),
              'sourceCommit': manifest['sourceCommit'], 'workingTreeDirty': manifest['workingTreeDirty'],
              'buildCommand': command, 'log': str(log_path)}
    write_json(ROOT / 'metadata/windows-build.json', result)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return result


if __name__ == '__main__':
    build()
