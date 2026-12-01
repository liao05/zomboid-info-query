"""Parser regression tests using original, minimal script examples."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recipe_parser import parse_recipes

MODERN = '''module Base {
craftRecipe FixtureSawLogs
{
    time = 25,
    category = Carpentry,
    inputs {
        item 1 Base.Log,
        item 1 tags[base:saw] mode:keep,
    }
    outputs {
        item 3 Base.Plank,
    }
}
}'''
LEGACY = '''module Demo {
recipe FixtureTire
{
    keep Crowbar,
    Demo.WornTire=1,
    [Demo.RubberA;Demo.RubberB;Demo.RubberC]=2,
    OnCreate: Recipe.OnCreate.Fixture,
    Result:Demo.NewTire,
}
}'''

base = parse_recipes(MODERN, 'fixture-base', 'fixture-modern.txt')
assert len(base) == 1
saw = base[0]
assert saw['outputs'][0]['id'] == 'Base.Plank'
assert saw['outputs'][0]['count'] == 3
assert saw['inputs'][1]['isTool']
assert saw['inputs'][1]['tags'] == ['base:saw']
assert saw['properties']['time'] == '25'

mods = parse_recipes(LEGACY, 'fixture-mod', 'fixture-legacy.txt')
assert len(mods) == 1
recipe = mods[0]
assert len(recipe['inputs']) == 3
assert recipe['inputs'][0]['id'] == 'Crowbar' and recipe['inputs'][0]['isTool']
assert recipe['inputs'][2]['candidates'] == ['Demo.RubberA', 'Demo.RubberB', 'Demo.RubberC']
assert recipe['outputs'][0]['id'] == 'Demo.NewTire'
assert parse_recipes('// recipe Ignored { Result:Base.Log, }', 'fixture', 'comments.txt') == []
assert parse_recipes('recipe Incomplete\n{\nBase.Log=1,', 'fixture', 'broken.txt') == []
print('PASS modern and legacy recipes, tool retention, alternatives, callbacks, comments and incomplete input')
