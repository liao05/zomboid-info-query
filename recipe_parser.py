from __future__ import annotations

import re

_START = re.compile(r"(?im)^[ \t]*(craftRecipe|recipe)[ \t]+([^\r\n{]+)")
_ITEM = re.compile(r"^[ \t]*item[ \t]+([0-9.]+)[ \t]+(.+?)[ \t]*,?$", re.I)


def _mask_comments(text):
    chars = list(text)
    i = 0
    quote = None
    while i < len(chars):
        if quote:
            if chars[i] == "\\":
                i += 2
                continue
            if chars[i] == quote:
                quote = None
            i += 1
            continue
        if chars[i] in ("\"", "'"):
            quote = chars[i]
            i += 1
            continue
        if chars[i:i + 2] in (["/", "/"], ["-", "-"]):
            while i < len(chars) and chars[i] not in ("\n", "\r"):
                chars[i] = " "
                i += 1
            continue
        if chars[i:i + 2] == ["/", "*"]:
            chars[i:i + 2] = [" ", " "]
            i += 2
            while i < len(chars) and chars[i:i + 2] != ["*", "/"]:
                if chars[i] not in ("\n", "\r"):
                    chars[i] = " "
                i += 1
            if i < len(chars):
                chars[i:i + 2] = [" ", " "]
                i += 2
            continue
        i += 1
    return "".join(chars)


def _brace_end(text, opening):
    depth = 0
    quote = None
    i = opening
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in ("\"", "'"):
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _blocks(text):
    masked = _mask_comments(text)
    starts = list(_START.finditer(masked))
    for index, match in enumerate(starts):
        kind = match.group(1).lower()
        name = match.group(2).strip().rstrip(",")
        if kind == "recipe":
            next_start = starts[index + 1].start() if index + 1 < len(starts) else len(text)
            brace = masked.find("{", match.end(), min(next_start, match.end() + 256))
            if brace < 0:
                continue
            end = _brace_end(masked, brace)
            if end is None or end >= next_start:
                continue
            yield kind, name, text[match.start():end + 1].strip(), masked[brace + 1:end]
            continue
        next_start = starts[index + 1].start() if index + 1 < len(starts) else len(text)
        brace = masked.find("{", match.end(), min(len(masked), match.end() + 256))
        if brace < 0 or brace >= next_start:
            continue
        end = _brace_end(masked, brace)
        if end is not None:
            yield kind, name, text[match.start():end + 1].strip(), masked[brace + 1:end]


def _named_block(text, name):
    pattern = re.compile(r"(?i)\b" + re.escape(name) + r"\s*\{")
    match = pattern.search(text)
    if not match:
        return ""
    opening = text.find("{", match.start(), match.end())
    end = _brace_end(text, opening)
    return text[opening + 1:end] if end is not None else ""


def _number(value):
    try:
        value = float(value)
        return int(value) if value.is_integer() else value
    except ValueError:
        return value


def _entries(section):
    result = []
    for line in section.splitlines():
        raw = line.strip().rstrip(",").strip()
        match = _ITEM.match(raw)
        if not match:
            continue
        count, expr = _number(match.group(1)), match.group(2).strip()
        mode_match = re.search(r"\bmode\s*:\s*([^ ,]+)", expr, re.I)
        mode = mode_match.group(1) if mode_match else ""
        flags_match = re.search(r"\bflags\s*\[([^]]*)\]", expr, re.I)
        mapper_match = re.search(r"\bmappers\s*\[([^]]*)\]", expr, re.I)
        flags = [v.strip() for v in flags_match.group(1).split(";") if v.strip()] if flags_match else []
        mappers = [v.strip() for v in mapper_match.group(1).split(";") if v.strip()] if mapper_match else []
        tag_groups = re.findall(r"\btags\s*\[([^]]*)\]", expr, re.I)
        tags = list(dict.fromkeys(v.strip() for group in tag_groups for v in group.split(";") if v.strip()))
        tag_only = bool(re.match(r"^tags\s*\[", expr, re.I))
        clean = re.sub(r"\bmode\s*:\s*[^ ,]+", "", expr, flags=re.I)
        clean = re.sub(r"\b(?:flags|mappers)\s*\[[^]]*\]", "", clean, flags=re.I).strip().rstrip(",")
        if tag_only:
            kind, candidates = "tag", tags
            item_id = "tags[" + ";".join(tags) + "]"
        elif clean.lower().startswith("mapper:"):
            kind, candidates = "mapper", [clean.split(":", 1)[1].strip()]
            item_id = clean
        else:
            kind = "item"
            atom = clean[1:-1] if clean.startswith("[") and clean.endswith("]") else clean
            candidates = [v.strip() for v in atom.split(";") if v.strip()]
            item_id = clean
        result.append({"count": count, "id": item_id, "kind": kind, "candidates": candidates,
                       "raw": raw, "mode": mode, "flags": flags, "mappers": mappers,
                       "tags": tags, "isTool": mode.lower() == "keep"})
    return result


def _legacy_entries(body):
    inputs, outputs, category = [], [], ""
    for line in body.splitlines():
        raw = line.strip().rstrip(",").strip()
        if not raw:
            continue
        low = raw.lower()
        directive = re.match(r'^([A-Za-z][A-Za-z0-9_]*)\s*:', raw)
        directive_key = directive.group(1).casefold() if directive else ''
        if directive_key == 'category':
            category = raw.split(":", 1)[1].strip()
            continue
        if directive_key and directive_key != 'result':
            continue
        if directive_key == 'result':
            value = raw.split(":", 1)[1].strip()
            match = re.match(r"(.+?)[ \t]*=[ \t]*([0-9.]+)$", value)
            item, count = (match.group(1).strip(), _number(match.group(2))) if match else (value, 1)
            outputs.append({"count": count, "id": item, "kind": "item", "candidates": [item], "raw": raw, "mode": "", "flags": [], "mappers": [], "tags": [], "isTool": False})
            continue
        tool = low.startswith("keep ")
        value = raw[5:].strip() if tool else raw
        match = re.match(r"^(.+?)[ \t]*=[ \t]*([0-9.]+)$", value)
        if match:
            item, count = match.group(1).strip(), _number(match.group(2))
        else:
            match = re.match(r"^([0-9.]+)[ \t]+(.+)$", value)
            item, count = (match.group(2).strip(), _number(match.group(1))) if match else (value, 1)
        if item.lower().startswith(("time:", "skillrequired:", "oncreate:", "onexectick:", "ongivexp:", "sound:", "prop1:", "prop2:", "prop3:", "canbedonefromfloor:", "needtobelearn:", "nobrokenitems:", "category:", "result:", "anim:", "is cooked:")):
            continue
        candidates = [v.strip().strip('[]') for v in re.split(r"[;/]", item) if v.strip().strip('[]')]
        inputs.append({"count": count, "id": item, "kind": "item", "candidates": candidates, "raw": raw, "mode": "keep" if tool else "", "flags": [], "mappers": [], "tags": [], "isTool": tool})
    return inputs, outputs, category


def parse_recipes(text, source, file):
    results = []
    for kind, name, raw, body in _blocks(text):
        if kind == "craftrecipe":
            inputs = _entries(_named_block(body, "inputs"))
            outputs = _entries(_named_block(body, "outputs"))
            match = re.search(r"(?im)^[ \t]*category[ \t]*=[ \t]*([^,\r\n]+)", body)
            category = match.group(1).strip() if match else ""
            props = {}
            for key in ("time", "timedAction", "Tags", "station", "sound"):
                match = re.search(r"(?im)^[ \t]*" + re.escape(key) + r"[ \t]*=[ \t]*([^,\r\n]+)", body)
                if match:
                    props[key] = match.group(1).strip()
        else:
            inputs, outputs, category = _legacy_entries(body)
            props = {}
        if inputs or outputs:
            results.append({"id": name, "nameKey": name, "kind": kind, "source": source, "file": str(file), "category": category, "inputs": inputs, "outputs": outputs, "properties": props, "raw": raw})
    return results
