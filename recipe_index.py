from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from recipe_parser import parse_recipes
from app_paths import resource_root, write_json

LANGS = {"EN": "EN", "CH": "CH", "ZH": "ZH", "CN": "CN"}


def _hash(path):
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def _read(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _mod_info(folder):
    values = {}
    for line in _read(folder / "mod.info").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip().lower()] = value.strip()
    return values.get("name") or values.get("id") or folder.name


def _folders(value):
    if value is None:
        return []
    if isinstance(value, (str, os.PathLike)):
        return [Path(value)]
    return [Path(folder) for folder in value]


def source_roots(game, workshop=(), user_mods=(), *, mod_paths=()):
    game = Path(game)
    roots = [("原版", game / "media", "base")]
    seen = {os.path.normcase(str((game / 'media').resolve()))}
    sources = [(p, 'user') for p in _folders(user_mods)]
    sources += [(p, 'workshop') for p in _folders(workshop)]
    sources += [(p, 'custom') for p in _folders(mod_paths)]
    for base, origin in sources:
        if not base.is_dir():
            continue
        # Traverse only the folders explicitly supplied by the caller.
        for current, dirs, _files in os.walk(base):
            dirs.sort(key=str.casefold)
            here = Path(current)
            media = here if here.name.casefold() == 'media' else next(
                (here / name for name in dirs if name.casefold() == 'media'), None)
            if media is None:
                continue
            dirs[:] = [] if media == here else [d for d in dirs if d.casefold() != 'media']
            key = os.path.normcase(str(media.resolve()))
            if key in seen:
                continue
            seen.add(key)
            mod_folder = media.parent
            if re.fullmatch(r'\d+(?:\.\d+)*|common', mod_folder.name, re.I):
                mod_folder = mod_folder.parent
            label = 'MOD · ' + _mod_info(mod_folder)
            workshop_folder = next((p for p in media.parents if p.name.isdigit() and p.parent.name == '108600'), None)
            if workshop_folder is not None:
                label = 'MOD · ' + workshop_folder.name + ' / ' + _mod_info(mod_folder)
            if media.parent != mod_folder:
                label += ' / ' + media.parent.name
            roots.append((label, media, 'workshop' if workshop_folder is not None else origin))
    return roots


def _language(path):
    for part in reversed(path.parts):
        key = part.upper()
        if key in LANGS:
            return LANGS[key]
    return None


def _translation_files(media):
    root = media / "lua" / "shared" / "Translate"
    if not root.is_dir():
        return []
    return sorted((p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in {".json", ".txt"} and _language(p)), key=lambda p: str(p).casefold())


def _load_translations(files):
    recipe_names = {}
    item_names = {}
    metadata = []
    for path in files:
        lang = _language(path)
        digest = _hash(path)
        text = _read(path)
        try:
            if path.suffix.lower() == ".json":
                obj = json.loads(text)
                if not isinstance(obj, dict):
                    continue
            else:
                pairs = re.findall(r'(?m)^\s*(?:Recipe_)?([A-Za-z0-9_.-]+)\s*=\s*[\"\']([^\"\']*)[\"\']', text)
                obj = {key: value for key, value in pairs}
                for key, value in re.findall(r'(?m)^\s*Recipe\.([A-Za-z0-9_.-]+)\s*=\s*[\"\']([^\"\']*)[\"\']', text):
                    obj[key] = value
        except (ValueError, OSError):
            continue
        low = path.name.casefold()
        target = item_names if "itemname" in low else recipe_names if "recipe" in low else None
        if target is not None:
            for key, value in obj.items():
                if isinstance(value, str):
                    target.setdefault(str(key), {})[lang] = value
                    normalized = str(key)
                    for prefix in ("Recipe_", "Recipe."):
                        if normalized.startswith(prefix):
                            normalized = normalized[len(prefix):]
                            break
                    target.setdefault(normalized, {})[lang] = value
        metadata.append({"path": str(path), "sha256": digest, "size": path.stat().st_size, "type": "translation", "language": lang})
    return recipe_names, item_names, metadata


def _file_record(path, kind):
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {"path": str(path), "sha256": _hash(path), "size": size, "type": kind}


def _to_simplified(text):
    if not text or os.name != "nt":
        return text
    source = text
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = kernel.LCMapStringEx
    convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_int,
                        ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t]
    convert.restype = ctypes.c_int
    output = ctypes.create_unicode_buffer(max(2, len(source) * 3))
    size = convert("zh-CN", 0x02000000, source, len(source), output, len(output), None, None, 0)
    return output.value if size else text


def _preferred_names(values):
    values = values or {}
    chinese = values.get("CN") or values.get("ZH") or values.get("CH") or ""
    if chinese:
        chinese = _to_simplified(chinese)
    return {"zh": chinese, "en": values.get("EN", "")}


def _localized(name, table):
    keys = [name, "Recipe_" + name, "Recipe." + name]
    normalized = name.replace(" ", "")
    if normalized != name:
        keys.extend([normalized, "Recipe_" + normalized, "Recipe." + normalized])
    for key in keys:
        if key in table:
            return table[key]
    return {}


def _item_localized(entry, table):
    candidates = entry.get("candidates") or [entry.get("id", "")]
    for item in candidates:
        short = item.rsplit(".", 1)[-1]
        for key in ("ItemName_" + short, "ItemName_" + item, short, item):
            if key in table:
                return table[key]
    return {}


def _recipe_key(recipe):
    return "|".join((recipe.get("source", ""), recipe.get("file", ""), recipe.get("id", "")))


def _load_supplemental_translations(path):
    if not path.is_file():
        return {"translations": {}, "recovered_ids": {}}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(value, dict) and "translations" in value:
            return {"translations": value.get("translations", {}), "recovered_ids": value.get("recovered_ids", {})}
        return {"translations": value if isinstance(value, dict) else {}, "recovered_ids": {}}
    except (OSError, ValueError):
        return {"translations": {}, "recovered_ids": {}}


def _inherited_translation_files(media, origin):
    """Only inherit within the same MOD root; branch files override common."""
    if origin == "base":
        return _translation_files(media)
    parent = media.parent
    mod_root = parent.parent if re.fullmatch(r"\d+(?:\.\d+)*|common", parent.name, re.I) else parent
    candidates = [mod_root / "common" / "media", mod_root / "media", media]
    files = []
    seen = set()
    for candidate in candidates:
        for path in _translation_files(candidate):
            if path not in seen:
                files.append(path)
                seen.add(path)
    return files


def scan(game, workshop, user_mods, data_dir, index_path, state_path, *, mod_paths=()):
    recipes = []
    records = []
    errors = []
    base_tags, base_stations = {}, {}
    translation_root = resource_root() / "data" / "translations"
    supplemental = _load_supplemental_translations(translation_root / "recipes_zh_cn.json")
    recovered_ids = _load_supplemental_translations(translation_root / "recovered_ids_zh_cn.json")["translations"]
    from item_resolver import build_catalog
    from item_supplements import load_item_supplements, apply_item_supplement
    roots = source_roots(game, workshop, user_mods, mod_paths=mod_paths)
    item_catalog = build_catalog(roots, simplify=_to_simplified)
    item_supplements = load_item_supplements(resource_root())
    item_name_issues = []
    from recipe_context import context_for, classify
    for source, media, _origin in roots:
        recipe_context = context_for(media, _origin)
        recipe_context.update(item_catalog.source_info(media))
        trans_files = _inherited_translation_files(media, _origin)
        recipe_names, item_names, trans_records = _load_translations(trans_files)
        records.extend(trans_records)
        from recipe_enrichment import build_item_tags, build_workstations, attach_recipe_requirements
        tag_members = build_item_tags(media, item_names)
        workstations = build_workstations(media)
        if _origin == "base":
            base_tags, base_stations = tag_members, workstations
        else:
            tag_members = {key: {**base_tags.get(key, {}), **tag_members.get(key, {})} for key in base_tags.keys() | tag_members.keys()}
            workstations = {key: {**base_stations.get(key, {}), **workstations.get(key, {})} for key in base_stations.keys() | workstations.keys()}
        scripts = media / "scripts"
        if not scripts.is_dir():
            continue
        for path in sorted(scripts.rglob("*.txt"), key=lambda p: str(p).casefold()):
            if not path.is_file():
                continue
            record = _file_record(path, "script")
            records.append(record)
            try:
                text = _read(path)
                if "craftRecipe" not in text and "recipe " not in text.lower():
                    continue
                parsed = parse_recipes(text, source, str(path))
                for recipe in parsed:
                    recipe['sourceContext'] = recipe_context
                    localized = _localized(recipe["nameKey"], recipe_names)
                    names = _preferred_names(localized)
                    recipe["nameEn"] = names["en"] or recipe["id"]
                    recipe["nameZh"] = names["zh"]
                    recipe["translationSource"] = "game/mod"
                    if not recipe["nameZh"]:
                        en_key = recipe["nameEn"].strip()
                        recipe["nameZh"] = supplemental["translations"].get(en_key, "")
                        if recipe["nameZh"]:
                            recipe["translationSource"] = "tool-supplement"
                        else:
                            recovered = recovered_ids.get(recipe["nameKey"], "")
                            if recovered:
                                recipe["nameZh"] = recovered
                                recipe["translationSource"] = "id-recovery"
                    if not recipe["nameEn"]:
                        recipe["nameEn"] = recipe["id"]
                    recipe["nameCandidates"] = [recipe["nameKey"], "Recipe_" + recipe["nameKey"], "Recipe." + recipe["nameKey"]]
                    modules = list(re.finditer(r'(?im)^\s*module\s+([^\s{]+)', text))
                    recipe_offset = text.find(recipe.get("raw", ""))
                    module = next((m.group(1) for m in reversed(modules) if m.start() <= recipe_offset), 'Base')
                    for entry in recipe["inputs"] + recipe["outputs"]:
                        if entry.get("kind") != "item":
                            continue
                        entry.update(item_catalog.resolve(entry, media, module=module))
                        for alternative in entry.get("alternatives", []):
                            apply_item_supplement(alternative, item_supplements)
                            alternative['issueCategory'] = classify(alternative)
                            if not alternative.get('special') and (not alternative.get('nameZh') or not alternative.get('nameEn')):
                                item_name_issues.append({**alternative, 'recipeId': recipe['id'], 'source': source, 'file': str(path)})
                        alternatives = entry.get("alternatives", [])
                        entry["nameZh"] = ' 或 '.join(a.get('nameZh', '') for a in alternatives) if all(a.get('nameZh') for a in alternatives) else ''
                        entry["nameEn"] = ' / '.join(a.get('nameEn', '') for a in alternatives) if all(a.get('nameEn') for a in alternatives) else ''
                    attach_recipe_requirements(recipe, tag_members, workstations)
                    recipes.append(recipe)
            except Exception as exc:
                errors.append({"file": str(path), "error": str(exc)})
    data_dir.mkdir(parents=True, exist_ok=True)
    item_entries = [entry for recipe in recipes for entry in recipe['inputs'] + recipe['outputs'] if entry.get('kind') == 'item']
    all_alternatives = [a for entry in item_entries for a in entry.get('alternatives', []) if not a.get('special')]
    coverage = {'itemEntries':len(item_entries), 'alternatives':len(all_alternatives), 'bilingualAlternatives':sum(bool(a.get('nameZh') and a.get('nameEn')) for a in all_alternatives), 'missingZh':sum(not a.get('nameZh') for a in all_alternatives), 'missingEn':sum(not a.get('nameEn') for a in all_alternatives)}
    (data_dir / 'item_name_issues.json').write_text(json.dumps({'issueCount':len(item_name_issues), 'coverage':coverage, 'items':item_name_issues, 'categories':{category:sum(x.get('issueCategory')==category for x in item_name_issues) for category in sorted({x.get('issueCategory','unknown') for x in item_name_issues})}, 'catalogErrors':item_catalog.errors, 'dependencyIssues':item_catalog.dependency_issues(), 'catalogStats':item_catalog.stats}, ensure_ascii=True, indent=2), encoding='utf-8')
    records.sort(key=lambda row: row["path"].casefold())
    scanned_at = datetime.now().isoformat(timespec="seconds")
    old = {}
    try:
        old = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    except (ValueError, OSError):
        old = {}
    old_files = {row.get("path"): row for row in old.get("files", []) if row.get("path")}
    new_files = {row["path"]: row for row in records}
    added = [p for p in new_files if p not in old_files]
    removed = [p for p in old_files if p not in new_files]
    modified = [p for p in new_files if p in old_files and new_files[p].get("sha256") != old_files[p].get("sha256")]
    old_recipes = {row.get("key"): row.get("signature") for row in old.get("recipes", [])}
    new_recipe_state = []
    new_recipe_map = {}
    for recipe in recipes:
        key = _recipe_key(recipe)
        signature = hashlib.sha256(recipe["raw"].encode("utf-8", errors="replace")).hexdigest()
        new_recipe_map[key] = signature
        new_recipe_state.append({"key": key, "signature": signature})
    recipe_added = [k for k in new_recipe_map if k not in old_recipes]
    recipe_removed = [k for k in old_recipes if k not in new_recipe_map]
    recipe_modified = [k for k in new_recipe_map if k in old_recipes and old_recipes[k] != new_recipe_map[k]]
    stamp = {"scannedAt": scanned_at, "files": records, "recipes": new_recipe_state}
    data_dir.mkdir(parents=True, exist_ok=True)
    write_json(index_path, {"scannedAt": scanned_at, "recipes": recipes, "sources": sorted({r["source"] for r in recipes}), "items": records, "errors": errors}, indent=None)
    write_json(state_path, stamp, indent=None)
    return {"scannedAt": scanned_at, "recipeCount": len(recipes), "fileCount": len(records), "modSourceCount": len(roots)-1,
            "scriptFileCount": sum(row["type"] == "script" for row in records),
            "translationFileCount": sum(row["type"] == "translation" for row in records),
            "addedFiles": len(added), "modifiedFiles": len(modified), "removedFiles": len(removed),
            "changedFiles": len(added) + len(modified), "added": added[:100], "modified": modified[:100], "removed": removed[:100],
            "addedRecipes": len(recipe_added), "modifiedRecipes": len(recipe_modified), "removedRecipes": len(recipe_removed),
            "recipeChanges": {"added": recipe_added[:100], "modified": recipe_modified[:100], "removed": recipe_removed[:100]},
            "errors": errors[:100]}
