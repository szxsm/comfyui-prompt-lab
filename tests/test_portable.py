"""Check a clean release, including offline startup, with only the Python standard library."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, urljoin
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]

def invoke(folder, *args, ok=True):
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', *args], cwd=folder,
                            capture_output=True, encoding='utf-8', timeout=45)
    assert (result.returncode == 0) == ok, result.stdout + result.stderr
    return result.stdout + result.stderr

def read_json(path):
    return json.loads(path.read_text('utf-8-sig'))

def main():
    with tempfile.TemporaryDirectory(prefix='promptlab-') as temp:
        target = Path(temp) / '独立 安装 V1'
        invoke(ROOT, 'make_release.py', '--output', str(target))
        print('PASS 从随包源码构建到独立中文空格路径')
        invoke(target, 'install.py', '--offline')
        assert all(not (target.parent / sub).exists() for sub in ('python', 'ComfyUI', 'models'))
        print('PASS 首次安装与环境检查')
        files = list(target.rglob('*'))
        for path in files:
            if path.is_file():
                assert path.suffix.lower() not in {'.ckpt','.safetensors','.pem','.key','.pfx','.pth'}, path.name
                assert path.name not in {'.env','credentials.json','id_rsa'}, path.name
                if path.suffix in ('.py','.js','.html','.bat','.md','.txt','.json'):
                    content = path.read_text('utf-8-sig')
                    assert not re.search(r'(?<![a-zA-Z])[A-Za-z]:[\\/]', content), path.name
                    token = r'(?:gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{28,})'
                    assert not re.search(token, content), path.name
        print('PASS 发行包个人盘符、常见凭据特征和权重筛查')
        for group in read_json(target / '素材索引.json')['groups'].values():
            assert len(group['files']) >= 2
            for item in group['files']:
                assert item['text'] and (target / '素材' / group['folder'] / item['file']).is_file()
        models = set()
        for config in (target / 'templates' / '守岸人123_训练素材').glob('*.json'):
            cfg = read_json(config)
            slots = {s['name']: s['words'].splitlines() for s in cfg['slots']}
            assert len(set(slots['服装'])) == 8 and len(set(slots['拍摄角度'])) == 4
            models.add(cfg['loras'][0]['name'])
        assert len(models) == 3
        print('PASS 四类 TXT 及三组 8 套服装 × 4 个角度配置')
        graph = read_json(target / 'workflows/studio.json')
        api = read_json(target / 'workflows/studio-api.json')
        nodes = {n['id']: n for n in graph['nodes']}
        assert len(nodes) == len(api) == 7
        for link, src, slot, dst, inlet, typ in graph['links']:
            assert link in nodes[src]['outputs'][slot]['links']
            assert nodes[dst]['inputs'][inlet]['link'] == link
            assert api[str(dst)]['inputs'][nodes[dst]['inputs'][inlet]['name']] == [str(src), slot]
        print('PASS 工作流界面版与 API 版节点连线一致')
        original = (target / 'tag_presets.js').read_text('utf-8').split('=',1)[1].strip().rstrip(';')
        menus = json.loads(re.sub(r',(\s*[}\]])', r'\1', original))
        invoke(target, 'build_tag_presets.py')
        rebuilt = (target / 'tag_presets.js').read_text('utf-8').split('=',1)[1].strip().rstrip(';')
        assert menus == json.loads(rebuilt)
        print('PASS 从随包上游数据重建 V1 原有双语标签')
        with zipfile.ZipFile(target / 'examples/studio-light.zip') as z:
            assert z.testzip() is None and 'manifest.json' in z.namelist()
        process = subprocess.Popen([sys.executable,'-B','-X','utf8','portable.py','--offline','--port','0'],
                                   cwd=target, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8')
        try:
            url = process.stdout.readline().strip()
            assert url.startswith('http://127.0.0.1:'), url
            for name in ('prompt-lab.html','score.html','lab-settings.js','lab-archive.js','lab-zip.js',
                         'score.js','tag_presets.js','examples/studio-light.zip','workflows/studio.json',
                         'templates/基础实验.json','素材索引.json','covers/studio-1.png'):
                with urlopen(urljoin(url, quote(name)), timeout=5) as response:
                    data = response.read()
                    assert response.status == 200 and data, name
                    if name != 'lab-settings.js':
                        assert (target / name).read_bytes() == data
        finally:
            process.terminate()
            process.communicate(timeout=10)
        print('PASS 独立进程离线提供两页、脚本、素材索引、工作流、配置及示例图片')
        (target / 'score.js').unlink()
        assert 'score.js' in invoke(target, 'install.py', '--offline', ok=False)
        print('PASS 缺少必要文件时按文件名报错')

if __name__ == '__main__':
    main()
