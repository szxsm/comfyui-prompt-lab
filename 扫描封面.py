# -*- coding: utf-8 -*-
"""封面扫描：同时把图片复制到 ComfyUI 静态目录"""
from pathlib import Path
import json, shutil

ROOT = Path(__file__).resolve().parent
COVER = ROOT / "封面"
STATIC = ROOT
OUT = STATIC / "covers"

EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def main():
    COVER.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    src = [p for p in sorted(COVER.iterdir()) if p.is_file() and p.suffix.lower() in EXTS]

    # 1) 清掉静态目录里源已经删掉的文件，再全量复制
    keep = {p.name for p in src}
    for old in OUT.iterdir():
        if old.is_file() and old.name not in keep:
            try:
                old.unlink()
            except Exception:
                pass
    copied = 0
    for p in src:
        dst = OUT / p.name
        try:
            if not dst.exists() or dst.stat().st_size != p.stat().st_size or \
               dst.stat().st_mtime < p.stat().st_mtime:
                shutil.copy2(p, dst)
                copied += 1
        except Exception as e:
            print("  复制失败", p.name, e)

    # 2) 写清单
    files = [{"name": p.name, "kb": round(p.stat().st_size / 1024)} for p in src]
    ver = int(max([p.stat().st_mtime for p in src], default=0))
    data = {"files": files, "count": len(files), "v": ver}
    txt = json.dumps(data, ensure_ascii=False)
    for t in (ROOT / "covers.json", STATIC / "covers.json"):
        t.write_text(txt, encoding="utf-8")

    print(f"封面 {len(files)} 张（新复制 {copied}）")
    for f in files:
        print(f"  {f['name']}  {f['kb']} KB")
    print(f"静态目录: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
