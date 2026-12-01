import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from recipe_parser import parse_recipes
from recipe_context import classify
from item_resolver import build_catalog
text='''module Base {
recipe Example
{
keep [Recipe.GetItemTypes.SharpKnife]/[Recipe.GetItemTypes.DullKnife],
Base.Plank=2,
OnTest   : Recipe.OnTest.Example,
OnCreate : Recipe.OnCreate.Example,
Result:Base.Log,
}
}'''
r=parse_recipes(text,'fixture','fixture')[0]
assert len(r['inputs'])==2
assert r['inputs'][0]['candidates']==['Recipe.GetItemTypes.SharpKnife','Recipe.GetItemTypes.DullKnife']
catalog=build_catalog([])
a=catalog.resolve(r['inputs'][0])['alternatives']
assert all(x['nameZh'] and x['nameEn'] and x['special']=='recipe-type' for x in a)
assert all(classify(x)=='runtime-condition' for x in a)
assert classify({'nameSource':'ambiguous'})=='version-or-name-conflict'
assert classify({'resolvedId':None})=='missing-definition-or-dependency'
print('PASS callback exclusion, runtime tool classes, diagnostic categories')
