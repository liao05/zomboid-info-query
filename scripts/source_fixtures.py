"""Small controlled sources for packaging checks; never scans installed games."""
from pathlib import Path


def make_sources(root):
    root = Path(root)
    game = root / '游戏 本体' / 'ProjectZomboid'
    workshop = root / '创意工坊 A' / '108600'
    user_mods = root / '本地 MOD B'
    locations = [
        (game / 'media', 'BaseFixture'),
        (workshop / '1234567890' / 'mods' / '模组甲' / '42' / 'media', 'ModFixtureA'),
        (user_mods / '模组乙' / 'media', 'ModFixtureB'),
    ]
    for media, ident in locations:
        scripts = media / 'scripts'
        scripts.mkdir(parents=True, exist_ok=True)
        (scripts / 'recipes.txt').write_text(
            f'module Base {{\nrecipe {ident}\n{{\nBase.Plank=2,\nResult:Base.Log,\n}}\n}}', encoding='utf-8')
        farming = media / 'lua' / 'server' / 'Farming'
        farming.mkdir(parents=True, exist_ok=True)
        (farming / 'plants.lua').write_text(
            f'Plants = {{ seedName="{ident}Seed", vegetableName="Base.{ident}", timeToGrow=72, mature=3, harvest=4, waterNeeded=65 }}', encoding='utf-8')
    (locations[1][0].parent.parent / 'mod.info').write_text('name=Fixture A\nid=fixtureA\n', encoding='utf-8')
    (locations[2][0].parent / 'mod.info').write_text('name=Fixture B\nid=fixtureB\n', encoding='utf-8')
    return game, workshop, user_mods, locations
