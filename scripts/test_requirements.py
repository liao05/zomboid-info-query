"""Check tag and workstation enrichment without an installed game."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recipe_parser import parse_recipes
from recipe_enrichment import build_item_tags, build_workstations, attach_recipe_requirements

ITEMS = '''module Base {
    item FixtureScissors {
        DisplayName = Fixture Scissors,
        Tags = base:scissors;base:sharpknife,
    }
}'''
STATIONS = '''entity Kiln_Small {
    component CraftBench {
        Recipes = KilnSmall,
    }
}
entity Kiln_Large {
    component CraftBench {
        Recipes = KilnLarge,
    }
}
entity Forge {
    component CraftBench {
        Recipes = Forge,
    }
}
entity Advanced_Forge {
    component CraftBench {
        Recipes = Forge,
    }
}'''


def recipe(group):
    return parse_recipes('''craftRecipe FixtureLeather
{
    Tags = ''' + group + ''',
    inputs {
        item 2 tags[base:leathercrudetannedlarge],
        item 1 tags[base:sharpknife;base:scissors] mode:keep,
    }
    outputs {
        item 1 Base.FixtureLeather,
    }
}''', 'fixture', 'fixture.txt')[0]


with tempfile.TemporaryDirectory() as temporary:
    media = Path(temporary) / 'media'
    scripts = media / 'scripts'
    scripts.mkdir(parents=True)
    (scripts / 'items.txt').write_text(ITEMS, encoding='utf-8')
    (scripts / 'stations.txt').write_text(STATIONS, encoding='utf-8')
    names = {'Base.FixtureScissors': {'CN': '演示剪刀', 'EN': 'Fixture Scissors'}}
    tags = build_item_tags(media, names)
    stations = build_workstations(media)
    assert tags['base:scissors']['Base.FixtureScissors']['nameZh'] == '演示剪刀'
    assert 'Kiln_Small' in stations['KilnSmall']
    leather = recipe('AnySurfaceCraft')
    attach_recipe_requirements(leather, tags, stations)
    assert leather['inputs'][0]['tagRole'] == 'material'
    assert leather['inputs'][1]['tagRole'] == 'tool'
    assert leather['inputs'][1]['tagDetails'][0]['nameZh'] == '锋利刀具'
    assert leather['inputs'][1]['tagDetails'][1]['memberCount'] == 1
    assert not leather['workstations']
    assert leather['craftLocations'][0]['nameZh'] == '任意表面均可制作'
    for group, expected in [('KilnSmall', {'Kiln_Small'}), ('KilnLarge', {'Kiln_Large'}),
                            ('Forge', {'Forge', 'Advanced_Forge'})]:
        value = recipe(group)
        attach_recipe_requirements(value, tags, stations)
        assert {station['id'] for station in value['workstations']} == expected
print('PASS material/tool tags, localized members, surface, kiln sizes and forge alternatives')
