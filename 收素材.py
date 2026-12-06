# -*- coding: utf-8 -*-
"""
收素材.py —— 把浏览器下载的素材 txt 收进 素材\\ 对应文件夹

页面上的「导出到素材」按钮会下载一个文件，文件名带前缀：
    优胜_xxx.txt  -> 素材\\优胜组合\\
    质量_xxx.txt  -> 素材\\质量词\\
    正面_xxx.txt  -> 素材\\正面提示词\\
    负面_xxx.txt  -> 素材\\负面提示词\\

    python 收素材.py            收一次
    python 收素材.py --watch    常驻，每 5 秒看一次
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAT = ROOT / "素材"

PREFIX = {
    "优胜_": "优胜组合",
    "质量_": "质量词",
    "正面_": "正面提示词",
    "负面_": "负面提示词",
}

from portable import configured_path
CANDIDATE_DIRS = [configured_path('downloads_dir') or Path.home() / 'Downloads']


def download_dirs():
    seen, out = set(), []
    for d in CANDIDATE_DIRS:
        if d.exists() and str(d).lower() not in seen:
            seen.add(str(d).lower())
            out.append(d)
    return out


def collect_once(verbose=True):
    moved = []
    for d in download_dirs():
        for p in sorted(d.glob("*.txt")):
            name = p.name
            folder = None
            for pre, sub in PREFIX.items():
                if name.startswith(pre):
                    folder = sub
                    break
            if not folder:
                continue
            dest_dir = MAT / folder
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / name
            n = 1
            while dest.exists():
                n += 1
                dest = dest_dir / f"{p.stem}({n}).txt"
            try:
                shutil.move(str(p), str(dest))
                moved.append((name, folder))
                if verbose:
                    print(f"  ✓ {name} -> 素材\\{folder}\\")
            except Exception as e:
                print(f"  ! {name} 移动失败: {e}")
    if verbose and not moved:
        print("  没有新的素材文件")
    return moved


def watch(interval=5):
    print("收素材：常驻中，每 %d 秒检查一次下载文件夹" % interval)
    while True:
        try:
            collect_once(verbose=True)
        except Exception as e:
            print("错误:", e)
        time.sleep(interval)


if __name__ == "__main__":
    if "--watch" in sys.argv:
        collect_once()
        watch()
    else:
        collect_once()
