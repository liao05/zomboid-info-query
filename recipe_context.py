"""Read-only recipe source selection and diagnostic classifications."""
import re
from pathlib import Path


def context_for(media, origin):
    media = Path(media)
    if origin == 'base':
        return {'modId':'base','branch':'base','dependencies':[],'scopeLabel':'原版 / Base game'}
    folder = media.parent
    branch = folder.name if re.fullmatch(r'\d+(?:\.\d+)*|common',folder.name,re.I) else 'legacy'
    family = folder.parent if branch != 'legacy' else folder
    values = {}
    for info in (family/'mod.info',folder/'mod.info'):
        if info.is_file():
            for line in info.read_text(encoding='utf-8-sig',errors='replace').splitlines():
                if '=' in line:
                    key,value=line.split('=',1); values[key.strip().lower()]=value.strip()
    return {'modId':values.get('id',family.name),'branch':branch,'dependencies':[v.strip() for v in values.get('require','').split(',') if v.strip()], 'scopeLabel':f"{values.get('id',family.name)} / {branch}"}


def classify(alternative):
    if alternative.get('special'):
        return 'runtime-condition'
    if 'ambiguous' in alternative.get('nameSource',''):
        return 'version-or-name-conflict'
    if not alternative.get('resolvedId'):
        return 'missing-definition-or-dependency'
    if not alternative.get('nameEn'):
        return 'missing-english'
    if not alternative.get('nameZh'):
        return 'missing-chinese'
    return 'bilingual'
