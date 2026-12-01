"""Opt-in checks exercised by the build script against the real frozen entry."""
import json
from pathlib import Path
import sys
import time
import traceback
import hashlib

from app_paths import APP_VERSION, scanner_fingerprint, write_json
from local_sources import load_settings, pending_kinds


def run_checks(app, args, exit_code):
    spec = json.loads(args.self_test_sources.read_text(encoding='utf-8'))
    started = time.monotonic()
    phase = [0]
    hashes = {}
    checks = []

    def digest(name):
        return hashlib.sha256((app.paths.data / name).read_bytes()).hexdigest()

    def finish(ok, error=''):
        write_json(args.self_test_report, {
            'ok': ok, 'version': APP_VERSION, 'frozen': bool(getattr(sys, 'frozen', False)),
            'reopen': args.self_test_reopen, 'checks': checks, 'error': error,
            'elapsedSeconds': round(time.monotonic() - started, 3),
            'recipes': app.store.query('recipes')['total'], 'crops': app.store.query('crops')['total'],
            'notice': app.update_notice_var.get(),
        })
        exit_code[0] = 0 if ok else 1
        app._set_busy(False)
        app.close()

    def tick():
        try:
            if time.monotonic() - started > 55:
                raise AssertionError('Frozen UI check timed out')
            if not app.ready:
                app.root.after(40, tick);return
            if phase[0] == 0:
                if args.self_test_reopen:
                    assert app.sources.game == spec['game']
                    assert pending_kinds(app.sources, app.paths.data) == ()
                    assert app.update_notice_var.get() == '本次运行暂无更新'
                    assert not app.scan_busy
                    checks.append('reopen preserves selected paths and cached indexes')
                    phase[0] = 2
                else:
                    assert not app.sources.game
                    app.open_settings()
                    dialog = app.settings_dialog
                    assert dialog.folders.size() == 0
                    dialog.game.set(spec['game'])
                    # The package's explicit fixtures must not include host MODs.
                    dialog.auto_mods.set(spec.get('autoMods', False))
                    for folder in spec['modPaths']:
                        dialog.add_folder(folder)
                    if spec['modPaths']:
                        dialog.add_folder(spec['modPaths'][0])
                    assert dialog.folders.size() == len(spec['modPaths'])
                    dialog.save_button.invoke()
                    assert app.scan_busy
                    assert app.settings_button.instate(['disabled'])
                    checks.append('first-run dialog saves the game root and source discovery preference')
                    phase[0] = 1
            elif phase[0] == 1:
                if not app.scan_busy and all(section.tree.get_children() for section in app.sections):
                    assert pending_kinds(app.sources, app.paths.data) == ()
                    assert load_settings(app.paths.settings) == app.sources
                    assert '更新失败' not in app.update_notice_var.get()
                    checks.append('first-run recipe and crop indexing completed')
                    phase[0] = 2
            elif phase[0] == 2:
                assert app.store.query('recipes')['total'] == spec['expectedRecipes']
                assert app.store.query('crops')['total'] == spec['expectedCrops']
                for kind, filename in (('recipes', 'recipe_index.py'), ('crops', 'farming_index.py')):
                    metadata = json.loads((app.paths.data / (kind + '_run.json')).read_text(encoding='utf-8'))
                    assert metadata['scannerSha256'] == scanner_fingerprint(filename)
                    assert len(metadata['scannerSha256']) == 64
                for name in ('recipes_zh_cn.json', 'items_zh_cn.json', 'recovered_ids_zh_cn.json', 'translation_risks.json'):
                    assert (app.paths.resources / 'data/translations' / name).is_file()
                assert (app.paths.resources / 'assets/recipe_mascot.ico').is_file()
                assert (app.paths.resources / 'docs/操作手册.html').is_file()
                assert (app.paths.resources / 'LICENSE').is_file()
                assert 'MIT License' in (app.paths.resources / 'LICENSE').read_text(encoding='utf-8')
                assert (app.paths.resources / 'THIRD_PARTY_NOTICES.md').is_file()
                for section in app.sections:
                    result = app.store.query(section.kind)
                    detail = app.store.detail(section.kind, result['rows'][0]['key'])
                    section.detail.show(detail)
                    assert section.detail.cards
                app.root.geometry('1100x620')
                app.root.update()
                assert app.update_notice_label.winfo_ismapped()
                assert app.update_footer.winfo_y() + app.update_footer.winfo_height() <= app.shell.winfo_height()
                result_section = app.sections[0]
                assert len(result_section.result_separators) == 2
                assert result_section.xscrollbar.winfo_ismapped()
                assert result_section.tree.xview()[1] < 1.0
                separator_positions = [separator.winfo_x() for separator in result_section.result_separators]
                result_section._scroll_x('moveto', 1.0)
                app.root.update()
                assert result_section.tree.xview()[0] > 0.0
                moved_positions = [separator.winfo_x() for separator in result_section.result_separators]
                assert result_section.result_separators[1].winfo_ismapped()
                assert moved_positions[1] < separator_positions[1], (separator_positions, moved_positions, result_section.tree.xview())
                result_section._scroll_x('moveto', 0.0)
                app.root.update()
                assert result_section.tree.xview()[0] == 0.0
                assert result_section.result_separators[0].winfo_ismapped()
                restored_positions = [separator.winfo_x() for separator in result_section.result_separators]
                assert restored_positions == separator_positions, (separator_positions, restored_positions)
                checks.append('horizontal result scrolling and column separators verified at 1100x620')
                checks.append('bundled licenses, scanner hashes, detail cards and fixed footer verified')
                if args.self_test_reopen:
                    finish(True);return
                hashes['crops'] = digest('crops.json')
                app.sections[0].update_button.invoke()
                phase[0] = 3
            elif phase[0] == 3 and not app.scan_busy:
                assert '本次配方更新' in app.update_notice_var.get()
                assert hashes['crops'] == digest('crops.json')
                hashes['recipes'] = digest('recipes.json')
                app.sections[1].update_button.invoke()
                phase[0] = 4
            elif phase[0] == 4 and not app.scan_busy:
                assert '本次种植更新' in app.update_notice_var.get()
                assert hashes['recipes'] == digest('recipes.json')
                checks.append('recipe and crop update buttons preserve the other dataset')
                finish(True);return
            app.root.after(40, tick)
        except Exception:
            finish(False, traceback.format_exc())
    app.root.after(50, tick)
