"""Run: python scripts/test_desktop_store.py [--data-dir PATH].

Uses a disposable SQLite database; never modifies the real JSON indexes.
Reports cold import, warm startup, query and detail timings for installed data.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop_store import Store


def timed(label, function):
    started = time.perf_counter()
    result = function()
    print(f"{label}: {time.perf_counter() - started:.3f}s", flush=True)
    return result


def write_dataset(path, kind, rows):
    path.write_text(json.dumps({kind: rows}, ensure_ascii=False), encoding="utf-8")


def test_scope_and_transactions(root):
    path = root / "fixture.json"
    store = Store(root / "fixture.sqlite3")
    recipes = [
        {"id": "partial-output", "outputs": [{"nameEn": "Large Crucible"}]},
        {"id": "partial-title", "nameEn": "Build Crucible"},
        {"id": "exact-title", "nameEn": "Crucible"},
        {"id": "exact-output", "outputs": [{"nameEn": "Crucible"}]},
        {"id": "alternatives", "outputs": [{"alternatives": [{"resolvedId": "Alt.Crucible", "status": "resolved"}]}]},
        {"id": "scopes", "source": "Mod", "sourceContext": {"branch": "42"},
         "inputs": [{"nameEn": "Clay", "tagDetails": [{"id": "raw", "members": [{"nameEn": "Kaolin"}]}]},
                    {"nameEn": "Hammer", "isTool": True, "tags": ["smith"], "alternatives": [{"nameSourceZh": "铁锤"}]}],
         "workstations": [{"nameEn": "Forge"}], "craftLocations": [{"id": "Outside"}]},
        {"id": "base", "source": "Base", "sourceContext": {"branch": "base"}},
        {"id": "common", "sourceContext": {"branch": "common"}},
        {"id": "duplicate", "nameEn": "Straße % _ '"},
        {"id": "duplicate", "nameEn": "Straße % _ '"},
        {"id": "output-tag", "outputs": [{"tags": ["Crucible"], "candidates": ["CandidateOnly"]}]},
        {"id": "output-alternative", "outputs": [{"alternatives": [{"nameEn": "Crucible"}]}]},
    ]
    write_dataset(path, "recipes", recipes)
    assert store.refresh("recipes", path) == len(recipes)
    result = store.query("recipes", " CRUCIBLE ")
    assert [row["id"] for row in result["rows"]] == ["exact-output", "output-alternative", "exact-title", "partial-title", "partial-output", "alternatives", "output-tag"]
    assert store.query("recipes", "CandidateOnly")["rows"][0]["id"] == "output-tag"
    for query, mode in [("Kaolin", "materials"), ("smith", "tools"), ("铁锤", "tools"), ("Forge", "stations"), ("Outside", "stations"), ("Mod", "all")]:
        assert [r["id"] for r in store.query("recipes", query, mode)["rows"]] == ["scopes"]
    assert store.query("recipes", "Hammer", "materials")["total"] == 0
    assert store.query("recipes", "Clay", "make")["total"] == 0
    assert store.query("recipes", "STRASSE")["total"] == 2
    assert store.query("recipes", "%")["total"] == 2
    assert store.query("recipes", "' OR 1=1 --")["total"] == 0
    assert {r["id"] for r in store.query("recipes", branch="42")["rows"]} == {"scopes", "base"}
    assert store.filters("recipes") == {"sources": ["Mod", "Base"], "branches": ["42"]}
    duplicates = store.query("recipes", "STRASSE")["rows"]
    assert duplicates[0]["key"] != duplicates[1]["key"]
    assert store.detail("recipes", duplicates[1]["key"]) == recipes[9]
    assert store.detail("crops", duplicates[1]["key"]) is None
    last = store.query("recipes", page=999, page_size=3)
    assert last["page"] == last["pages"] == 4 and len(last["rows"]) == 3
    assert store.query("recipes", "no match")["pages"] == 1

    crops = [{"id": "Basil", "nameZh": "罗勒", "nameEn": "Basil", "source": "Base", "water": {"initial": 70}}]
    write_dataset(path, "crops", crops)
    store.refresh("crops", path)
    before_recipes = store.query("recipes")
    before_crop = store.detail("crops", "crops:0")
    # Error after DELETE and one INSERT verifies actual transaction rollback.
    write_dataset(path, "recipes", [{"id": "temporary"}, 7])
    try:
        store.refresh("recipes", path)
        raise AssertionError("malformed rows accepted")
    except ValueError:
        pass
    assert store.query("recipes") == before_recipes
    assert store.detail("crops", "crops:0") == before_crop
    path.write_text("{", encoding="utf-8")
    try:
        store.refresh("crops", path)
        raise AssertionError("malformed JSON accepted")
    except ValueError:
        pass
    assert store.detail("crops", "crops:0") == before_crop
    write_dataset(path, "recipes", [{"id": "new"}])
    store.refresh("recipes", path)
    assert store.query("recipes")["total"] == 1
    assert store.detail("crops", "crops:0") == before_crop
    before_recipes = store.detail("recipes", "recipes:0")
    write_dataset(path, "crops", [{"id": "Mint"}])
    store.refresh("crops", path)
    assert store.detail("recipes", "recipes:0") == before_recipes
    assert store.query("crops", "mint")["total"] == 1
    assert store.query("crops", "water")["total"] == 0
    with closing(sqlite3.connect(store.db_path)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(store.query, "recipes") for _ in range(8)]
        futures += [pool.submit(store.refresh, "crops", path)]
        assert all(future.result() for future in futures)
    print("PASS synthetic scopes, ranking, duplicates, parameterization, rollback, isolation, threads", flush=True)


def test_real_data(root, data_dir):
    assert (data_dir / "recipes.json").is_file(), f"Missing real recipe index: {data_dir}"
    store = Store(root / "real.sqlite3")
    changed = timed("Real JSON cold import", lambda: store.ensure_indexes(data_dir))
    assert changed == {"recipes": True, "crops": True}
    # Normal startup and searches must not parse source JSON again.
    with patch("desktop_store.json.load", side_effect=AssertionError("source JSON reloaded")):
        assert timed("Unchanged index startup", lambda: store.ensure_indexes(data_dir)) == {"recipes": False, "crops": False}
        empty = timed("Empty recipe query, 20 rows", lambda: store.query("recipes"))
        assert len(empty["rows"]) == 20 and empty["total"] > 1000
        crucible = timed("Crucible crafting query", lambda: store.query("recipes", "crucible"))
        assert crucible["total"] > 0
        detail = timed("Single compressed recipe detail", lambda: store.detail("recipes", crucible["rows"][0]["key"]))
        assert detail["id"] == crucible["rows"][0]["id"]
        assert "inputs" in detail and "outputs" in detail
        filters = store.filters("recipes")
        assert filters["sources"] and filters["branches"]
        source = filters["sources"][-1]
        filtered = timed("Source filter query", lambda: store.query("recipes", source=source))
        assert filtered["total"] and all(row["source"] == source for row in filtered["rows"])
        branch = filters["branches"][-1]
        branched = timed("Branch filter query", lambda: store.query("recipes", branch=branch))
        assert branched["total"]
        for row in branched["rows"]:
            assert store.detail("recipes", row["key"])["sourceContext"]["branch"] in ("base", branch)
        crop_page = timed("Crop name query", lambda: store.query("crops", "罗勒"))
        assert crop_page["total"]
    # Compare real-data ranking with an independent reference for the primary
    # name fields. Alternative-only results may follow these four tiers.
    with (data_dir / "recipes.json").open(encoding="utf-8") as stream:
        recipes = json.load(stream)["recipes"]
    expected = []
    for ordinal, recipe in enumerate(recipes):
        title = [str(recipe.get(k) or "").strip().casefold() for k in ("id", "nameZh", "nameEn")]
        output = [str(item.get(k) or "").strip().casefold() for item in recipe.get("outputs", []) for k in ("id", "nameZh", "nameEn")]
        score = 600 if "crucible" in output else 500 if "crucible" in title else 400 if any("crucible" in s for s in title) else 300 if any("crucible" in s for s in output) else 0
        if score:
            expected.append((-score, ordinal))
    expected.sort()
    assert expected
    first_ordinal = int(crucible["rows"][0]["key"].split(":")[1])
    assert first_ordinal == expected[0][1]
    assert store.detail("recipes", f"recipes:{first_ordinal}") == recipes[first_ordinal]
    total_recipes = len(recipes)
    del recipes
    before = store.query("recipes")
    replacement = root / "updated_crops.json"
    write_dataset(replacement, "crops", [{"id": "OnlyCrop", "nameEn": "Only crop"}])
    store.refresh("crops", replacement)
    assert store.query("recipes") == before
    assert store.query("crops")["total"] == 1
    # Change detection of one file must leave the other import untouched.
    small_dir = root / "small"
    small_dir.mkdir()
    for kind in ("recipes", "crops"):
        write_dataset(small_dir / (kind + ".json"), kind, [{"id": kind}])
    small_store = Store(root / "small.sqlite3")
    assert all(small_store.ensure_indexes(small_dir).values())
    write_dataset(small_dir / "crops.json", "crops", [{"id": "changed-longer"}])
    assert small_store.ensure_indexes(small_dir) == {"recipes": False, "crops": True}
    print(f"PASS real data: {total_recipes:,} recipes; {crucible['total']} crucible matches; {len(filters['sources'])} sources; branches={filters['branches']}; SQLite={store.db_path.stat().st_size / 1_000_000:.1f} MB", flush=True)


def test_index_signatures(root):
    data = root / 'synthetic-data'
    data.mkdir()
    write_dataset(data / 'recipes.json', 'recipes', [{'id': f'Fixture-{n}', 'outputs': [{'nameEn': 'Fixture Product'}]} for n in range(25)])
    write_dataset(data / 'crops.json', 'crops', [{'id': 'FixtureCrop', 'nameEn': 'Fixture Crop'}])
    store = Store(root / 'signatures.sqlite3')
    assert store.ensure_indexes(data) == {'recipes': True, 'crops': True}
    with patch('desktop_store.json.load', side_effect=AssertionError('unchanged JSON reloaded')):
        assert store.ensure_indexes(data) == {'recipes': False, 'crops': False}
        assert len(store.query('recipes')['rows']) == 20
        assert len(store.query('recipes', page=2)['rows']) == 5
    write_dataset(data / 'crops.json', 'crops', [{'id': 'ChangedCropLonger'}])
    assert store.ensure_indexes(data) == {'recipes': False, 'crops': True}
    before = store.query('recipes')
    (data / 'recipes.json').unlink()
    assert store.ensure_indexes(data) == {'recipes': False, 'crops': False}
    assert store.query('recipes') == before
    print('PASS change signatures, pagination, no reload and missing-file preservation', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', type=Path, help='Optional real-cache integration checks; reads existing JSON only')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='desktop-store-test-') as temporary:
        root = Path(temporary)
        test_scope_and_transactions(root)
        test_index_signatures(root)
        if args.data_dir:
            test_real_data(root, args.data_dir)
    print('PASS desktop store', flush=True)


if __name__ == "__main__":
    main()
