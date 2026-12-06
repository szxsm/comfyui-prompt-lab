"""Assemble V1 from reviewed sources and public starter data into a new directory."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parent
PROGRAMS=['prompt-lab.html','score.html','score.js','lab-zip.js','lab-archive.js','lab-settings.js','tag_presets.js',
  'portable.py','environment.py','install.py','migrate_static.py','build_examples.py','build_tag_presets.py','build_img_index.py','make_release.py',
  '安装.bat','启动.bat','应用模式打开.bat','扫描封面.py','扫描素材.py','扫描目录.py','收素材.py','硬件监控.py','回归测试.py',
  'requirements-test.txt','requirements-optional.txt','README.md','LICENSE','.gitignore','.gitattributes']
DATA={
 '质量词':{'01-基础':'clean composition, detailed texture','02-光线':'soft illumination, natural contrast'},
 '正面提示词':{'01-陶瓷':'a ceramic sphere on a matte tabletop','02-玻璃':'a frosted glass sphere on a wooden table'},
 '负面提示词':{'01-基础':'text, watermark','02-细节':'blurry edges, compression artifacts'},
 '优胜组合':{'01-侧光':'soft side lighting, subtle shadow','02-窗光':'window light, soft background'}
}
# 从清单构建新发行目录，公开示例与本机私人实验分开保存。
# Build a new release directory from reviewed files and public examples.
def assemble(target):
    target=target.resolve()
    if target.exists():raise ValueError('请选择尚不存在的目标目录')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        stage=Path(temp)/'V1';stage.mkdir()
        for name in PROGRAMS:shutil.copy2(ROOT/name,stage/name)
        for name in ['docs','third_party','tests']:
            shutil.copytree(ROOT/name,stage/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        for group,examples in DATA.items():
            folder=stage/'素材'/group;folder.mkdir(parents=True)
            for name,content in examples.items():(folder/(name+'.txt')).write_text(content+'\n','utf-8')
        cfg=dict(comfy_url='http://127.0.0.1:8188',port=8190,pickscore_path='models/pickscore/PickScore_v1',comfy_root='',
                 downloads_dir='',collect_downloads=False,hardware_monitor=False)
        for name,data in {'connection':cfg,'img_index':{},'dirs':{'dirs':[],'ts':0},'hw':{'ok':False},'gpu':{'ok':False}}.items():
            (stage/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
        def run(script):subprocess.run([sys.executable,'-B','-X','utf8',str(stage/script)],cwd=stage,check=True)
        run('build_examples.py')
        shutil.move(str(stage/'发行素材'/'封面'),stage/'封面');(stage/'发行素材').rmdir()
        name='守岸人123_训练素材'
        src=ROOT/'templates'/name if (ROOT/'templates'/name).exists() else ROOT/'导入配置'/name
        shutil.copytree(src,stage/'templates'/name)
        run('扫描素材.py');run('扫描封面.py')
        stage.rename(target)
    return target
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True,type=Path)
    print(assemble(parser.parse_args().output))
