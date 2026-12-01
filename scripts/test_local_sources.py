"""Focused game-root discovery, manual-path and first-run checks in disposable folders."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app_paths import RuntimePaths, resource_root, write_json
from desktop_store import Store
from local_sources import (SourceSettings, discover_mod_paths, load_settings, pending_kinds,
                           resolved_mod_paths, save_settings, scan_dataset, validate_settings)
from recipe_index import source_roots
from source_fixtures import make_sources


class ManualSources(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp', prefix='manual-sources-')
        self.root = Path(self.temp.name)
        self.user_home = self.root / '当前用户'
        # Discovery must never read the developer's real MOD folder in tests.
        self.home_patch = patch('local_sources.Path.home', return_value=self.user_home)
        self.home_patch.start()
        self.addCleanup(self.home_patch.stop)
        self.game, self.workshop, self.mods, self.locations = make_sources(self.root)
        self.settings = SourceSettings(str(self.game), (str(self.workshop), str(self.mods)))
        self.paths = RuntimePaths(self.root / 'userdata', resource_root()).ensure()
        self.store = Store(self.paths.data / 'query.sqlite3')

    def tearDown(self):
        self.temp.cleanup()

    def automatic_layout(self):
        steamapps = self.root / 'Steam 游戏库' / 'steamapps'
        game = steamapps / 'common' / 'ProjectZomboid'
        workshop = steamapps / 'workshop' / 'content' / '108600'
        mods = self.user_home / 'Zomboid' / 'mods'
        for original, target in ((self.game, game), (self.workshop, workshop), (self.mods, mods)):
            target.parent.mkdir(parents=True, exist_ok=True)
            original.rename(target)
        self.game, self.workshop, self.mods = game, workshop, mods
        self.settings = SourceSettings(str(game))

    def test_no_discovery_before_game_selected(self):
        with patch('os.walk', side_effect=AssertionError('unexpected discovery')):
            self.assertEqual(load_settings(self.paths.settings), SourceSettings())
            self.assertEqual(discover_mod_paths(''), ())
        self.assertFalse(self.paths.settings.exists())

    def test_game_only_discovers_and_scans_both_datasets(self):
        self.automatic_layout()
        saved = save_settings(self.paths.settings, self.settings)
        self.assertTrue(saved.auto_mods)
        self.assertEqual(saved.mod_paths, ())
        self.assertEqual(saved, load_settings(self.paths.settings))
        expected = (str(self.workshop.resolve()), str(self.mods.resolve()))
        with patch('os.walk', side_effect=AssertionError('discovery must not search disks')):
            self.assertEqual(discover_mod_paths(saved.game), expected)
        self.assertEqual(scan_dataset('recipes', saved, self.paths, self.store)['recipeCount'], 3)
        self.assertEqual(scan_dataset('crops', saved, self.paths, self.store)['stats']['crops'], 3)
        self.assertEqual(pending_kinds(load_settings(self.paths.settings), self.paths.data), ())
        meta = json.loads((self.paths.data / 'recipes_run.json').read_text(encoding='utf-8'))
        self.assertEqual(meta['parameters']['modPaths'], [])
        self.assertTrue(meta['parameters']['autoMods'])
        self.assertEqual(meta['resolvedModPaths'], list(expected))
        before_crops = (self.paths.data / 'crops.json').read_bytes()
        scan_dataset('recipes', saved, self.paths, self.store)
        self.assertEqual(before_crops, (self.paths.data / 'crops.json').read_bytes())
        before_recipes = (self.paths.data / 'recipes.json').read_bytes()
        scan_dataset('crops', saved, self.paths, self.store)
        self.assertEqual(before_recipes, (self.paths.data / 'recipes.json').read_bytes())

    def test_automatic_and_manual_overlap_and_opt_out(self):
        self.automatic_layout()
        nested = self.workshop / '1234567890'
        settings = SourceSettings(str(self.game), (str(self.workshop), str(nested), str(self.mods)))
        self.assertEqual(len(resolved_mod_paths(settings)), 3)
        result = scan_dataset('recipes', settings, self.paths, self.store)
        self.assertEqual(result['recipeCount'], 3)
        self.assertEqual(result['modSourceCount'], 2)
        base = SourceSettings(str(self.game), auto_mods=False)
        self.assertEqual(resolved_mod_paths(base), ())
        self.assertEqual(scan_dataset('recipes', base, self.paths, self.store)['recipeCount'], 1)
        self.assertNotEqual(base.signature(), self.settings.signature())

    def test_new_download_directory_is_found_on_next_update(self):
        self.automatic_layout()
        hidden = self.mods.with_name('not-downloaded')
        self.mods.rename(hidden)
        self.assertEqual(scan_dataset('recipes', self.settings, self.paths, self.store)['recipeCount'], 2)
        hidden.rename(self.mods)
        self.assertEqual(scan_dataset('recipes', self.settings, self.paths, self.store)['recipeCount'], 3)

    def test_legacy_settings_keep_manual_scope_and_cache_signature(self):
        self.automatic_layout()
        legacy = {'schemaVersion': 1, 'game': str(self.game), 'modPaths': []}
        write_json(self.paths.settings, legacy)
        settings = load_settings(self.paths.settings)
        self.assertFalse(settings.auto_mods)
        expected = hashlib.sha256(json.dumps(legacy, sort_keys=True, ensure_ascii=True).encode('utf-8')).hexdigest()
        self.assertEqual(settings.signature(), expected)
        self.assertEqual(settings.document(), legacy)
        self.assertEqual(scan_dataset('recipes', settings, self.paths, self.store)['recipeCount'], 1)
        self.assertEqual(scan_dataset('crops', settings, self.paths, self.store)['stats']['crops'], 1)
        self.assertEqual(pending_kinds(load_settings(self.paths.settings), self.paths.data), ())
        legacy['autoMods'] = 'false'
        write_json(self.paths.settings, legacy)
        with self.assertRaises(ValueError):
            load_settings(self.paths.settings)

    def test_game_without_mods_still_scans_base(self):
        settings = SourceSettings(str(self.game))
        self.assertEqual(discover_mod_paths(settings.game), ())
        self.assertEqual(scan_dataset('recipes', settings, self.paths, self.store)['recipeCount'], 1)
        self.assertEqual(scan_dataset('crops', settings, self.paths, self.store)['stats']['crops'], 1)

    def test_roundtrip_and_deduplicate(self):
        settings = SourceSettings(str(self.game), (str(self.workshop), str(self.workshop / '.'), str(self.mods)))
        saved = save_settings(self.paths.settings, settings)
        self.assertEqual(len(saved.mod_paths), 2)
        self.assertEqual(saved, load_settings(self.paths.settings))
        self.assertIn('游戏 本体', saved.game)
        previous = self.paths.settings.read_bytes()
        with self.assertRaises(ValueError):
            save_settings(self.paths.settings, SourceSettings(str(self.root / 'missing')))
        self.assertEqual(previous, self.paths.settings.read_bytes())
        self.paths.settings.write_text('[]', encoding='utf-8')
        with self.assertRaises(ValueError):
            load_settings(self.paths.settings)

    def test_multiple_selected_and_overlapping_roots(self):
        roots = source_roots(self.game, mod_paths=(self.workshop, self.mods, self.locations[1][0], self.mods))
        self.assertEqual(len(roots), 3)
        self.assertEqual(len({str(media.resolve()).casefold() for _, media, _ in roots}), 3)
        self.assertIn('1234567890', roots[1][0])
        only = source_roots(self.game, mod_paths=(self.locations[1][0].parent,))
        self.assertEqual(len(only), 2)
        self.assertNotIn(self.locations[2][0], [media for _, media, _ in only])
        legacy = source_roots(self.game, self.workshop, self.mods)
        self.assertEqual({str(p) for _, p, _ in legacy}, {str(p) for _, p, _ in roots})

    def test_first_scan_and_independent_updates(self):
        self.assertEqual(pending_kinds(self.settings, self.paths.data), ('recipes', 'crops'))
        recipes = scan_dataset('recipes', self.settings, self.paths, self.store)
        self.assertEqual(recipes['recipeCount'], 3)
        self.assertEqual(recipes['modSourceCount'], 2)
        self.assertEqual(pending_kinds(self.settings, self.paths.data), ('crops',))
        crop = scan_dataset('crops', self.settings, self.paths, self.store)
        self.assertEqual(crop['stats']['crops'], 3)
        self.assertEqual(pending_kinds(self.settings, self.paths.data), ())
        before = (self.paths.data / 'recipes.json').read_bytes()
        scan_dataset('crops', self.settings, self.paths, self.store)
        self.assertEqual(before, (self.paths.data / 'recipes.json').read_bytes())
        before_crops = (self.paths.data / 'crops.json').read_bytes()
        again = scan_dataset('recipes', self.settings, self.paths, self.store)
        self.assertEqual(again['addedRecipes'], 0)
        self.assertEqual(again['modifiedRecipes'], 0)
        self.assertEqual(before_crops, (self.paths.data / 'crops.json').read_bytes())
        self.assertEqual(self.store.query('recipes')['total'], 3)
        self.assertEqual(self.store.query('crops')['total'], 3)
        meta = json.loads((self.paths.data / 'recipes_run.json').read_text(encoding='utf-8'))
        self.assertEqual(len(meta['scannerSha256']), 64)
        self.assertEqual(meta['parameters']['modPaths'], list(self.settings.mod_paths))
        changed = SourceSettings(str(self.game), ())
        self.assertEqual(pending_kinds(changed, self.paths.data), ('recipes', 'crops'))

    def test_invalid_paths_preserve_indexes(self):
        scan_dataset('recipes', self.settings, self.paths, self.store)
        previous = (self.paths.data / 'recipes.json').read_bytes()
        for invalid in (SourceSettings(), SourceSettings(str(self.mods)), SourceSettings(str(self.game), (str(self.root / 'missing'),))):
            with self.assertRaises(ValueError):
                scan_dataset('recipes', invalid, self.paths, self.store)
            self.assertEqual(previous, (self.paths.data / 'recipes.json').read_bytes())
            self.assertEqual(self.store.query('recipes')['total'], 3)
        base = SourceSettings(str(self.game))
        result = scan_dataset('recipes', base, self.paths, self.store)
        self.assertEqual(result['recipeCount'], 1)
        self.assertEqual(result['removedRecipes'], 2)

    def test_frozen_user_data_location(self):
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', str(ROOT), create=True), patch.dict(os.environ, {'LOCALAPPDATA': str(self.root / '用户 应用数据')}):
            paths = RuntimePaths.current()
            self.assertEqual(paths.home, (self.root / '用户 应用数据' / 'ZomboidInfoQuery').resolve())
            self.assertEqual(paths.resources, ROOT)

    def test_folder_dialog_and_first_scan(self):
        self.automatic_layout()
        import tkinter as tk
        from desktop_app import Application
        window = tk.Tk()
        window.withdraw()
        errors = []
        window.report_callback_exception = lambda kind, error, tb: errors.append(error)
        app = Application(window, paths=self.paths, prompt_for_settings=False)
        def wait_for(condition):
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                window.update()
                self.assertFalse(errors, errors)
                if condition():return
                time.sleep(0.01)
            self.fail('UI state timed out')
        try:
            wait_for(lambda: app.ready)
            app.open_settings()
            dialog = app.settings_dialog
            self.assertEqual(dialog.game.get(), '')
            self.assertEqual(dialog.folders.size(), 0)
            self.assertTrue(dialog.auto_mods.get())
            self.assertIn('✓', dialog.auto_check_text.get())
            dialog.auto_check.invoke()
            self.assertFalse(dialog.auto_mods.get())
            self.assertIn('□', dialog.auto_check_text.get())
            dialog.auto_check.invoke()
            self.assertTrue(dialog.auto_mods.get())
            self.assertIn('✓', dialog.auto_check_text.get())
            window.deiconify()
            dialog.deiconify()
            for geometry in ('820x600', '640x540'):
                dialog.geometry(geometry)
                window.update()
                for control in (dialog.game_entry, dialog.auto_check, dialog.folders, dialog.save_button):
                    self.assertTrue(control.winfo_ismapped())
                    right = control.winfo_rootx() - dialog.winfo_rootx() + control.winfo_width()
                    bottom = control.winfo_rooty() - dialog.winfo_rooty() + control.winfo_height()
                    self.assertLessEqual(right, dialog.winfo_width())
                    self.assertLessEqual(bottom, dialog.winfo_height())
            with patch('source_dialog.filedialog.askdirectory', return_value=str(self.game)):
                dialog.choose_game()
            self.assertEqual(dialog.game.get(), str(self.game))
            self.assertEqual(dialog.folders.size(), 0)
            with patch('desktop_app.resolved_mod_paths', wraps=resolved_mod_paths) as discover_once:
                dialog.save_button.invoke()
                self.assertTrue(app.scan_busy)
                self.assertTrue(app.settings_button.instate(['disabled']))
                wait_for(lambda: not app.scan_busy)
                self.assertEqual(discover_once.call_count, 1)
            self.assertIn('当前共 3 条', app.update_notice_var.get())
            self.assertIn('当前 3 种', app.update_notice_var.get())
            wait_for(lambda: all(section.tree.get_children() for section in app.sections))
            self.assertEqual(load_settings(self.paths.settings), validate_settings(self.settings))
            self.assertFalse(app.settings_button.instate(['disabled']))
        finally:
            app._set_busy(False)
            app.pool.shutdown(wait=True)
            app.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
