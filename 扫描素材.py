# -*- coding: utf-8 -*-
"""
外部提示词扫描器 —— 扫描「素材」下的四个文件夹，生成 素材索引.json

    素材\\质量词\\*.txt       一个文件一条
    素材\\正面提示词\\*.txt   一个文件一条
    素材\\优胜组合\\*.txt     一个文件一条
    素材\\负面提示词\\*.txt   一个文件一条

    python 扫描素材.py            扫一次
    python 扫描素材.py --watch    常驻，每 5 秒

素材根目录可以在 素材路径.json 里改：
    {"root": "素材"}
不放这个文件就用程序目录下的 素材\\。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


GROUPS = [
    ("quality", "质量词"),
    ("positive", "正面提示词"),
    ("winner", "优胜组合"),
    ("negative", "负面提示词"),
]


def material_root() -> Path:
    cfg = ROOT / "素材路径.json"
    if cfg.exists():
        try:
            j = json.loads(cfg.read_text(encoding="utf-8-sig"))
            r = (j.get("root") or "").strip()
            if r:
                p = ROOT / r
                if p.exists():
                    return p
                print(f"  ! 素材路径.json 指向的目录不存在：{r}")
        except Exception as e:
            print("  ! 素材路径.json 读不了：", e)
    return ROOT / "素材"


def read_one(p: Path) -> str:
    try:
        raw = p.read_text(encoding="utf-8-sig", errors="replace")
    except Exception:
        return ""
    lines = [x.strip() for x in raw.splitlines()
             if x.strip() and not x.strip().startswith("#")]
    return ", ".join(lines)


def scan():
    base = material_root()
    out = {"root": base.name, "ts": int(time.time() * 1000), "groups": {}}
    for key, label in GROUPS:
        folder = base / label
        files = []
        by_text = {}
        if folder.exists():
            for p in sorted(folder.glob("*.txt")):
                txt = read_one(p)
                item = {
                    "name": p.stem,
                    "file": p.name,
                    "text": txt,
                    "kb": round(p.stat().st_size / 1024, 1),
                    "mtime": int(p.stat().st_mtime * 1000),
                    "empty": (not txt.strip()),
                    "dup": False,
                    "dupOf": "",
                }
                if item["empty"]:
                    files.append(item)
                    continue
                # 内容去重：后面的标记为重复
                if txt in by_text:
                    item["dup"] = True
                    item["dupOf"] = by_text[txt]
                else:
                    by_text[txt] = item["name"]
                files.append(item)
        uniq = len([f for f in files if not f["empty"] and not f["dup"]])
        out["groups"][key] = {
            "label": label,
            "folder": folder.name,
            "files": files,
            "count": len(files),
            "unique": uniq,
            "empty": len([f for f in files if f["empty"]]),
            "dup": len([f for f in files if f.get("dup")]),
        }
    return out


def write(data):
    txt = json.dumps(data, ensure_ascii=False)
    targets = [ROOT / "素材索引.json"]
    for t in targets:
        try:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text(txt, encoding="utf-8")
        except Exception as e:
            print("  写不了", t, e)


def summary(d):
    print("素材根目录:", d["root"])
    for key, label in GROUPS:
        g = d["groups"][key]
        extra = []
        if g.get("empty"): extra.append(f"空 {g['empty']}")
        if g.get("dup"):   extra.append(f"重复 {g['dup']}")
        tag = ("（" + " · ".join(extra) + "）") if extra else ""
        print(f"  {label:<8}{g.get('unique', len(g['files'])):>3} 个有效{tag}")


def once(verbose=True):
    d = scan()
    write(d)
    if verbose:
        summary(d)
    return d


def sig(d):
    return tuple((k, len(v["files"]),
                  tuple(f["mtime"] for f in v["files"]))
                 for k, v in d["groups"].items())


def watch(interval=5):
    last = None
    while True:
        try:
            d = scan()
            s = sig(d)
            if s != last:
                write(d)
                print(f"[{time.strftime('%H:%M:%S')}] 已更新 " +
                      " ".join(f"{lab}{len(d['groups'][k]['files'])}"
                               for k, lab in GROUPS))
                last = s
        except Exception as e:
            print("错误:", e)
        time.sleep(interval)


if __name__ == "__main__":
    if "--watch" in sys.argv:
        once()
        watch()
    else:
        once()
