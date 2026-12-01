"""Static medicinal evidence for harvested crop items. Never executes Lua."""
import json
import re
from pathlib import Path
from recipe_parser import _mask_comments, _brace_end

NUMERIC = {
    'foodsicknesschange': ('降低食物不适值', 'Reduces food sickness', -1),
    'flureduction': ('缓解感冒与流感症状', 'Relieves cold and flu symptoms', 1),
    'painreduction': ('缓解疼痛', 'Relieves pain', 1),
    'reduceinfectionpower': ('具有伤口感染相关属性', 'Has a wound-infection-related property', 1),
}
LIMIT_ZH = '游戏内作用；脚本数值不是恢复百分比。不代表通用解毒或治疗僵尸感染。'
LIMIT_EN = 'In-game effect; script values are not recovery percentages. Not a universal antidote or a cure for zombie infection.'


def item_properties(text):
    masked = _mask_comments(text)
    modules = list(re.finditer(r'(?m)^\s*module\s+([^\s{]+)', masked))
    result = {}
    for match in re.finditer(r'\bitem\s+([^\s{]+)\s*\{', masked):
        opening = masked.find('{', match.start(), match.end())
        end = _brace_end(masked, opening)
        if end is None:
            continue
        module = next((m.group(1) for m in reversed(modules) if m.start() < match.start()), 'Base')
        key = match.group(1)
        item_id = key if '.' in key else module + '.' + key
        body = masked[opening+1:end]
        fields = {}
        for prop in re.finditer(r'(?m)^\s*(\w+)\s*=\s*([^,\r\n]+)', body):
            fields[prop.group(1).casefold()] = prop.group(2).strip().strip('"')
        result[item_id] = fields
    return result


def enrich_herbs(crops, game, record_file, read_text):
    """Attach medicinalEffects and register every source read for update hashes."""
    game = Path(game)
    property_cache = {}
    tooltip_cache = {}

    def properties(media):
        media = Path(media)
        if media not in property_cache:
            found = {}
            for path in sorted((media/'scripts').rglob('*.txt')) if (media/'scripts').exists() else []:
                text = read_text(path)
                # Only effect-bearing item files need tracking; no game writes.
                if any(word in text.casefold() for word in ('tooltip', 'foodsicknesschange', 'flureduction', 'painreduction', 'reduceinfectionpower')):
                    found.update(item_properties(text))
                    record_file(path)
            property_cache[media] = found
        return property_cache[media]

    def tooltips(media):
        media = Path(media)
        if media not in tooltip_cache:
            found = {'CN': {}, 'EN': {}}
            for lang in ('EN','CH','CN'):
                path = media/'lua/shared/Translate'/lang/'Tooltip.json'
                if not path.is_file():
                    continue
                record_file(path)
                try:
                    data = json.loads(read_text(path))
                    if isinstance(data,dict):
                        found['CN' if lang in ('CN','CH') else 'EN'].update(data)
                except ValueError:
                    pass
            tooltip_cache[media] = found
        return tooltip_cache[media]

    base = Path(game)/'media'
    base_props, base_tooltips = properties(base), tooltips(base)
    for crop in crops:
        media = Path(crop.get('provenance',{}).get('media',base))
        parent = media.parent
        family = parent.parent if re.fullmatch(r'\d+(?:\.\d+)*|common', parent.name,re.I) else parent
        layers = [base] if media == base else [base,family/'common/media',family/'media',media]
        item_id = crop.get('itemId')
        props = {}; selected_media = None; tips = {'CN':{},'EN':{}}
        for layer in dict.fromkeys(layers):
            definitions = properties(layer)
            if item_id in definitions:
                props = definitions[item_id]
                selected_media = layer
            translated = tooltips(layer)
            for lang in tips:
                tips[lang].update(translated[lang])
        crop['medicinalEffects'] = []
        tooltip_key = props.get('tooltip','')
        effects = []
        for field,(zh,en,direction) in NUMERIC.items():
            try: number = float(props.get(field,'0'))
            except ValueError: continue
            if number * direction <= 0:
                continue
            effects.append({'nameZh':zh,'nameEn':en,'property':field,'value':number})
        medicinal_tooltips = {'Tooltip_LemonGrass','Tooltip_Mallow','Tooltip_BlackSage','Tooltip_Plantain','Tooltip_Comfrey','Tooltip_WildGarlic'}
        if not effects and tooltip_key not in medicinal_tooltips:
            continue
        external = props.get('canteat','').lower() == 'true'
        evidence = []
        if selected_media:
            evidence.append({'kind':'item-definition','itemId':item_id,'media':str(selected_media),'tooltip':tooltip_key})
        if external:
            action = {'Base.Plantain':('ISPlantainCataplasm.lua','setPlantainFactor'), 'Base.Comfrey':('ISComfreyCataplasm.lua','setComfreyFactor'), 'Base.WildGarlic2':('ISGarlicCataplasm.lua','setGarlicFactor')}.get(item_id)
            verified_action = False
            if action and selected_media == base:
                path=base/'lua/shared/TimedActions'/action[0]
                if path.is_file() and action[1] in read_text(path):
                    record_file(path)
                    evidence.append({'kind':'treatment-action','path':str(path),'method':action[1]})
                    verified_action=True
            usage_zh = '先制作药膏，再在健康面板外用；原料不可直接食用' if verified_action else '原料标记不可食用；加工与外用方法需核对对应MOD'
            usage_en = 'Craft a poultice and apply via the health panel; do not eat the raw herb' if verified_action else 'Marked non-edible; verify processing and application in the source MOD'
        else:
            usage_zh='食用；具体效果随食用份量及游戏逻辑变化'
            usage_en='Consume; effect depends on portion and game logic'
        description_zh = tips['CN'].get(tooltip_key,'')
        description_en = tips['EN'].get(tooltip_key,'')
        crop['medicinalEffects'].append({'itemId':item_id,'nameZh':description_zh or '；'.join(e['nameZh'] for e in effects),'nameEn':description_en or '; '.join(e['nameEn'] for e in effects),'usageZh':usage_zh,'usageEn':usage_en,'attributes':effects,'limitsZh':LIMIT_ZH,'limitsEn':LIMIT_EN,'evidence':evidence,'source':'game/mod-data'})
