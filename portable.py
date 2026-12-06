"""Prompt Lab V1 launcher and local same-origin ComfyUI bridge. Python 3.10+."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import mimetypes

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / 'connection.json'
PAGES = {'prompt-lab.html','score.html','score.js','lab-archive.js','lab-zip.js',
         'tag_presets.js','covers.json','素材索引.json','dirs.json','img_index.json','hw.json','gpu.json'}
PUBLIC_DIRS = {'covers','examples','workflows','templates'}
REQUIRED = ['prompt-lab.html','score.html','lab-zip.js','lab-archive.js','score.js','tag_presets.js',
            'examples/studio-light.zip','workflows/studio.json','workflows/studio-api.json',
            'templates/基础实验.json','素材索引.json','covers.json','README.md']
DEFAULTS = {'comfy_url':'http://127.0.0.1:8188','port':8190,'pickscore_path':'models/pickscore/PickScore_v1',
            'comfy_root':'','downloads_dir':''}

def settings():
    cfg = dict(DEFAULTS)
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding='utf-8-sig')))
    u = urlsplit(cfg['comfy_url'])
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError('connection.json 的 comfy_url 应为不含凭据的 HTTP 地址')
    if not isinstance(cfg['port'],int) or not 1<=cfg['port']<=65535:
        raise ValueError('connection.json 的 port 须为 1 至 65535')
    return cfg

def configured_path(key):
    value=settings().get(key)
    return (ROOT/Path(value).expanduser()).resolve() if value else None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def upstream(cfg,route,body=None):
    req=Request(cfg['comfy_url'].rstrip('/')+route,data=body,
                headers={'Content-Type':'application/json'} if body is not None else {})
    return build_opener(NoRedirect()).open(req,timeout=20)

# 离线检查本地文件与写权限；在线检查额外读取后端节点清单。
# Check local files and write access offline. Online checks also read backend node metadata.
def check(cfg,online=True):
    missing=[f for f in REQUIRED if not (ROOT/f).is_file()]
    if missing: raise ValueError('项目文件缺失，请重新解压完整发行包：'+', '.join(missing))
    if sys.version_info<(3,10): raise ValueError('需要 Python 3.10 或更高版本')
    with tempfile.TemporaryFile(dir=ROOT): pass
    print('项目文件、Python 和目录写入检查通过。')
    if online:
        try:
            with upstream(cfg,'/object_info') as r: info=json.load(r)
            nodes=['CheckpointLoaderSimple','CLIPTextEncode','EmptyLatentImage','KSampler','VAEDecode','SaveImage','LoraLoader']
            absent=[n for n in nodes if n not in info]
            if absent:print('生成环境缺少节点：',', '.join(absent))
            elif not info[nodes[0]]['input']['required']['ckpt_name'][0]:print('ComfyUI 尚未安装底模。请从自己的模型库配置兼容底模。')
            else:print('ComfyUI 已连接，标准节点和底模列表可用。')
        except (OSError,ValueError,KeyError,TypeError) as e:print('ComfyUI 尚未就绪。可先使用打分台；生成前检查 connection.json。',e)

class Handler(BaseHTTPRequestHandler):
    server_version='PromptLab/1'
    # 仅转发允许的 ComfyUI 路由，其余公开资源从项目目录读取。
    # Forward only approved ComfyUI routes and serve public files from this project.
    def handle_request(self,post=False):
        host=self.headers.get('Host','')
        if host not in ('127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)):
            self.send_error(403);return
        if post and self.headers.get('Origin') not in (None,'http://'+host):
            self.send_error(403);return
        route=urlsplit(self.path)
        path=unquote(route.path)
        get_comfy=path in ('/system_stats','/object_info','/queue','/view') or path.startswith(('/history/','/object_info/'))
        post_comfy=path in ('/prompt','/queue','/interrupt')
        try:
            if (get_comfy and not post) or (post and post_comfy):
                if '..' in path.split('/') or '\\' in path: self.send_error(400);return
                size=int(self.headers.get('Content-Length','0'))
                if size<0 or size>32*1024*1024:self.send_error(413);return
                body=self.rfile.read(size) if post else None
                try:stream=upstream(self.server.cfg,self.path,body)
                except HTTPError as e:stream=e
                with stream:
                    self.send_response(stream.status)
                    self.send_header('Content-Type',stream.headers.get('Content-Type','application/octet-stream'))
                    self.send_header('Cache-Control','no-store');self.end_headers()
                    shutil.copyfileobj(stream,self.wfile)
                return
            if post:self.send_error(404);return
            if path=='/lab-settings.js':
                payload=('window.LAB_SETTINGS='+json.dumps({'pickscorePath':self.server.cfg['pickscore_path']})+';').encode()
                self.send_response(200);self.send_header('Content-Type','application/javascript');self.end_headers();self.wfile.write(payload);return
            rel=path.lstrip('/') or 'prompt-lab.html'
            if '\\' in rel or '..' in rel.split('/') or (rel not in PAGES and rel.split('/')[0] not in PUBLIC_DIRS):
                self.send_error(404);return
            f=(ROOT/rel).resolve()
            if not f.is_relative_to(ROOT) or not f.is_file():self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length',str(f.stat().st_size));self.send_header('Cache-Control','no-cache');self.end_headers()
            with f.open('rb') as src:shutil.copyfileobj(src,self.wfile)
        except (BrokenPipeError,ConnectionResetError):pass
        except (URLError,OSError,ValueError) as e:
            with contextlib.suppress(BrokenPipeError,ConnectionResetError):
                self.send_error(502,explain=str(e))
    def do_GET(self):self.handle_request()
    def do_POST(self):self.handle_request(True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true');parser.add_argument('--offline',action='store_true')
    parser.add_argument('--app',action='store_true');parser.add_argument('--open',action='store_true');parser.add_argument('--port',type=int)
    args=parser.parse_args()
    cfg=settings()
    if args.check or args.open or args.app:check(cfg,not args.offline)
    if args.check:return
    with ThreadingHTTPServer(('127.0.0.1',cfg['port'] if args.port is None else args.port),Handler) as server:
        server.cfg=cfg
        url='http://127.0.0.1:'+str(server.server_port)+'/prompt-lab.html'
        print(url,flush=True)
        workers=[]
        try:
            if args.open or args.app:
                for script in ['扫描素材.py','扫描封面.py','扫描目录.py']:
                    subprocess.run([sys.executable,'-X','utf8',str(ROOT/script)],cwd=ROOT,check=True)
                if cfg.get('collect_downloads'):
                    workers.append(subprocess.Popen([sys.executable,str(ROOT/'收素材.py'),'--watch'],cwd=ROOT))
                if cfg.get('hardware_monitor'):
                    workers.append(subprocess.Popen([sys.executable,str(ROOT/'硬件监控.py'),'--watch'],cwd=ROOT))
            if args.app:
                from environment import find_browser
                subprocess.Popen([find_browser(),'--app='+url,'--start-maximized'])
            elif args.open:webbrowser.open(url)
            server.serve_forever()
        finally:
            for worker in workers:
                worker.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):worker.wait(3)

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except (ValueError,OSError,RuntimeError,subprocess.CalledProcessError) as error:sys.exit('启动失败：'+str(error))
