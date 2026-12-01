from __future__ import annotations

import re
from pathlib import Path


def _read(path: Path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def _simplified(text: str):
    if not text or not hasattr(__import__("ctypes"), "WinDLL"):
        return text
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = kernel.LCMapStringEx
    convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_int,
                        ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t]
    convert.restype = ctypes.c_int
    output = ctypes.create_unicode_buffer(max(2, len(text) * 3))
    size = convert("zh-CN", 0x02000000, text, len(text), output, len(output), None, None, 0)
    return output.value if size else text


def _preferred_names(values):
    values = values or {}
    chinese = values.get("CN") or values.get("ZH") or values.get("CH") or ""
    return {"zh": _simplified(chinese), "en": values.get("EN", "")}


def _item_localized(entry, table):
    for item in entry.get("candidates") or [entry.get("id", "")]:
        short = item.rsplit(".", 1)[-1]
        for key in (item, "Base." + short, short):
            if key in table:
                return table[key]
    return {}

_TAG_NAMES = {
    "base:sharpknife": ("锋利刀具", "Sharp knife"),
    "base:scissors": ("剪刀", "Scissors"),
    "base:leathercrudetannedlarge": ("大型粗鞣皮革", "Large crude-tanned leather"),
    "base:leatherfurtannedlarge": ("大型毛皮鞣制革", "Large fur-tanned leather"),
    "base:leathercrudetannedmedium": ("中型粗鞣皮革", "Medium crude-tanned leather"),
    "base:leatherfurtannedmedium": ("中型毛皮鞣制革", "Medium fur-tanned leather"),
    "base:leathercrudetannedsmall": ("小型粗鞣皮革", "Small crude-tanned leather"),
    "base:leatherfurtannedsmall": ("小型毛皮鞣制革", "Small fur-tanned leather"),
    "base:saw": ("锯子", "Saw"),
    "base:smallsaw": ("小锯", "Small saw"),
    "base:crudesaw": ("简易锯", "Crude saw"),
    "base:pliers": ("钳子", "Pliers"),
    "base:weldingmask": ("焊接面罩", "Welding mask"),
    "base:smithinghammer": ("锻造锤", "Smithing hammer"),
    "base:tongs": ("火钳", "Tongs"),
    "base:metalworkingpunch": ("金属冲头", "Metalworking punch"),
    "base:smallpunch": ("小冲头", "Small punch"),
    "base:headingtool": ("铆头工具", "Heading tool"),
    "base:masonstrowel": ("泥瓦抹子", "Mason's trowel"),
    "base:sewingneedle": ("缝衣针", "Sewing needle"),
    "base:awl": ("锥子", "Awl"),
    "base:charcoal": ("木炭", "Charcoal"),
    "base:log": ("原木", "Log"),
    "base:startfire": ("点火材料", "Fire starter"),
    "base:concrete": ("混凝土", "Concrete"),
    "base:leathercrude": ("粗鞣皮革", "Crude-tanned leather"),
    "base:leatherfur": ("毛皮鞣制革", "Fur-tanned leather"),
}

_STATION_NAMES = {
    "PrimitiveForge": ("简易锻造炉", "Primitive forge"),
    "Forge": ("锻造炉", "Forge"),
    "AdvancedForge": ("高级锻造炉", "Advanced forge"),
    "PrimitiveFurnace": ("简易熔炉", "Primitive furnace"),
    "Furnace": ("熔炉", "Furnace"),
    "AdvancedFurnace": ("高级熔炉", "Advanced furnace"),
    "KilnSmall": ("小型窑炉", "Small kiln"),
    "KilnLarge": ("大型窑炉", "Large kiln"),
    "DomeKiln": ("穹顶窑", "Dome kiln"),
    "ChoppingBlock": ("砍伐木墩", "Chopping block"),
    "DryingRackGrain": ("谷物晾晒架", "Grain drying rack"),
    "DryingRackHerb": ("草药晾晒架", "Herb drying rack"),
    "Weaving": ("织布机", "Loom"),
    "SpinningWheel": ("纺车", "Spinning wheel"),
    "PotteryBench": ("制陶工作台", "Pottery bench"),
    "PotteryWheel": ("陶轮", "Pottery wheel"),
    "HandPress": ("手压机", "Hand press"),
    "MetalBandsaw": ("金属带锯", "Metal bandsaw"),
    "StandingDrillPress": ("立式钻床", "Standing drill press"),
    "Grindstone": ("磨刀石", "Grindstone"),
    "Toaster": ("烤面包机", "Toaster"),
    "CoffeeMachine": ("咖啡机", "Coffee machine"),
    "Stone_Mill": ("石磨", "Stone mill"),
    "Stone_Quern": ("手磨石磨", "Stone quern"),
    "ChurnBucket": ("搅乳桶", "Churn bucket"),
    "Heckling": ("梳麻台", "Heckling comb"),
    "Rippling": ("打麻台", "Rippling comb"),
    "Scutching": ("剥麻板", "Scutching board"),
}


def _block_end(text: str, opening: int):
    depth = 0
    for pos in range(opening, len(text)):
        if text[pos] == "{":
            depth += 1
        elif text[pos] == "}":
            depth -= 1
            if depth == 0:
                return pos
    return None


def _blocks(text: str, pattern: re.Pattern):
    for match in pattern.finditer(text):
        opening = text.find("{", match.start(), match.end())
        if opening < 0:
            continue
        end = _block_end(text, opening)
        if end is not None:
            yield match, text[opening + 1:end]


def build_item_tags(media: Path, translations: dict):
    scripts = media / "scripts"
    members: dict[str, dict[str, dict]] = {}
    pattern = re.compile(r"(?im)^\s*item\s+([A-Za-z0-9_.-]+)\s*\{")
    if not scripts.is_dir():
        return members
    for path in scripts.rglob("*.txt"):
        text = _read(path)
        modules = [(m.start(), m.group(1)) for m in re.finditer(r"(?im)^\s*module\s+([A-Za-z0-9_.-]+)", text)]
        for match, body in _blocks(text, pattern):
            module = next((name for pos, name in reversed(modules) if pos < match.start()), "Base")
            short = match.group(1)
            item_id = short if "." in short else f"{module}.{short}"
            tag_match = re.search(r"(?im)^\s*Tags\s*=\s*([^,\r\n]+)", body)
            if not tag_match:
                continue
            localized = _preferred_names(_item_localized({"candidates": [item_id], "id": item_id}, translations))
            item = {"id": item_id, "nameZh": localized["zh"], "nameEn": localized["en"]}
            for tag in (v.strip().lower() for v in tag_match.group(1).split(";") if v.strip()):
                members.setdefault(tag, {})[item_id] = item
    return members


def build_workstations(media: Path):
    scripts = media / "scripts"
    result: dict[str, dict[str, str]] = {}
    if not scripts.is_dir():
        return result
    entity_pattern = re.compile(r"(?im)^\s*entity\s+([A-Za-z0-9_.-]+)\s*\{")
    component_pattern = re.compile(r"(?im)^\s*component\s+CraftBench\s*\{")
    for path in scripts.rglob("*.txt"):
        text = _read(path)
        for match, body in _blocks(text, entity_pattern):
            entity_id = match.group(1)
            for component, component_body in _blocks(body, component_pattern):
                group_match = re.search(r"(?im)^\s*Recipes\s*=\s*([^,\r\n]+)", component_body)
                if not group_match:
                    continue
                for group in (value.strip() for value in group_match.group(1).split(";") if value.strip()):
                    entity_group = {"Forge_Primitive_Forge": "PrimitiveForge", "Advanced_Forge": "AdvancedForge", "Kiln_Small": "KilnSmall", "Kiln_Large": "KilnLarge", "Dome_Kiln": "DomeKiln", "Primitive_Furnace": "PrimitiveFurnace", "Smelting_Furnace": "Furnace", "Blast_Furnace": "AdvancedFurnace"}.get(entity_id, group)
                    zh, en = _STATION_NAMES.get(entity_group, ("工作站（名称待核对）", entity_id.replace("_", " ")))
                    result.setdefault(group, {})[entity_id] = {"id": entity_id, "nameZh": zh, "nameEn": en, "file": str(path), "group": group}
    return result


def attach_recipe_requirements(recipe: dict, tag_members: dict, workstations: dict):
    inputs = recipe.get("inputs", [])
    for entry in inputs:
        if entry.get("kind") != "tag":
            continue
        entry["tagRole"] = "tool" if entry.get("isTool") else "material"
        details = []
        for tag in entry.get("tags", []):
            zh, en = _TAG_NAMES.get(tag.lower(), ("物品标签", "Item tag"))
            items = sorted(tag_members.get(tag.lower(), {}).values(), key=lambda item: (item["nameEn"].casefold(), item["id"].casefold()))
            details.append({"id": tag, "nameZh": zh, "nameEn": en, "memberCount": len(items), "members": items[:8]})
        entry["tagDetails"] = details
    properties = recipe.get("properties", {})
    groups = [value.strip() for value in properties.get("Tags", "").split(";") if value.strip()]
    stations = {}
    for group in groups:
        if group in {"AnySurfaceCraft", "InHandCraft", "CanBeDoneFromFloor"}:
            continue
        for key, station in workstations.get(group, {}).items():
            stations[key] = station
    recipe["workstations"] = list(stations.values())
    locations = []
    if "AnySurfaceCraft" in groups:
        locations.append({"nameZh": "任意表面均可制作", "nameEn": "Any surface"})
    if "InHandCraft" in groups:
        locations.append({"nameZh": "手持制作", "nameEn": "In hand"})
    if "CanBeDoneFromFloor" in groups:
        locations.append({"nameZh": "可从地面取材制作", "nameEn": "Can be done from floor"})
    if not stations and not locations:
        locations.append({"nameZh": "未指定专用工作台", "nameEn": "No dedicated workstation specified"})
    recipe["craftLocations"] = locations
