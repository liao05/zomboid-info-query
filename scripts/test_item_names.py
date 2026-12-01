"""Deterministic namespace, dependency, translation and alternative tests."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from item_resolver import build_catalog
from item_supplements import apply_item_supplement


def main():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        base = root / 'game/media'
        mod = root / 'example/42.13/media'
        for media in (base, mod):
            (media / 'scripts').mkdir(parents=True)
        (base / 'scripts/items.txt').write_text('''module Base {
item Crowbar { DisplayName = Crowbar, }
item RubberA { DisplayName = Soft Rubber, }
item RubberB { DisplayName = Hard Rubber, }
item RubberC { DisplayName = Mixed Rubber, }
}''', encoding='utf-8')
        (mod / 'scripts/items.txt').write_text('module Custom { item Crowbar { DisplayName = Custom Pry Tool, } }', encoding='utf-8')
        translated = base / 'lua/shared/Translate/CN/ItemName_CN.json'
        translated.parent.mkdir(parents=True)
        translated.write_text(json.dumps({'ItemName_Base.Crowbar': '演示撬棍',
                                          'ItemName_Base.RubberA': '演示软橡胶',
                                          'ItemName_Base.RubberB': '演示硬橡胶',
                                          'ItemName_Base.RubberC': '演示混合橡胶'}, ensure_ascii=False), encoding='utf-8')
        catalog = build_catalog([('base', base, 'base'), ('mod', mod, 'workshop')])
        assert catalog.resolve_id('Crowbar', mod)['resolvedId'] == 'Base.Crowbar'
        assert catalog.resolve_id('Base.Crowbar', mod)['nameZh'] == '演示撬棍'
        assert catalog.resolve_id('Custom.Crowbar', mod)['nameEn'] == 'Custom Pry Tool'
        assert not catalog.resolve_id('Wrong.Crowbar', mod)['nameZh']
        assert not catalog.resolve_id('Wrong.Crowbar', mod)['resolvedId']
        prefixed = catalog.resolve_id('2:Base.Crowbar', mod)
        assert prefixed['resolvedId'] == 'Base.Crowbar' and prefixed['quantityMultiplier'] == 2
        assert catalog.resolve_id('*', mod)['special'] == 'wildcard'
        alternatives = catalog.resolve_alternatives(['Base.RubberA', 'Base.RubberB', 'Base.RubberC'], mod)
        assert len(alternatives) == 3 and len({item['nameZh'] for item in alternatives}) == 3
        assert all(item['nameEn'] and item['nameZh'] for item in alternatives)
        original = catalog.resolve_id('Base.Crowbar', mod)
        apply_item_supplement(original, {'Base.Crowbar': '不应替换'})
        assert original['nameZh'] == '演示撬棍'
        untranslated = catalog.resolve_id('Custom.Crowbar', mod)
        apply_item_supplement(untranslated, {'Custom.Crowbar': '演示自定义撬具'})
        assert untranslated['nameZh'] == '演示自定义撬具'
        assert untranslated['nameSourceZh'] == 'tool-supplement'

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        consumer = root / 'consumer/42.13/media'
        old = root / 'dep/42/media'
        new = root / 'dep/42.20/media'
        for media in (consumer, old, new):
            (media / 'scripts').mkdir(parents=True)
        (root / 'consumer/mod.info').write_text('id=consumer\nrequire=dep,absent\n', encoding='utf-8')
        (root / 'dep/mod.info').write_text('id=dep\n', encoding='utf-8')
        (old / 'scripts/items.txt').write_text('module Dep { item Part { DisplayName = Older Part, } }', encoding='utf-8')
        (new / 'scripts/items.txt').write_text('module Dep { item Part { DisplayName = New Part, } }', encoding='utf-8')
        catalog = build_catalog([('consumer', consumer, 'mod'), ('old', old, 'mod'), ('new', new, 'mod')])
        assert catalog.resolve_id('Dep.Part', consumer)['nameEn'] == 'Older Part'
        assert catalog.resolve_id('Dep.Part', consumer, version='42.20')['nameEn'] == 'New Part'
        assert any(issue['kind'] == 'missing' for issue in catalog.dependency_issues(consumer))
    print('PASS namespaces, versioned dependencies, three bilingual alternatives and supplement precedence')


if __name__ == '__main__':
    main()
