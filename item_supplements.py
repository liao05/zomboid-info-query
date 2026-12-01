"""Independent item-name supplements; never replace installed translations."""
import json
from pathlib import Path


def load_item_supplements(root):
    path = Path(root) / 'data/translations/items_zh_cn.json'
    explicit = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    recipes = Path(root) / 'data/translations/recipes_zh_cn.json'
    suggestions = {}
    if recipes.exists():
        mapping = json.loads(recipes.read_text(encoding='utf-8'))
        # A craft recipe's exact English target can supply a matching item label.
        # Require an equally clear Chinese action; keep disagreement unresolved.
        for english, chinese in mapping.items():
            english = english.strip()
            chinese = chinese.strip()
            if english.startswith('Make ') and chinese.startswith('制作'):
                key = english[5:].strip()
                value = chinese[2:].strip()
                if key and value:
                    suggestions.setdefault(key, set()).add(value)
    inferred = {key: next(iter(values)) for key, values in suggestions.items() if len(values) == 1}
    return {**inferred, **explicit}


def apply_item_supplement(alternative, mapping):
    if alternative.get('nameZh'):
        return alternative
    english = alternative.get('nameEn', '').strip()
    if english and any(0x4E00 <= ord(c) <= 0x9FFF for c in english):
        alternative['nameZh'] = english
        alternative['nameSourceZh'] = 'source-chinese'
        return alternative
    value = mapping.get(alternative.get('resolvedId', '')) or mapping.get(alternative.get('id', '')) or mapping.get(english)
    if value:
        alternative['nameZh'] = value
        alternative['nameSourceZh'] = 'tool-supplement'
        alternative['status'] = 'bilingual' if alternative.get('nameEn') else 'missing-en'
    return alternative
