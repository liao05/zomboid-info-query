"""Locations shared by source runs and the frozen Windows distribution."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

APP_VERSION = '1.0.4'


def resource_root():
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))


def write_json(path, value, *, indent=2):
    """Publish a complete UTF-8 document; a failed write keeps the old file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=indent)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def scanner_fingerprint(name):
    source = resource_root() / name
    if source.is_file():
        return hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        manifest = json.loads((resource_root() / 'build-info.json').read_text(encoding='utf-8'))
        return manifest['sources'][name]
    except (OSError, ValueError, KeyError):
        return None


@dataclass(frozen=True)
class RuntimePaths:
    home: Path
    resources: Path

    @classmethod
    def current(cls, source_root=None):
        if getattr(sys, 'frozen', False):
            base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local'))
            home = base / 'ZomboidInfoQuery'
        else:
            home = Path(source_root) if source_root else resource_root()
        return cls(home.resolve(), resource_root())

    @property
    def data(self):
        return self.home / 'data'

    @property
    def logs(self):
        return self.home / 'logs'

    @property
    def settings(self):
        return self.home / 'settings.json'

    def ensure(self):
        self.data.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(parents=True, exist_ok=True)
        return self
