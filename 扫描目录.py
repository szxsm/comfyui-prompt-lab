# -*- coding: utf-8 -*-
"""
提示词实验台 · 目录清单生成器
生成 dirs.json，供页面「📁 程序目录与文件」面板使用。

结构（页面要求）：
{
  "dirs": [ {label, path, exists, files, bytes, latest} ],
  "ts": 毫秒时间戳
}

用法：
    python 扫描目录.py            # 扫一次
    python 扫描目录.py --watch    # 常驻，每 30 秒
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
from portable import configured_path
COMFY = configured_path('comfy_root')
TARGETS = [('程序目录',ROOT),('实验模板',ROOT/'templates'),('工作流',ROOT/'workflows')]
if COMFY:
    TARGETS.extend((name,COMFY/name) for name in ['output/promptlab','output/opt','output','models/checkpoints'])


def stat_dir(label: str, p: Path):
    item = {"label": label, "path": str(p), "exists": p.exists(),
            "files": 0, "bytes": 0, "latest": 0}
    if not p.exists():
        return item
    try:
        for f in p.rglob("*"):
            if not f.is_file():
                continue
            try:
                st = f.stat()
            except Exception:
                continue
            item["files"] += 1
            item["bytes"] += st.st_size
            if st.st_mtime * 1000 > item["latest"]:
                item["latest"] = int(st.st_mtime * 1000)
    except Exception:
        pass
    return item


def build():
    dirs = [stat_dir(lb, p) for lb, p in TARGETS]
    return {"dirs": dirs, "ts": int(time.time() * 1000)}


def write(data):
    txt = json.dumps(data, ensure_ascii=False)
    for t in (ROOT / "dirs.json",):
        try:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text(txt, encoding="utf-8")
        except Exception as e:
            print("写不了", t, e)


def once(verbose=True):
    d = build()
    write(d)
    if verbose:
        for x in d["dirs"]:
            print(f"  {x['label']:<18} "
                  f"{'不存在' if not x['exists'] else str(x['files'])+' 个文件':<12} "
                  f"{(x['bytes']/1048576):.1f} MB")
    return d


def watch(interval=30):
    last = None
    while True:
        try:
            d = build()
            key = tuple((x["files"], x["latest"]) for x in d["dirs"])
            if key != last:
                write(d)
                print(f"[{time.strftime('%H:%M:%S')}] 已更新")
                last = key
        except Exception as e:
            print("错误:", e)
        time.sleep(interval)


if __name__ == "__main__":
    if "--watch" in sys.argv:
        once()
        watch()
    else:
        once()
