"""Discover common MOD locations from a chosen game root; never search disks."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path

from app_paths import APP_VERSION, scanner_fingerprint, write_json


@dataclass(frozen=True)
class SourceSettings:
    game: str = ''
    mod_paths: tuple[str, ...] = ()
    auto_mods: bool = True

    def document(self):
        value = {'schemaVersion': 1, 'game': self.game, 'modPaths': list(self.mod_paths)}
        # Keep legacy manual settings and their cache signatures unchanged.
        if self.auto_mods:
            value['autoMods'] = True
        return value

    def signature(self):
        encoded = json.dumps(self.document(), sort_keys=True, ensure_ascii=True).encode('utf-8')
        return hashlib.sha256(encoded).hexdigest()


def load_settings(path):
    path = Path(path)
    if not path.exists():
        return SourceSettings()
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(value, dict) or value.get('schemaVersion') != 1:
            raise ValueError('不支持的设置格式')
        game, mods = value.get('game', ''), value.get('modPaths', [])
        auto_mods = value.get('autoMods', False)
        if (not isinstance(game, str) or not isinstance(mods, list)
                or not all(isinstance(p, str) and p.strip() for p in mods)
                or not isinstance(auto_mods, bool)):
            raise ValueError('目录设置格式有误')
        return SourceSettings(game, tuple(mods), auto_mods)
    except (OSError, ValueError) as error:
        raise ValueError('无法读取路径设置，请重新选择并保存。' + str(error)) from error


def _path(value):
    if not value.strip():
        raise ValueError('请选择文件夹')
    return Path(os.path.expandvars(value.strip())).expanduser().resolve()


def validate_settings(settings):
    if not settings.game.strip():
        raise ValueError('请先在“游戏与 MOD 设置”中选择 ProjectZomboid 游戏文件夹。')
    game = _path(settings.game)
    if not (game / 'media' / 'scripts').is_dir():
        raise ValueError('游戏目录无效：应选择内部含 media/scripts 的 ProjectZomboid 文件夹。\n' + str(game))
    normalized, seen = [], set()
    for value in settings.mod_paths:
        folder = _path(value)
        if not folder.is_dir():
            raise ValueError('MOD 文件夹不存在或无法访问，请恢复路径或在设置中移除：\n' + str(folder))
        if folder == game or folder == game / 'media':
            raise ValueError('游戏本体会单独读取，请不要把游戏目录再添加为 MOD 目录。')
        key = os.path.normcase(str(folder))
        if key not in seen:
            seen.add(key)
            normalized.append(str(folder))
    return SourceSettings(str(game), tuple(normalized), settings.auto_mods)


def discover_mod_paths(game):
    """Check only the selected Steam library and the current user's MOD folder."""
    if not str(game).strip():
        return ()
    game = _path(str(game))
    candidates = []
    common, steamapps = game.parent, game.parent.parent
    if common.name.casefold() == 'common' and steamapps.name.casefold() == 'steamapps':
        candidates.append(steamapps / 'workshop' / 'content' / '108600')
    candidates.append(Path.home() / 'Zomboid' / 'mods')
    return _unique_folders(folder for folder in candidates if folder.is_dir())


def _unique_folders(folders):
    result, seen = [], set()
    for folder in folders:
        resolved = str(Path(folder).resolve())
        key = os.path.normcase(resolved)
        if key not in seen:
            seen.add(key)
            result.append(resolved)
    return tuple(result)


def resolved_mod_paths(settings):
    automatic = discover_mod_paths(settings.game) if settings.auto_mods else ()
    return _unique_folders((*automatic, *settings.mod_paths))


def save_settings(path, settings):
    settings = validate_settings(settings)
    write_json(path, settings.document())
    return settings


def _stamps(data):
    try:
        value = json.loads((Path(data) / 'source_stamps.json').read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def pending_kinds(settings, data):
    stamps = _stamps(data)
    return tuple(kind for kind in ('recipes', 'crops')
                 if stamps.get(kind) != settings.signature() or not (Path(data) / (kind + '.json')).is_file())


def scan_dataset(kind, settings, paths, store, *, mod_paths=None):
    """Validate before writes; each scan updates only its own query section."""
    settings = validate_settings(settings)
    data = paths.data
    game = Path(settings.game)
    if mod_paths is None:
        mod_paths = resolved_mod_paths(settings)
    if kind == 'recipes':
        from recipe_index import scan
        result = scan(game, (), (), data, data / 'recipes.json', data / 'scan_state.json', mod_paths=mod_paths)
        count = result['recipeCount']
    elif kind == 'crops':
        from farming_index import scan
        result = scan(game, (), (), data, mod_paths=mod_paths)
        count = result['stats']['crops']
    else:
        raise ValueError('Unknown query section: ' + str(kind))
    store.refresh(kind, data / (kind + '.json'))
    stamps = _stamps(data)
    stamps[kind] = settings.signature()
    write_json(data / 'source_stamps.json', stamps)
    from datetime import datetime, timezone
    write_json(data / (kind + '_run.json'), {
        'appVersion': APP_VERSION, 'completedAt': datetime.now(timezone.utc).isoformat(),
        'scannerSha256': scanner_fingerprint('recipe_index.py' if kind == 'recipes' else 'farming_index.py'),
        'parameters': settings.document(), 'resolvedModPaths': list(mod_paths),
        'sourceSignature': settings.signature(),
        'count': count, 'errors': result.get('errors', []),
    })
    logging.info('Scan finished: kind=%s count=%s errors=%s', kind, count, len(result.get('errors', [])))
    return result
