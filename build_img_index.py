"""Build a filename lookup for the optional local image-path repair tool."""
from collections import defaultdict
from pathlib import Path
import json
from portable import configured_path, ROOT
if __name__=='__main__':
    comfy=configured_path('comfy_root')
    if not comfy or not (comfy/'output').is_dir():raise SystemExit('请先在 connection.json 配置 comfy_root，并检查 output 目录。')
    base=comfy/'output';index=defaultdict(list)
    for f in base.rglob('*'):
        if f.is_file() and f.suffix.lower() in {'.jpg','.jpeg','.png','.webp'}:
            parent=f.parent.relative_to(base).as_posix()
            index[f.name].append('' if parent=='.' else parent)
    (ROOT/'img_index.json').write_text(json.dumps(index,ensure_ascii=False),'utf-8')
    print(len(index),'个文件名')
