"""Rebuild the Prompt Assistant tag menu from its bundled source data."""
import json
from pathlib import Path
BASE=Path(__file__).resolve().parent
def groups(node,path=()):
    if all(isinstance(value,str) for value in node.values()):
        choices=[]
        seen=set()
        for chinese,english in node.items():
            normalized=' '.join(english.replace('_',' ').split())
            if normalized and normalized.lower() not in seen:
                choices.append({'zh':chinese,'en':normalized})
                seen.add(normalized.lower())
        yield '/'.join(path),choices
    else:
        for name,sub in node.items():
            if path or name!='wan':
                yield from groups(sub,(*path,name))
if __name__=='__main__':
    raw=json.loads((BASE/'third_party/tag_presets/tags.json').read_text('utf-8-sig'))
    (BASE/'tag_presets.js').write_text('// Source and license: third_party/tag_presets/\nwindow.TAG_PRESETS = '+json.dumps(dict(groups(raw)),ensure_ascii=False,indent=2)+';\n','utf-8')
