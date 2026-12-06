"""Install the upgraded V1 at the existing browser origin for data migration."""
import argparse
import datetime
from pathlib import Path
import shutil
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parent
FILES=['prompt-lab.html','lab-settings.js','lab-zip.js','lab-archive.js','score.html','score.js','examples/studio-light.zip']

def install(target):
    target=target.resolve()
    if not (target/'prompt-lab.html').is_file():raise ValueError('目标目录没有旧版 prompt-lab.html')
    for name in FILES:
        if not (ROOT/name).is_file():raise FileNotFoundError(name)
    backups=ROOT/'备份';backups.mkdir(exist_ok=True)
    dest=backups/('静态入口_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.zip')
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            if (target/name).is_file():z.write(target/name,name)
    with zipfile.ZipFile(dest) as z:
        if z.testzip():raise ValueError('备份校验失败')
    for name in FILES[1:]+FILES[:1]:
        final=target/name;final.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=final.parent,delete=False) as f:
            tmp=Path(f.name)
        try:shutil.copyfile(ROOT/name,tmp);tmp.replace(final)
        finally:tmp.unlink(missing_ok=True)
    return dest

if __name__=='__main__':
    args=argparse.ArgumentParser();args.add_argument('--static-dir',required=True,type=Path)
    print('备份及迁移入口已就绪：',install(args.parse_args().static_dir))
