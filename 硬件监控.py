# -*- coding: utf-8 -*-
"""
硬件监控 —— 写 hw.json（GPU + CPU + 内存），供页面轮询显示。

    python 硬件监控.py            只写一次
    python 硬件监控.py --watch    常驻，每 2 秒

数据来源：
    GPU  nvidia-smi（利用率 / 显存 / 温度 / 功耗 / 风扇）
    CPU  psutil（总占用 / 每核频率 / 核心数）
    内存 psutil
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


try:
    import psutil
except Exception:
    psutil = None

_last_cpu = {"t": None, "idle": 0, "busy": 0}


def gpu_info():
    out = {"ok": False, "name": "", "util": 0, "memUsed": 0, "memTotal": 0,
           "temp": 0, "power": 0, "powerLimit": 0, "fan": 0}
    try:
        r = subprocess.run(
            ["nvidia-smi",
             "--query-gpu=name,utilization.gpu,memory.used,memory.total,"
             "temperature.gpu,power.draw,power.limit,fan.speed",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        line = (r.stdout or "").strip().splitlines()[0]
        p = [x.strip() for x in line.split(",")]
        def num(x):
            try:
                return float(x)
            except Exception:
                return 0.0
        out.update({
            "ok": True, "name": p[0],
            "util": num(p[1]), "memUsed": num(p[2]), "memTotal": num(p[3]),
            "temp": num(p[4]), "power": num(p[5]), "powerLimit": num(p[6]),
            "fan": num(p[7]) if len(p) > 7 else 0,
        })
    except Exception as e:
        out["err"] = str(e)[:80]
    return out


def cpu_info():
    if psutil is None:
        return {"ok": False, "pct": 0, "cores": 0, "freq": 0}
    try:
        # psutil.cpu_percent(interval=None) 首次调用返回 0，用非阻塞 + 上次结果
        pct = psutil.cpu_percent(interval=None)
        freq = 0
        try:
            f = psutil.cpu_freq()
            if f:
                freq = round(f.current / 1000, 2)   # GHz
        except Exception:
            pass
        return {"ok": True, "pct": pct, "cores": psutil.cpu_count(logical=True) or 0,
                "freq": freq}
    except Exception as e:
        return {"ok": False, "pct": 0, "cores": 0, "freq": 0, "err": str(e)[:60]}


def ram_info():
    if psutil is None:
        return {"ok": False, "used": 0, "total": 0}
    try:
        m = psutil.virtual_memory()
        return {"ok": True, "used": round(m.used / 1024**3, 1),
                "total": round(m.total / 1024**3, 1), "pct": m.percent}
    except Exception:
        return {"ok": False, "used": 0, "total": 0}


def build():
    d = gpu_info()
    d["cpu"] = cpu_info()
    d["ram"] = ram_info()
    d["ts"] = int(time.time() * 1000)
    return d


def write(data):
    txt = json.dumps(data, ensure_ascii=False)
    for t in (ROOT / "hw.json", ROOT / "gpu.json"):
        try:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text(txt, encoding="utf-8")
        except Exception:
            pass


def once(verbose=True):
    d = build()
    write(d)
    if verbose:
        c, r = d.get("cpu", {}), d.get("ram", {})
        print(f"GPU {d.get('util',0)}% {d.get('temp',0)}°C | "
              f"CPU {c.get('pct',0)}% {c.get('cores',0)}核 | "
              f"内存 {r.get('used',0)}/{r.get('total',0)} GB")
    return d


def watch(interval=2):
    # 先把 CPU 基线打一次，避免第一个值总是 0
    if psutil:
        psutil.cpu_percent(interval=None)
    print("硬件监控已启动，每 %d 秒写一次 hw.json（Ctrl+C 退出）" % interval)
    while True:
        try:
            once(verbose=False)
        except Exception as e:
            print("错误:", e)
        time.sleep(interval)


if __name__ == "__main__":
    if psutil is None:
        print("提示：没装 psutil，CPU 数据不可用。装上即可：pip install psutil")
    if "--watch" in sys.argv:
        watch()
    else:
        once()
