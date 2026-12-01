from __future__ import annotations
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from farming_index import parse_lua_literals, scan


def test_safe_parser():
    parsed = parse_lua_literals('''
        Farming = { timeToGrow = 72, stages = 4, seedName = "Radish", water = {min=35,max=80} }
        Dynamic = getGrowthTime() * FarmingSpeedNew
    ''')
    assert parsed['Farming']['value']['timeToGrow'] == 72
    assert parsed['Farming']['value']['stages'] == 4
    assert parsed['Farming']['dynamic'] is False
    assert parsed['Dynamic']['dynamic'] is True


def test_scan_writes_only_farming_outputs_and_links_recipes():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td); game = root/'game'; media = game/'media'; lua = media/'lua'/'server'/'Farming'
        lua.mkdir(parents=True)
        (lua/'Planting.lua').write_text('''Plants = { seedName="Radish", timeToGrow=72, stages=4, mature=3, harvest=4, fullGrown=4, water={min=35,max=80}, badMonths={1,2}, treatments={mildew="RemoveMildew"} }''', encoding='utf-8')
        data = root/'data'; data.mkdir()
        recipes = {'recipes':[{'id':'SowRadish','source':'base','inputs':[{'id':'Base.RadishSeed'}],'outputs':[{'id':'Base.Radish'}]}]}
        (data/'recipes.json').write_text(json.dumps(recipes),encoding='utf-8')
        before=(data/'recipes.json').read_bytes()
        state = scan(game, root/'workshop', root/'mods', data)
        assert state['stats']['files'] == 1
        out=json.loads((data/'crops.json').read_text(encoding='utf-8'))
        assert out['schemaVersion'] == 1 and out['crops'][0]['timeToGrow'] == 72
        assert out['crops'][0]['badMonths'] == [1,2]
        assert (data/'recipes.json').read_bytes() == before
        assert sorted(p.name for p in data.iterdir()) == ['crops.json','farming_state.json','recipes.json']


def test_installed_real_crop_samples(game):
    game = Path(game)
    sample=game/'media/lua/server/Farming/farming_vegetableconf_vegetables.lua'
    if not sample.exists():
        raise FileNotFoundError(f'Optional integration sample not found: {sample}')
    vals=parse_lua_literals(sample.read_text(encoding='utf-8-sig'))
    cabbage=vals['farming_vegetableconf.props.Cabbages']['value']
    assert cabbage['timeToGrow']==292 and cabbage['mature']==5 and cabbage['harvestLevel']==5
    assert cabbage['sowMonth']==[2,3,4,5,6,7] and cabbage['riskMonth']==[7]
    assert cabbage['vegetableName']=='Base.Cabbage'
    with tempfile.TemporaryDirectory() as td:
        state=scan(game,Path(td)/'workshop',Path(td)/'mods',Path(td)/'data')
        assert state['stats']['crops']>=40, state
        assert state['diff']['added']>0
        state2=scan(game,Path(td)/'workshop',Path(td)/'mods',Path(td)/'data')
        assert state2['diff']['added']==0 and state2['diff']['changed']==0
        data=json.loads((Path(td)/'data/crops.json').read_text(encoding='utf-8'))
        cabbage=next(c for c in data['crops'] if c['id']=='Cabbages')
        assert cabbage['itemId']=='Base.Cabbage' and isinstance(cabbage['uses'],list)
        assert {d['id'] for d in data['diseases']}=={'mildew','aphids','flies','slugs'}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', type=Path, help='Optional installed-game integration samples (read only)')
    args = parser.parse_args()
    test_safe_parser()
    test_scan_writes_only_farming_outputs_and_links_recipes()
    if args.game:
        test_installed_real_crop_samples(args.game)
    print('PASS farming literal parser and isolated scan' + (' plus installed samples' if args.game else ' (fixtures only)'))
