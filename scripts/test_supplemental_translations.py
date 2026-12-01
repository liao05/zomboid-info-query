import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
trans=json.loads((ROOT/'data/translations/recipes_zh_cn.json').read_text(encoding='utf-8'))
assert len(trans)==4000
def starts_with_codepoints(value, prefix):
    return [ord(c) for c in value[:len(prefix)]] == prefix
assert starts_with_codepoints(trans['Make 82 Porsche 911 Tire'], [0x5236,0x4f5c])
assert starts_with_codepoints(trans['Repair 82 Porsche 911 Tire'], [0x4fee,0x7406])
assert starts_with_codepoints(trans['Make 91 Range Rover Tire'], [0x5236,0x4f5c])
assert all(any(0x4e00<=ord(c)<=0x9fff for c in v) for v in trans.values())
for key in ['Make 82 Porsche 911 Tire','Make 91 Range Rover Tire']:
    cps=[ord(c) for c in trans[key]]
    assert cps[:2]==[0x5236,0x4f5c]
print('PASS',len(trans),'keys; verified Simplified Chinese code points')
