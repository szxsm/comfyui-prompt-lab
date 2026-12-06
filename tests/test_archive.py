"""Real browser tests using two independent origins and a simulated render service."""
import asyncio
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import websockets

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import portable
from environment import find_browser

class Page:
    def __init__(self,ws):
        self.ws=ws
        self.seq=0
    async def send(self,method,params):
        self.seq+=1
        await self.ws.send(json.dumps(dict(id=self.seq,method=method,params=params)))
        while True:
            msg=json.loads(await self.ws.recv())
            if msg.get('id')==self.seq:break
        if 'error' in msg:raise RuntimeError(msg['error'])
        return msg['result']
    async def js(self,code):
        res=await self.send('Runtime.evaluate',dict(expression=("await "+code if code.lstrip().startswith("(async()=>") or code=="archiveReady" else code),awaitPromise=True,returnByValue=True,replMode=True))
        if 'exceptionDetails' in res:raise RuntimeError(res['exceptionDetails'].get('exception',res['exceptionDetails']))
        return res['result'].get('value')
    async def until(self,condition):
        for _ in range(100):
            if await self.js(condition):return
            await asyncio.sleep(.15)
        raise AssertionError(condition)

async def main():
    class Quiet(portable.Handler):
        def log_message(self,*args):pass
    servers=[]
    for _ in range(2):
        s=ThreadingHTTPServer(('127.0.0.1',0),Quiet)
        s.cfg={**portable.DEFAULTS,'comfy_url':'http://127.0.0.1:1'}
        threading.Thread(target=s.serve_forever,daemon=True).start()
        servers.append(s)
    hosts=['http://127.0.0.1:'+str(s.server_port) for s in servers]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        process=subprocess.Popen([find_browser(),'--headless=new','--disable-gpu','--disable-extensions','--no-first-run',
             '--user-data-dir='+profile,'--remote-debugging-port=0','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        sockets=[]
        try:
            marker=Path(profile)/'DevToolsActivePort'
            for _ in range(150):
                if marker.is_file() and marker.read_text().strip():break
                await asyncio.sleep(.1)
            port=marker.read_text().splitlines()[0]
            async def page(origin,path):
                req=urllib.request.Request('http://127.0.0.1:'+port+'/json/new?about:blank',method='PUT')
                tab=json.load(urllib.request.urlopen(req,timeout=5))
                ws=await websockets.connect(tab['webSocketDebuggerUrl'],max_size=30_000_000);sockets.append(ws)
                p=Page(ws)
                await p.send('Network.enable',{})
                await p.send('Network.setBlockedURLs',{'urls':['*/prompt','*/queue','*/interrupt','*/system_stats','*/object_info*']})
                await p.send('Page.navigate',{'url':origin+'/'+path})
                await p.until("document.readyState==='complete' && typeof LabArchive!=='undefined'")
                return p
            gen=await page(hosts[0],'prompt-lab.html')
            await gen.js('archiveReady')
            async def check(label,result):
                assert result,label
                print('PASS',label,flush=True)
            await check('简单版入口与进阶试跑共享页面',await gen.js("setMode('simple');getComputedStyle($('#simpleTrialBtn')).display!=='none' && getComputedStyle($('#sec3')).display==='none'"))
            await gen.js(r"""(async()=>{
              window.alert=()=>{};window.confirm=()=>true;
              const stored=await PromptZip.unpack(await (await fetch('examples/studio-light.zip')).blob());
              const data=[...stored.entries()].find(([p])=>p.startsWith('images/'))[1];
              const realFetch=window.fetch.bind(window);
              window.fetch=(u,o)=>String(u).startsWith('/view?')?Promise.resolve(new Response(data,{headers:{'Content-Type':'image/png'}})):realFetch(u,o);
              window.generated=0;window.stopAfter=2;
              runOne=async()=>{generated++;if(generated===stopAfter)abortFlag=true;return {img:{filename:'test-'+generated+'.png',subfolder:'test',type:'output'},sec:.2,align:null};};
              fillSelect('#ckpt',['mock.safetensors']);fillSelect('#sampler',['euler']);fillSelect('#scheduler',['normal']);
              const cfg=await (await realFetch('templates/'+encodeURIComponent('基础实验.json'))).json();
              cfg.ckpt='mock.safetensors';cfg.seedMode='fixedset';cfg.seedSet=[42,43];applyConfig(cfg);serverOK=true;
              const legacy={id:'legacy-0',ckpt:'mock.safetensors',time:'legacy',results:[]};
              const row={img:{filename:'legacy.png',type:'output'},prompt:'old',combo:{},score:0,auto:false};
              await editDocuments(['history','results'],()=>({history:Array.from({length:30},(_,i)=>({...legacy,id:i===1?undefined:'legacy-'+i})),results:[row]}));
              await LabArchive.checkpoint();
            })()""")
            await check('迁移 30 条历史与未归档的 0 分记录',await gen.js("(await LabArchive.read('history')).length===31 && (await LabArchive.read('history')).every(h=>!!h.id) && (await LabArchive.read('results'))[0].score===0"))
            await gen.js("serverOK=true;await runAll(false);window.a=(await idbGet('activeBatch')).id")
            await check('A 中断后保留两张原图与原始计划',await gen.js("runInfo2.done===2 && runInfo2.total===4 && (await idbGet('results')).every(r=>!!r.asset)"))
            await gen.js("serverOK=true;stopAfter=-1;await trialRun(true)")
            await check('一张试跑独立归档，正式进度维持 2/4',await gen.js("(await idbGet('history')).some(h=>h.kind==='trial'&&h.results.length===1) && (await idbGet('results')).length===2 && !!$('#simpleTrialOut img')"))
            await gen.js("serverOK=true;await runAll(false);window.b=(await idbGet('activeBatch')).id")
            await check('新开 B 不清空 A 或截断早期历史',await gen.js("a!==b && (await idbGet('history')).find(r=>r.id===a).results.length===2 && (await idbGet('history')).some(r=>r.id==='legacy-29')"))
            aid=await gen.js('a')
            score=await page(hosts[0],'score.html#'+aid)
            await score.until("document.querySelectorAll('article').length===2")
            await score.js("document.querySelectorAll('article')[0].querySelectorAll('button')[0].click()")
            await score.until("current().results[0].score===0")
            await score.js("document.querySelectorAll('article')[1].querySelectorAll('button')[3].click()")
            await score.until("current().results[1].score===3")
            await score.js("document.querySelectorAll('article')[1].querySelectorAll('button')[6].click()")
            await score.until("current().results[1].preferred===true")
            await check('打分台改 A，生成页的 B 仍有 4 张未评',await gen.js("(await idbGet('activeBatch')).id===b && (await idbGet('results')).every(r=>r.score===null)"))
            await gen.js("await loadRunResults(state.history.findIndex(h=>h.id===a));serverOK=true;await runAll(true)")
            await check('从历史恢复 A 仅补 2 张，B 完整',await gen.js("generated===9 && (await idbGet('results')).length===4 && (await idbGet('history')).find(h=>h.id===b).results.length===4"))
            archive=await gen.js(r"""(async()=>{const bytes=new Uint8Array(await (await LabArchive.exportRun(a)).arrayBuffer());return btoa(Array.from(bytes,c=>String.fromCharCode(c)).join(''));})()""")
            dest=await page(hosts[1],'score.html')
            await dest.js("window.pack=new Blob([Uint8Array.from(atob("+json.dumps(archive)+"),c=>c.charCodeAt(0))]);await restore(pack)")
            await dest.until("document.querySelectorAll('article img')[0]?.naturalWidth>0")
            await check('独立来源离线导入原图、缩略图、0/3/未评与优选',await dest.js("current().results.length===4 && current().results[0].score===0 && current().results[1].score===3 && current().results[1].preferred && current().results[2].score===null && (await LabArchive.original(current().results[2])).size>100"))
            await check('重复导入保留本地评分',await dest.js("await LabArchive.mark(selected,current().results[0],{score:5,auto:false});await restore(pack);current().results[0].score===5 && runs.length===1"))
            await check('包损坏不会改变已有实验',await dest.js("(async()=>{const x=new Uint8Array(await pack.arrayBuffer());x[140]^=1;try{await LabArchive.importRun(new Blob([x]));return false;}catch{return (await LabArchive.read('history')).length===1;}})()"))
            await check('再导出的每张原图逐字节一致',await dest.js("""(async()=>{
              const old=await PromptZip.unpack(pack),fresh=await PromptZip.unpack(await LabArchive.exportRun(selected));
              return [...old].filter(([p])=>p.startsWith('images/')).every(([p,v])=>v.length===fresh.get(p).length&&v.every((b,i)=>b===fresh.get(p)[i]));
            })()"""))
            await check('导出分析字段、素材与完整生成参数',await dest.js("current().results.every(r=>r.prompt && typeof r.negative==='string' && r.settings.ckpt==='mock.safetensors' && r.steps===20) && !!current().plan.materials.positive"))
            await dest.send('Page.reload',{})
            await dest.until("typeof current==='function' && current()?.results[0]?.score===5")
            print('PASS 刷新保留打分',flush=True)
            for config_file in sorted((ROOT/'templates'/'守岸人123_训练素材').glob('*.json')):
                config=json.loads(config_file.read_text('utf-8'))
                model=json.dumps(config['loras'][0]['name'])
                await gen.js("fillSelect('#ckpt',["+json.dumps(config['ckpt'])+"]);readConfigFile(new File(["+json.dumps(config_file.read_text('utf-8'))+"],"+json.dumps(config_file.name)+"))")
                await gen.until("state.loras[0]?.name==="+model)
                await check(config_file.stem+' 通过文件导入并展开 32 条唯一提示词',
                            await gen.js("plannedBatch().tasks.length===32 && new Set(plannedBatch().tasks.map(t=>t.spec.prompt)).size===32 && plannedBatch().settings.loras[0].name==="+model))

        finally:
            for ws in sockets:await ws.close()
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            for s in servers:s.shutdown();s.server_close()
if __name__=='__main__':asyncio.run(asyncio.wait_for(main(),180))
