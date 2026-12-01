"""Read-only bilingual item catalog; no third-party dependencies or game writes.

Integration::
    catalog = build_catalog(source_roots(game, workshop, user_mods))
    entry = catalog.resolve(entry, media, module='Base')

Build ONCE per scan, reuse for every input/tool/output. Roots accept the existing
(label, media_path, origin) tuples, paths, or dicts with media/origin keys. All
installed roots participate in consensus fallback; this is a catalog of installed
sources, not an assertion that all installed mods are enabled. Family/branch
mod.info id/require fields select declared dependencies ahead of base fallback.

Local precedence: common/media < root/media < selected branch/media. Base is a
fallback; unrelated mods/branches are used only when their values agree. Explicit
full IDs NEVER fall back to a different namespace. Short IDs try the recipe's
module, Base, then a unique installed full ID. No generated Chinese is supplied.
TXT ItemName_ keys may contain spaces, punctuation, and quoted/bracketed keys.
Both exact full-type keys and legacy DisplayName keys (including the game's
space/hyphen-to-underscore normalization) are supported.

resolve returns a COPY with alternatives and aggregate display fields. Each
alternative has id/nameZh/nameEn/nameSource/resolvedId. nameSource is game/mod,
display-name, missing, or ambiguous, with ';missing:zh/en' when only a language
is missing. Missing language names are empty; id retains the original input ID.
Quantity prefixes such as 2:Base.IronBarHalf preserve id and return the stripped
resolvedId plus quantityMultiplier (default 1). The caller combines that factor
with entry.count. '*' has nameSource='special', special='wildcard', empty names,
and an explanatory resolutionNote; it is excluded from missing-name reports.
missing_report() returns context records for requested incomplete items; callers
may serialize them. Resolution methods accept version=None, inferred from the
current media branch when omitted. Dependencies select the exact version, then
the nearest older version in the same major, then an unversioned family root;
duplicate installations are reported rather than selected arbitrarily.
source_info(media, version=None) and dependency_issues(media=None, version=None)
return source metadata and declared-dependency diagnostics as JSON-safe copies.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

_LANGS = ('CN', 'ZH', 'CH', 'EN')
_COMMENT = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|/\*.*?\*/|//[^\r\n]*|--[^\r\n]*', re.S)
_BLOCK = re.compile(r'\b(module|item)\s+([\w.-]+)\s*\{|[{}]|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.I)
_DISPLAY = re.compile(r'(?<![\w])DisplayName\s*=\s*("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^,\r\n]+)', re.I)
_PAIR = re.compile(r'''(?m)^[ \t]*(?:\[\s*["'](?P<bracket>[^\r\n]*?)["']\s*\]|["'](?P<quoted>[^\r\n]*?)["']|(?P<bare>[^=\r\n{}]+?))\s*=\s*(?P<value>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')''')


def _unquote(value):
    if len(value) >= 2 and value[0] in '\"\'' and value[-1] == value[0]:
        value = value[1:-1]
        return re.sub(r'\\([\\\"\'nrt])', lambda m: {'n': '\n', 'r': '\r', 't': '\t'}.get(m[1], m[1]), value)
    return value.strip()


def _uncomment(text):
    return _COMMENT.sub(lambda m: m[0] if m[0][0] in '\"\'' else re.sub(r'[^\r\n]', ' ', m[0]), text)


def parse_item_definitions(text):
    """Yield (exact full ID, DisplayName) from nested script module/item blocks."""
    text = _uncomment(text)
    stack = []
    for match in _BLOCK.finditer(text):
        token = match[0]
        if token[0] in '\"\'':
            continue
        if token == '}':
            if stack:
                kind, name, start = stack.pop()
                if kind == 'item':
                    module = next((n for k, n, _ in reversed(stack) if k == 'module'), 'Base')
                    prop = _DISPLAY.search(text, start, match.start())
                    yield (name if '.' in name else module + '.' + name,
                           _unquote(prop[1].strip()) if prop else '')
        elif token == '{':
            stack.append(('', '', match.end()))
        else:
            stack.append((match[1].lower(), match[2], match.end()))


def parse_item_translations(text, suffix='.txt'):
    """Parse JSON ItemName maps or legacy TXT assignments without executing Lua."""
    if suffix.lower() == '.json':
        obj = json.loads(text.lstrip('\ufeff'))
        if not isinstance(obj, dict):
            return {}
        pairs = obj.items()
    else:
        pairs = ((m['bracket'] or m['quoted'] or m['bare'], _unquote(m['value']))
                 for m in _PAIR.finditer(_uncomment(text)))
    result = defaultdict(set)
    for key, value in pairs:
        if not isinstance(value, str) or not value.strip():
            continue
        key = str(key).strip()
        if key.startswith('ItemName_'):
            key = key[len('ItemName_'):]
        result[key].add(value.strip())
    return dict(result)


def _key(path):
    return str(Path(path).absolute()).replace('\\', '/').casefold()


def _family(media, origin):
    if origin == 'base':
        return media.parent
    parent = media.parent
    return parent.parent if re.fullmatch(r'\d+(?:\.\d+)*|common', parent.name, re.I) else parent


def _read(path):
    raw = path.read_bytes()
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        # Legacy Chinese translation files commonly use GB18030.
        return raw.decode('gb18030', errors='replace')


def _merge(layers):
    result = {}
    for layer in layers:
        for key, values in layer.items():
            result.setdefault(key, {}).update(values)
    return result


def _consensus(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else None


class ItemCatalog:
    """Immutable source data plus a small on-demand resolution/report cache."""

    def __init__(self, roots, read_text=None, simplify=None):
        self._read = read_text or _read
        self._simplify = simplify or (lambda text: text)
        self._roots = {}
        self._layers = {}
        self._scopes = {}
        self._scope_cache = {}
        self._metadata = {}
        self._mod_ids = defaultdict(set)
        self._dependency_cache = {}
        self._global_defs = defaultdict(set)
        self._global_trans = defaultdict(lambda: defaultdict(set))
        self._short = defaultdict(set)
        self._cache = {}
        self._missing = {}
        self.records = []
        self.errors = []
        self.stats = {'mediaRoots': 0, 'scriptFiles': 0, 'translationFiles': 0}
        for root in roots:
            if isinstance(root, dict):
                media, origin = Path(root.get('media', root.get('path', ''))), root.get('origin', 'mod')
            elif isinstance(root, (str, Path)):
                media, origin = Path(root), 'mod'
            else:
                _, media, origin = root
                media = Path(media)
            self._roots[_key(media)] = (media, origin)
        self.stats['mediaRoots'] = len(self._roots)
        for media, origin in list(self._roots.values()):
            family = _family(media, origin)
            candidates = [media] if origin == 'base' else [family / 'common' / 'media', family / 'media', media]
            layers = list(dict.fromkeys(_key(p) for p in candidates))
            for path in candidates:
                key = _key(path)
                if key not in self._layers:
                    self._layers[key] = self._load(path)
            self._scopes[_key(media)] = layers
        for key, (media, origin) in self._roots.items():
            family = _family(media, origin)
            info = {}
            info_paths = []
            if origin != 'base':
                for path in dict.fromkeys([family / 'mod.info', media.parent / 'mod.info']):
                    if path.is_file():
                        info_paths.append(str(path))
                        for line in self._load_text(path, 'mod-info').splitlines():
                            if '=' in line and not line.lstrip().startswith(('#', '//')):
                                field, value = line.split('=', 1)
                                info[field.strip().lower()] = value.strip()
            branch = media.parent.name if media.parent != family else ''
            version = branch if re.fullmatch(r'\d+(?:\.\d+)*', branch) else None
            self._metadata[key] = {
                'media': str(media), 'family': str(family), 'origin': origin,
                'modId': info.get('id') or None,
                'requires': list(dict.fromkeys(value.strip() for value in re.split(r'[,;]', info.get('require', '')) if value.strip())),
                'version': version, 'branch': branch, 'modInfo': info_paths,
            }
            if info.get('id'):
                self._mod_ids[info['id']].add(key)
        self._base = [key for key, (_, origin) in self._roots.items() if origin == 'base']
        # Global definitions are effective per branch, not arbitrary last-file wins.
        for key in self._roots:
            defs, _ = self._scope(key)
            for item_id, values in defs.items():
                self._global_defs[item_id].update(values)
                self._short[item_id.rsplit('.', 1)[-1]].add(item_id)
        for key in self._roots:
            _, trans = self._scope(key)
            for alias, langs in trans.items():
                for lang, values in langs.items():
                    self._global_trans[alias][lang].update(values)
        self.stats['items'] = len(self._global_defs)

    def _load(self, media):
        defs = defaultdict(set)
        trans = defaultdict(lambda: defaultdict(set))
        scripts = media / 'scripts'
        if scripts.is_dir():
            for path in sorted(scripts.rglob('*.txt'), key=lambda p: str(p).casefold()):
                text = self._load_text(path, 'script')
                if 'item' not in text.lower():
                    continue
                for item_id, display in parse_item_definitions(text):
                    defs[item_id].add(display)
        translate = media / 'lua' / 'shared' / 'Translate'
        if translate.is_dir():
            # Do not walk all languages, textures, models, or unrelated Lua trees.
            for folder in translate.iterdir():
                lang = folder.name.upper()
                if lang not in _LANGS or not folder.is_dir():
                    continue
                for path in sorted(folder.rglob('*'), key=lambda p: str(p).casefold()):
                    if not path.is_file() or 'itemname' not in path.name.casefold() or path.suffix.lower() not in {'.json', '.txt'}:
                        continue
                    text = self._load_text(path, 'translation')
                    try:
                        for alias, values in parse_item_translations(text, path.suffix).items():
                            trans[alias][lang].update(values)
                    except ValueError as exc:
                        self.errors.append({'path': str(path), 'error': str(exc)})
        return dict(defs), dict(trans)

    def _load_text(self, path, kind):
        try:
            text = self._read(path)
            if kind in ('script', 'translation'):
                self.stats['scriptFiles' if kind == 'script' else 'translationFiles'] += 1
            self.records.append({'path': str(path), 'type': kind,
                                 'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                                 'hashKind': 'decoded-text-utf8'})
            return text
        except (OSError, UnicodeError) as exc:
            self.errors.append({'path': str(path), 'error': str(exc)})
            return ''

    def _scope(self, key):
        if key not in self._scope_cache:
            layers = [self._layers[p] for p in self._scopes.get(key, [])]
            defs = {}
            for layer, _ in layers:
                defs.update(layer)
            self._scope_cache[key] = (defs, _merge(trans for _, trans in layers))
        return self._scope_cache[key]

    def _dependency_order(self, scope, version=None):
        current = self._metadata.get(scope, {})
        version = str(version) if version is not None else current.get('version')
        cache_key = (scope, version)
        if cache_key in self._dependency_cache:
            return self._dependency_cache[cache_key]
        order, issues, visited = [], [], set()

        def visit(key, trail):
            visited.add(key)
            for required in self._metadata.get(key, {}).get('requires', []):
                candidates = sorted(self._mod_ids.get(required, ()))
                # Choose the requested branch, or an unversioned family only.
                # Never choose between multiple installations of the same mod ID.
                exact = [candidate for candidate in candidates if version and self._metadata[candidate]['version'] == version]
                neutral = [candidate for candidate in candidates if not self._metadata[candidate]['version'] and self._metadata[candidate]['branch'] != 'common']
                compatible = []
                if version and re.fullmatch(r'\d+(?:\.\d+)*', version):
                    requested = tuple(map(int, version.split('.')))
                    ranked = []
                    for candidate in candidates:
                        branch_version = self._metadata[candidate]['version']
                        if branch_version:
                            parts = tuple(map(int, branch_version.split('.')))
                            if parts[0] == requested[0] and parts <= requested:
                                ranked.append((parts, candidate))
                    if ranked:
                        nearest = max(parts for parts, _ in ranked)
                        compatible = [candidate for parts, candidate in ranked if parts == nearest]
                selected = exact or compatible or neutral
                if len(selected) != 1:
                    issues.append({'kind': 'ambiguous' if len(selected) > 1 else 'incompatible-version' if candidates else 'missing',
                                   'modId': required, 'requiredBy': self._metadata[key].get('modId'),
                                   'media': self._metadata[key]['media'], 'version': version,
                                   'candidates': [self._metadata[candidate]['media'] for candidate in candidates]})
                    continue
                dependency = selected[0]
                if dependency in trail:
                    issues.append({'kind': 'cycle', 'modId': required, 'media': self._metadata[key]['media'], 'version': version, 'candidates': []})
                elif dependency not in visited:
                    order.append(dependency)
                    visit(dependency, trail | {dependency})
        if scope in self._metadata:
            visit(scope, {scope})
        result = (order, issues)
        self._dependency_cache[cache_key] = result
        return result

    def source_info(self, media, version=None):
        """Source identity, declared requirements, and selected dependency media roots."""
        scope = _key(media)
        order, issues = self._dependency_order(scope, version)
        # JSON copying keeps callers from mutating cached metadata and diagnostics.
        return json.loads(json.dumps({**self._metadata.get(scope, {'media': str(media)}),
                                     'selectedVersion': str(version) if version is not None else self._metadata.get(scope, {}).get('version'),
                                     'dependencyMedia': [self._metadata[key]['media'] for key in order],
                                     'dependencyIssues': issues}))

    def dependency_issues(self, media=None, version=None):
        """Return missing, incompatible, ambiguous, or cyclic declared dependencies."""
        scopes = [_key(media)] if media is not None else list(self._metadata)
        return json.loads(json.dumps([issue for scope in scopes for issue in self._dependency_order(scope, version)[1]]))

    def _lookup_order(self, scope, version=None):
        dependencies, _ = self._dependency_order(scope, version)
        return list(dict.fromkeys(([scope] if scope else []) + dependencies + self._base))

    def _definition(self, item_id, scope, version=None):
        for key in self._lookup_order(scope, version):
            defs, _ = self._scope(key)
            if item_id in defs:
                return defs[item_id]
        return self._global_defs.get(item_id)

    def _translation(self, aliases, lang, scope, version=None):
        # Full ID is preferred across all sources before legacy DisplayName aliases.
        for alias in aliases:
            for key in self._lookup_order(scope, version):
                _, trans = self._scope(key)
                values = trans.get(alias, {}).get(lang)
                if values:
                    return _consensus(values), len(values) > 1
            values = self._global_trans.get(alias, {}).get(lang)
            if values:
                return _consensus(values), len(values) > 1
        return None, False

    def resolve_id(self, item_id, media=None, module='Base', version=None):
        original = str(item_id).strip()
        special_names = {
            'Recipe.GetItemTypes.SharpKnife': ('锋利刀具', 'Sharp knife'),
            'Recipe.GetItemTypes.DullKnife': ('钝刀', 'Dull knife'),
            'Recipe.GetItemTypes.Screwdriver': ('螺丝刀', 'Screwdriver'),
            'Recipe.GetItemTypes.Scissors': ('剪刀', 'Scissors'),
            'Recipe.GetItemTypes.Saw': ('锯子', 'Saw'),
            'Recipe.GetItemTypes.Hammer': ('锤子', 'Hammer'),
            'Recipe.GetItemTypes.WeldingMask': ('焊接面罩', 'Welding mask'),
            'Recipe.GetItemTypes.SewingNeedle': ('缝衣针', 'Sewing needle'),
            'Recipe.GetItemTypes.CanOpener': ('开罐器', 'Can opener'),
        }
        special_key = original.strip('[]')
        if special_key in special_names:
            zh, en = special_names[special_key]
            return {'id': original, 'nameZh': zh, 'nameEn': en, 'nameSource': 'definition-inference', 'resolvedId': None, 'special': 'recipe-type', 'resolutionNote': 'Runtime item type set; exact item depends on game conditions.', 'quantityMultiplier': 1}
        scope = _key(media) if media is not None else None
        cache_key = (original, scope, module, str(version) if version is not None else None)
        if cache_key in self._cache:
            return dict(self._cache[cache_key])
        quantity = re.fullmatch(r'(\d+(?:\.\d+)?)\s*:\s*(.+)', original)
        lookup = quantity[2].strip() if quantity else original
        multiplier = float(quantity[1]) if quantity else 1
        multiplier = int(multiplier) if multiplier == int(multiplier) else multiplier
        if lookup == '*':
            result = {'id': original, 'nameZh': '', 'nameEn': '',
                      'nameSource': 'special', 'resolvedId': None,
                      'special': 'wildcard',
                      'resolutionNote': 'Wildcard expression; no specific item is named.',
                      'quantityMultiplier': multiplier}
            self._cache[cache_key] = result
            return dict(result)
        resolved = lookup
        if '.' not in lookup:
            for full in dict.fromkeys([module + '.' + lookup, 'Base.' + lookup]):
                if self._definition(full, scope, version) is not None:
                    resolved = full
                    break
            else:
                matches = self._short.get(lookup, set())
                resolved = next(iter(matches)) if len(matches) == 1 else ''
        values = self._definition(resolved, scope, version) if resolved else None
        display = _consensus(values) if values else ''
        ambiguous = bool(values and len(values) > 1) or not resolved
        aliases = [resolved] if resolved else []
        if display:
            aliases.extend(dict.fromkeys([display, display.replace(' ', '_').replace('-', '_')]))
        names = {}
        missing = []
        sources = set()
        for language, langs in (('zh', ('CN', 'ZH', 'CH')), ('en', ('EN',))):
            name = None
            for lang in langs:
                name, conflict = self._translation(aliases, lang, scope, version)
                ambiguous |= conflict
                if name or conflict:
                    break
            if name:
                names[language] = self._simplify(name) if language == 'zh' else name
                sources.add('game/mod')
            elif language == 'en' and display:
                names[language] = display
                sources.add('display-name')
            else:
                names[language] = ''
                missing.append(language)
        source = 'ambiguous' if ambiguous else ('game/mod' if 'game/mod' in sources else 'display-name' if sources else 'missing')
        if missing and source not in ('missing', 'ambiguous'):
            source += ';missing:' + '/'.join(missing)
        result = {'id': original, 'nameZh': names['zh'], 'nameEn': names['en'],
                  'nameSource': source, 'resolvedId': resolved if values is not None or sources else None,
                  'quantityMultiplier': multiplier}
        self._cache[cache_key] = result
        if missing or ambiguous:
            self._missing[cache_key] = {**result, 'media': str(media) if media is not None else None,
                                        'module': module, 'missingLanguages': missing,
                                        'ambiguous': ambiguous,
                                        'displayNames': sorted(values or []),
                                        'candidateIds': sorted(self._short.get(lookup, [])) if '.' not in lookup else [lookup]}
        return dict(result)

    def resolve_alternatives(self, candidates, media=None, module='Base', version=None):
        if isinstance(candidates, str):
            candidates = re.split(r'[;/]', candidates.strip().strip('[]'))
        return [self.resolve_id(value, media, module, version) for value in candidates if str(value).strip()]

    def resolve(self, entry, media=None, module='Base', version=None):
        """Return enriched entry; tag/mapper entries are returned unchanged copies."""
        result = dict(entry)
        if entry.get('kind', 'item') != 'item':
            return result
        alternatives = self.resolve_alternatives(entry.get('candidates') or entry.get('id', ''), media, module, version)
        result['alternatives'] = alternatives
        if alternatives:
            for key in ('nameZh', 'nameEn'):
                result[key] = ' / '.join(item[key] for item in alternatives)
            result['nameSource'] = alternatives[0]['nameSource'] if len(alternatives) == 1 else 'alternatives'
            result['resolvedId'] = alternatives[0]['resolvedId'] if len(alternatives) == 1 else None
        return result

    resolve_entry = resolve

    def missing_report(self):
        return [dict(value) for value in self._missing.values()]


def build_catalog(roots, read_text=None, simplify=None):
    """Build once from installed media roots; callbacks take Path / Chinese str."""
    return ItemCatalog(roots, read_text=read_text, simplify=simplify)


build_item_catalog = build_catalog
