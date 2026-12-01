"""Medicinal evidence tests built from small original item/action stubs."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from herbal_effects import enrich_herbs, item_properties

FIXTURE = '''module Base {
 item LemonGrass {
 // FoodSicknessChange = -100,
 FoodSicknessChange = -12,
 }
 item CommonMallow {
 FluReduction = 5,
 }
 item BlackSage {
 PainReduction = 5,
 }
 item Plantain {
 Tooltip = Tooltip_Plantain,
 CantEat = true,
 }
 item Comfrey {
 Tooltip = Tooltip_Comfrey,
 CantEat = true,
 }
 item Carrots {
 DisplayName = Fixture Carrots,
 }
}'''

with tempfile.TemporaryDirectory() as temporary:
    game = Path(temporary) / 'game'
    scripts = game / 'media/scripts'
    scripts.mkdir(parents=True)
    (scripts / 'food.txt').write_text(FIXTURE, encoding='utf-8')
    actions = game / 'media/lua/shared/TimedActions'
    actions.mkdir(parents=True)
    for name, method in [('Plantain', 'setPlantainFactor'), ('Comfrey', 'setComfreyFactor')]:
        (actions / ('IS' + name + 'Cataplasm.lua')).write_text('-- artificial evidence marker: ' + method, encoding='utf-8')
    items = ['LemonGrass', 'CommonMallow', 'BlackSage', 'Plantain', 'Comfrey', 'Carrots']
    crops = [{'itemId': 'Base.' + name, 'provenance': {'media': str(game / 'media')}} for name in items]
    seen = []
    enrich_herbs(crops, game, seen.append, lambda path: path.read_text(encoding='utf-8'))
    by = {crop['itemId']: crop['medicinalEffects'] for crop in crops}
    lemon = by['Base.LemonGrass'][0]
    assert next(attribute['value'] for attribute in lemon['attributes'] if attribute['property'] == 'foodsicknesschange') == -12
    assert lemon['usageEn'].startswith('Consume')
    assert by['Base.CommonMallow'][0]['attributes'][0]['property'] == 'flureduction'
    assert by['Base.BlackSage']
    for name in ('Plantain', 'Comfrey'):
        effect = by['Base.' + name][0]
        assert effect['usageEn'].startswith('Craft a poultice')
        assert any(evidence['kind'] == 'treatment-action' for evidence in effect['evidence'])
    assert not by['Base.Carrots']
    assert scripts / 'food.txt' in seen
    # Missing action evidence must not be represented as verified application.
    (actions / 'ISComfreyCataplasm.lua').unlink()
    enrich_herbs(crops, game, seen.append, lambda path: path.read_text(encoding='utf-8'))
    assert not any(e['kind'] == 'treatment-action' for e in crops[4]['medicinalEffects'][0]['evidence'])
assert item_properties(FIXTURE)['Base.LemonGrass']['foodsicknesschange'] == '-12'
print('PASS numeric properties, comments, evidence registration, external herbs and missing action evidence')
