import os
from pathlib import Path
import shutil

def find_browser():
    supplied=os.environ.get('PROMPTLAB_BROWSER')
    candidates=[supplied] if supplied else []
    for name in ('msedge','microsoft-edge','chrome','google-chrome','chromium','chromium-browser'):
        candidates.append(shutil.which(name))
    for key in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA'):
        if os.getenv(key):
            for rel in ('Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'):
                candidates.append(Path(os.environ[key])/rel)
    for candidate in candidates:
        if candidate and Path(candidate).is_file():return str(candidate)
    raise RuntimeError('自动测试需要 Edge 或 Chromium。可用 PROMPTLAB_BROWSER 指定浏览器。')
