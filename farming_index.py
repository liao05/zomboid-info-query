"""Read-only farming configuration indexer.

The scanner deliberately parses Lua source text; it never imports or executes Lua.
It emits data/crops.json and data/farming_state.json only.
"""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from recipe_index import source_roots
from app_paths import scanner_fingerprint, write_json

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ASSIGN = re.compile(r'''(?m)^[ \t]*([A-Za-z_][\w.]*(?:\[["'][^"']+["']\])?(?:\.[A-Za-z_][\w]*)*)[ \t]*=[ \t]*''')


def _sha(path: Path):
    h = hashlib.sha256()
    try:
        with path.open('rb') as f:
            for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
        return h.hexdigest()
    except OSError: return None


def _read(path):
    try: return path.read_text(encoding='utf-8-sig', errors='replace')
    except OSError: return ''


def _strip_comments(s):
    return re.sub(r"--(?!\[\[)[^\r\n]*", '', s)


def _literal(s, pos=0):
    """Parse a conservative Lua literal, returning (value,next,dynamic)."""
    n=len(s)
    while pos<n and s[pos].isspace(): pos+=1
    if pos>=n: return None,pos,True
    if s[pos] in "'\"":
        q=s[pos]; i=pos+1; out=''
        while i<n:
            if s[i]=='\\' and i+1<n:
                out += {'n':'\n','r':'\r','t':'\t'}.get(s[i+1],s[i+1]); i+=2; continue
            if s[i]==q: return out,i+1,False
            out+=s[i]; i+=1
        return out,i,True
    if s[pos]=='{':
        obj={}; arr=[]; i=pos+1; dynamic=False
        while i<n:
            while i<n and (s[i].isspace() or s[i]==','): i+=1
            if i<n and s[i]=='}': return (obj if obj else arr),i+1,dynamic
            key=None
            start=i
            if i<n and s[i]=='[':
                j=s.find(']',i+1)
                if j<0: return None,n,True
                key,_,d=_literal(s,i+1); dynamic |= d; i=j+1
                while i<n and s[i].isspace(): i+=1
                if i<n and s[i]=='=': i+=1
            else:
                m=_IDENT.match(s,i)
                if m:
                    k=m.group(); j=m.end()
                    while j<n and s[j].isspace(): j+=1
                    if j<n and s[j]=='=': key=k; i=j+1
            val,i2,d=_literal(s,i); dynamic |= d
            if i2<=i: return None,n,True
            i=i2
            if key is None: arr.append(val)
            else: obj[str(key)]=val
        return None,n,True
    m=re.match(r"[-+]?\d+(?:\.\d+)?",s[pos:])
    if m:
        raw=m.group(); return (float(raw) if '.' in raw else int(raw)),pos+len(raw),False
    for word,val in (('true',True),('false',False),('nil',None)):
        if s.startswith(word,pos): return val,pos+len(word),False
    end=pos; depth=0; quote=None
    while end<n:
        ch=s[end]
        if quote:
            if ch==quote and (end==0 or s[end-1]!='\\\\'): quote=None
        elif ch in "'\"": quote=ch
        elif ch in '([': depth+=1
        elif ch in ')]': depth=max(0,depth-1)
        elif depth==0 and ch in ',}\r\n': break
        end+=1
    return {'unsupportedLua':s[pos:end].strip()},max(end,pos+1),True


def parse_lua_literals(text):
    """Return safe top-level assignments and table literals; dynamic values are flagged."""
    text=_strip_comments(text); result={}
    for m in _ASSIGN.finditer(text):
        value,end,dyn=_literal(text,m.end())
        key=re.sub(r'''\[["']([^"']+)["']\]''', r'.\1', m.group(1))
        result[key]={'value':value,'dynamic':dyn}
    return result


def _walk_tables(value, path=()):
    if isinstance(value,dict):
        yield path,value
        for k,v in value.items(): yield from _walk_tables(v,path+(str(k),))
    elif isinstance(value,list):
        for i,v in enumerate(value): yield from _walk_tables(v,path+(str(i),))


def _find_files(media):
    roots=[]
    for base in (media/'lua'/'server', media/'lua'/'shared', media/'lua'/'client'):
        if base.is_dir():
            for p in base.rglob('*'):
                if p.is_file() and 'farming' in str(p.parent).casefold() and p.suffix.lower()=='.lua': roots.append(p)
    # Some game versions put farming configs directly under lua.
    for p in (media/'lua').glob('**/*') if (media/'lua').is_dir() else ():
        if p.is_file() and p.suffix.lower()=='.lua' and ('farming' in p.name.casefold() or 'farming' in str(p.parent).casefold()): roots.append(p)
    return sorted(set(roots),key=lambda p:str(p).casefold())


def _pick(d,*names):
    if not isinstance(d,dict): return None
    low={str(k).casefold():v for k,v in d.items()}
    for n in names:
        if n.casefold() in low:return low[n.casefold()]
    return None


def _crop_records(obj,path,source,dynamic=False):
    out=[]
    for p,t in _walk_tables(obj):
        name=_pick(t,'seedName','seedType','cropName','plantName','name','type')
        if not isinstance(name,str) or not any(k.casefold() in {str(x).casefold() for x in t} for k in ('timeToGrow','minVegetable','maxVegetable','vegetableName','seedName','cropName')): continue
        rec={'id':name,'nameEn':name,'nameZh':'','source':source,'sourcePath':path,'sourceTable':'.'.join(p), 'dynamic':dynamic, 'diseases':[], 'uses':[]}
        fields={}
        for key, aliases in {'sowMonth':('sowMonth','plantMonth','bestMonth'),'bestMonth':('bestMonth','optimalMonth'),'riskMonths':('riskMonth','riskMonths'),'badMonths':('badMonths','badMonth'),'timeToGrow':('timeToGrow',),'stages':('stages','growthStages'),'mature':('mature','matureStage'),'harvest':('harvestLevel','harvest','harvestStage'),'fullGrown':('fullGrown','fullGrownStage'),'water':('waterLvl','water','waterRequirement','minWater'),'cold':('coldHardy','cold','coldDamage','minTemperature'),'treatments':('treatments','diseaseTreatments','cure','cures'),'uses':('uses','use','harvestUses','vegetableName')}.items():
            v=_pick(t,*aliases)
            if v is not None: fields[key]=v
        rec.update(fields)
        rec['uses']=[]
        disease_value = _pick(t,'diseases','disease','plantDiseases')
        if isinstance(disease_value,dict):
            for disease_id, treatment in disease_value.items():
                rec['diseases'].append({'id':str(disease_id),'nameZh':'','nameEn':str(disease_id),'treatmentZh':'','treatmentEn':str(treatment) if isinstance(treatment,str) else '', 'itemId':None,'evidence':path})
        elif isinstance(disease_value,list):
            rec['diseases']=[{'id':str(x),'nameZh':'','nameEn':str(x),'treatmentZh':'','treatmentEn':'','itemId':None,'evidence':path} for x in disease_value]
        use_value = _pick(t,'uses','use','harvestUses')
        if isinstance(use_value,list): rec['uses']=[{'nameZh':'','nameEn':str(x)} for x in use_value if isinstance(x,(str,int,float))]
        elif isinstance(use_value,str): rec['uses']=[{'nameZh':'','nameEn':use_value}]
        if 'timeToGrow' not in rec: rec['growthTimeAvailable']=False
        else: rec['growthTimeAvailable']=not dynamic
        out.append(rec)
    return out


def _resolve_names(records, roots):
    try:
        from item_resolver import build_catalog
        cat=build_catalog(roots)
        for r in records:
            x=cat.resolve_id(r.get('itemId') or r['id'], r.get('provenance',{}).get('media'), module='Base')
            r['nameZh']=x.get('nameZh',''); r['nameEn']=x.get('nameEn') or r['nameEn']; r['nameSource']=x.get('nameSource')
    except Exception: pass


def _recipe_links(records,data_dir):
    path=Path(data_dir)/'recipes.json'; links=[]
    try: index=json.loads(path.read_text(encoding='utf-8'))
    except Exception:return links
    recipes=index.get('recipes',[]) if isinstance(index,dict) else []
    ids={r['id'] for r in records}
    for crop in records:
        needles={str(x) for x in [crop.get('itemId'),*(crop.get('seedIds') or [])] if x}
        needles |= {x if '.' in x else 'Base.'+x for x in list(needles)}
        for recipe in recipes:
            for side in ('inputs','outputs'):
                for item in recipe.get(side,[]) or []:
                    cand=[item.get('id','')]+[a.get('id','') for a in item.get('alternatives',[]) if isinstance(a,dict)]
                    for tag in item.get('tagDetails',[]) or []:
                        cand.extend(member.get('resolvedId') or member.get('id','') for member in tag.get('members',[]) or [])
                    for member in (item.get('tagMembers',[]) or []) + (item.get('candidates',[]) or []):
                        cand.append(member.get('resolvedId') or member.get('id','') if isinstance(member,dict) else str(member))
                    cand += [a.get('resolvedId','') for a in item.get('alternatives',[]) if isinstance(a,dict)]
                    if any(x in needles for x in cand): links.append({'cropId':crop['id'],'cropSource':crop['source'],'recipeId':recipe.get('id'),'nameZh':recipe.get('nameZh',''),'nameEn':recipe.get('nameEn',''),'side':side,'itemIds':sorted(set(cand)&needles),'source':recipe.get('source')})
    return links


def scan(game, workshop, user_mods, data_dir, *, mod_paths=()):
    data_dir=Path(data_dir); data_dir.mkdir(parents=True,exist_ok=True)
    roots=source_roots(Path(game),workshop,user_mods,mod_paths=mod_paths); files=[]; records=[]; errors=[]
    for label,media,origin in roots:
        for p in _find_files(Path(media)):
            files.append({'path':str(p),'source':label,'origin':origin,'sha256':_sha(p),'size':p.stat().st_size})
            try:
                vals=parse_lua_literals(_read(p))
                # Merge literal field assignments onto their declared crop table.
                for key,entry in list(vals.items()):
                    if '.props.' not in key: continue
                    tail=key.split('.props.',1)[1]
                    if '.' not in tail: continue
                    crop_key,field=tail.split('.',1); parent=key.split('.props.',1)[0]+'.props.'+crop_key
                    if isinstance(vals.get(parent,{}).get('value'),dict):
                        vals[parent]['value'][field]=entry['value']; vals[parent]['dynamic'] |= entry['dynamic']
                for key,entry in vals.items():
                    found=_crop_records(entry['value'],str(p),label,entry['dynamic'])
                    for crop in found:
                        if '.props.' not in key: continue
                        crop['id']=key.split('.props.',1)[1].split('.')[0]
                        crop['sourceTable']=key
                        crop['raw']=entry['value']
                        crop['itemId']=_pick(entry['value'],'vegetableName','seedName')
                        crop['seedIds']=_pick(entry['value'],'seedTypes') or [_pick(entry['value'],'seedName')]
                        crop['provenance']={'media':str(media),'origin':origin,'branch':Path(media).parent.name}
                    records += found if '.props.' in key else [c for c in found if key in ('Plants','Farming')]
            except Exception as exc: errors.append({'path':str(p),'error':str(exc)})
    _resolve_names(records,roots)
    growth_evidence=[str(Path(game)/'media/lua/server/Farming'/n) for n in ('farming_vegetableconf.lua','SPlantGlobalObject.lua','SFarmingSystem.lua')]
    logic='\n'.join(_read(Path(p)) for p in growth_evidence)
    verified=all(x in logic for x in ('randomGrowthOffset','FarmingSpeedNew','nbOfGrow = 0','nbOfGrow = luaObject.nbOfGrow + 1','nbOfGrow >= prop.harvestLevel'))
    for crop in records:
        crop['growth']={'available':False,'evidence':growth_evidence,'note':'Duration unavailable unless the installed generic growth schedule is verified.'}
        if verified and crop.get('provenance',{}).get('origin')=='base' and isinstance(crop.get('timeToGrow'),(int,float)):
            t=crop['timeToGrow']; growth={'available':True,'stageHours':t,'sandboxSpeed':1,'randomOffsetHours':[-12,12],'evidence':growth_evidence,'formula':'stage * timeToGrow / 24 / FarmingSpeedNew','note':'Ideal default-speed days; each stage has random offset and water/disease penalties; crop-specific runtime overrides are unsupported.'}
            for field in ('mature','harvest','fullGrown'):
                if isinstance(crop.get(field),(int,float)): growth[field+'Days']=crop[field]*t/24
            crop['growth']=growth
    links=_recipe_links(records,data_dir)
    # Keep deterministic de-duplicated crop records, preserving evidence paths.
    uniq={}
    for r in records: uniq.setdefault((r['source'],r['id']),r)
    records=list(uniq.values())
    now=datetime.now(timezone.utc).isoformat()
    disease_path=Path(game)/'media/lua/client/Farming/CFarming_Interact.lua'
    disease_text=_read(disease_path)
    diseases=[]
    for ident,zh,item,treatment in [('Mildew','霉病','Milk','牛奶'),('Aphids','蚜虫','GardeningSprayAphids','蚜虫喷剂'),('Flies','蝇害','Cigarettes','香烟'),('Slugs','蛞蝓','SlugRepellent','驱蛞蝓剂')]:
        if ident.lower() in disease_text.lower() and item in disease_text:
            diseases.append({'id':ident.lower(),'nameEn':ident,'nameZh':zh,'itemId':'Base.'+({'Milk':'GardeningSprayMilk','Cigarettes':'GardeningSprayCigarettes'}.get(item,item)),'treatmentEn':'Apply '+({'Milk':'milk spray','Cigarettes':'cigarette spray'}.get(item,item)),'treatmentZh':'使用'+({'Milk':'牛奶喷剂','Cigarettes':'香烟喷剂'}.get(item,treatment)),'evidence':str(disease_path)})
    for crop in records:
        crop['diseases']=diseases
        related = {l['recipeId']: l for l in links if l['cropId']==crop['id'] and l.get('cropSource')==crop['source'] and l['side']=='inputs'}
        crop['uses'] += [{'nameZh':l.get('nameZh') or '配方：'+str(l['recipeId']), 'nameEn':l.get('nameEn') or 'Recipe: '+str(l['recipeId'])} for l in related.values()]
        raw = crop.get('raw', {})
        crop['water'] = {'initial':raw.get('waterNeeded'), 'growthMinimum':raw.get('waterLvl'), 'maximum':raw.get('waterLvlMax')}
        crop['diseaseNote'] = '原版治疗规则；MOD动态覆盖需游戏内核对 / Base-game treatments; MOD runtime overrides require verification'
    from herbal_effects import enrich_herbs
    known_paths = {entry['path'] for entry in files}
    def record_herb_source(path):
        if str(path) not in known_paths:
            known_paths.add(str(path))
            files.append({'path':str(path), 'source':'草药作用依据 / Herbal evidence', 'origin':'herbal-evidence', 'sha256':_sha(path), 'size':path.stat().st_size})
    enrich_herbs(records, game, record_herb_source, _read)
    crops={'schemaVersion':1,'generatedAt':now,'crops':records,'diseases':diseases,'recipeLinks':links,'sources':files,'limits':{'dynamicValues':'unsupported Lua expressions are retained as dynamic=true','growthFormula':'only verified base generic schedule: ideal default-speed durations, raw values retained','scanScope':'lua Farming directories only; installed sources do not imply enabled mods'}}
    state={'schemaVersion':1,'generatedAt':now,'scanner':'farming_index.py','inputs':files,'stats':{'files':len(files),'crops':len(records),'recipeLinks':len(links),'errors':len(errors)},'errors':errors,'diff':{'added':0,'removed':0,'changed':0},'limits':crops['limits']}
    try: old=json.loads((data_dir/'farming_state.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): old={}
    old_hash={x['path']:x.get('sha256') for x in old.get('inputs',[]) if isinstance(x,dict) and 'path' in x}
    new_hash={x['path']:x.get('sha256') for x in files}
    state['diff']={'added':len(new_hash.keys()-old_hash.keys()),'removed':len(old_hash.keys()-new_hash.keys()),'changed':sum(old_hash[p]!=new_hash[p] for p in new_hash.keys()&old_hash.keys()),'unchanged':sum(old_hash[p]==new_hash[p] for p in new_hash.keys()&old_hash.keys())}
    state['scannerSha256']=scanner_fingerprint('farming_index.py')
    state['modSourceCount']=len(roots)-1
    state['parameters']={'game':str(game),'workshop':[str(p) for p in workshop] if isinstance(workshop,(list,tuple)) else str(workshop),'userMods':[str(p) for p in user_mods] if isinstance(user_mods,(list,tuple)) else str(user_mods),'modPaths':[str(p) for p in mod_paths],'dataDir':str(data_dir)}
    state['recipeIndex']={'path':str(data_dir/'recipes.json'),'sha256':_sha(data_dir/'recipes.json'),'readOnly':True}
    write_json(data_dir/'crops.json', crops)
    write_json(data_dir/'farming_state.json', state)
    return state
