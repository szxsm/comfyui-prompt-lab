# -*- coding: utf-8 -*-
"""
提示词实验台 · 全量回归测试

每次改动后都跑一遍，避免连环错误。

用法：
    python 回归测试.py
    python 回归测试.py --keep    # 失败时保留浏览器不关，方便手动看

覆盖：加载 / 10 个区块 / 词槽 / 种子 / 负面变量 / 多套提示词 / 进阶版布局 / 词槽插入 /
      词槽位置 / 组合数 / 预检 / 翻译 / 历史 / 运行记录 /
      结果打分 / 全部分析 / 图结构 / 持久化 / 无 JS 报错
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import os
from environment import find_browser
EDGE = find_browser()
URL = os.environ.get('PROMPTLAB_URL', 'http://127.0.0.1:8190/prompt-lab.html')
PORT = int(os.environ.get('PROMPTLAB_DEBUG_PORT','9700'))

RESULTS = []   # (group, name, ok, detail)


def ok(group, name, cond, detail=""):
    RESULTS.append((group, name, bool(cond), str(detail)[:120]))
    mark = "OK " if cond else "NG "
    print(f"  {mark} {name}" + (f"   {detail}" if detail and not cond else ""))


async def main():
    prof = tempfile.mkdtemp()
    proc = subprocess.Popen(
        [EDGE, "--headless=new", f"--remote-debugging-port={PORT}",
         f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu",
         "--window-size=1600,1050", URL],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(40):
            try:
                d = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=2))
                for t in d:
                    if t.get("type") == "page":
                        ws_url = t["webSocketDebuggerUrl"]
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.4)
        if not ws_url:
            print("!! 连不上浏览器调试端口，ComfyUI 是否在运行？")
            return 2

        import websockets
        async with websockets.connect(ws_url, max_size=64 * 1024 * 1024) as ws:
            n = 0

            async def ev(expr, tmo=40):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": "Runtime.evaluate",
                                          "params": {"expression": expr, "returnByValue": True,
                                                     "awaitPromise": True}}))
                t0 = time.time()
                while time.time() - t0 < tmo:
                    r = json.loads(await ws.recv())
                    if r.get("id") == n:
                        d = r.get("result", {})
                        if d.get("exceptionDetails"):
                            ex = d["exceptionDetails"].get("exception", {})
                            return "EXC " + str(ex.get("description", ""))[:200]
                        return d.get("result", {}).get("value")
                return "TIMEOUT"

            await ev("1")
            # 此浏览器配置只做 CPU 回归。所有真实写请求都在网络入口拦截。
            await ev("""window.__readFetch=window.fetch.bind(window);
              window.fetch=(url,options={})=>{
                if((options.method||'GET').toUpperCase()!=='GET') throw Error('测试禁止真实写请求');
                return window.__readFetch(url,options);
              }""")
            # 等连接完成
            for _ in range(30):
                await asyncio.sleep(1)
                if (await ev("serverOK")) is True:
                    break
            await ev("window.alert=()=>{}; window.confirm=()=>true;")
            await asyncio.sleep(0.5)

            # ============ A 加载 ============
            print("\n[A] 加载")
            title = await ev("document.title")
            ok("A", "标题", "提示词实验台" in str(title), title)
            ok("A", "脚本执行", (await ev("typeof combos")) == "function")
            ok("A", "词库加载", (await ev("typeof TAG_PRESETS")) == "object",
               await ev("Object.keys(TAG_PRESETS||{}).length"))
            ok("A", "已连接 ComfyUI", (await ev("serverOK")) is True)
            st = await ev("document.querySelector('#status').textContent")
            ok("A", "状态文字", "连接" in str(st), st)
            ver = await ev("document.querySelector('h1').parentElement.innerText")
            ok("A", "版本徽标", "2026-12-04" in str(ver), str(ver)[:60])

            # ============ B 区块 ============
            print("\n[B] 区块齐全")
            ids = await ev("[...document.querySelectorAll('.card[id]')].map(x=>x.id).join(',')")
            ids = str(ids)
            for sid in ("sec9", "sec1", "sec2", "sec3", "sec4", "sec5", "sec6", "sec7", "sec8", "sec10"):
                ok("B", f"区块 #{sid}", sid in ids, ids)
            ok("B", "数据分析在最后", ids.split(",")[-1] == "sec10", ids.split(",")[-1])
            toc = await ev("document.querySelectorAll('nav a, #toc a, .toc a').length")
            if not toc:
                toc = await ev("document.querySelectorAll('a[href^=\"#sec\"]').length")
            ok("B", "目录有链接", (toc or 0) >= 8, f"{toc} 个")

            # ============ C 固定场景 ============
            print("\n[C] ① 固定场景")
            # 等下拉框填充完（连接可能有延迟）
            for _ in range(15):
                if (await ev("document.querySelector('#ckpt').options.length")) or 0:
                    break
                await asyncio.sleep(1)
            for sel, name in [("#ckpt", "底模"), ("#w", "宽"), ("#h", "高"),
                              ("#steps", "步数"), ("#cfg", "CFG"),
                              ("#sampler", "采样器"), ("#scheduler", "调度器"),
                              ("#seed", "Seed"), ("#seedMode", "Seed 模式"),
                              ("#loraList", "LoRA 区"), ("#extSec", "外部提示词面板"),
                              ("#scene", "提示词模板"), ("#extSec", "外部提示词面板"), ("#slotPos", "词槽位置"),
                              ("#extSec", "外部提示词面板")]:
                ok("C", name, await ev(f"!!document.querySelector('{sel}')") is True)
            ok("C", "底模有值", (await ev("document.querySelector('#ckpt').value")) != "")
            modes = await ev("[...document.querySelectorAll('#seedMode option')].map(o=>o.value).join(',')")
            ok("C", "Seed 5 种模式", str(modes) == "fixed,random_once,random_each,inc,dec,fixedset"
               or "fixedset" in str(modes), modes)
            pos_opts = await ev("[...document.querySelectorAll('#slotPos option')].map(o=>o.value).join(',')")
            ok("C", "词槽位置 3 选项", str(pos_opts) == "placeholder,prepend,append", pos_opts)

            # ============ D 种子列表 ============
            print("\n[D] 固定多个种子")
            r = await ev("""(function(){
              const sm=document.querySelector('#seedMode');
              sm.value='fixedset'; sm.dispatchEvent(new Event('change'));
              const ta=document.querySelector('#seedSetText');
              ta.value='111\\n222, 333';
              ta.dispatchEvent(new Event('input'));
              return JSON.stringify({disp:document.querySelector('#seedSetBox').style.display,
                list:seedSetList(), rep:repeatN(), s0:seedFor(0), s2:seedFor(2), s3:seedFor(3)});})()""")
            d = json.loads(r) if str(r).startswith("{") else {}
            ok("D", "种子框显示", d.get("disp") != "none", d.get("disp"))
            ok("D", "解析 3 个", d.get("list") == [111, 222, 333], d.get("list"))
            ok("D", "重复次数=3", d.get("rep") == 3, d.get("rep"))
            ok("D", "顺序使用", [d.get("s0"), d.get("s2")] == [111, 333])
            ok("D", "循环复用", d.get("s3") == 111, d.get("s3"))

            # ============ E 词槽 ============
            print("\n[E] ② 词槽")
            await ev("""(function(){
              state.slots=[{name:'光线',mode:'single',allowEmpty:false,words:'soft light\\nhard light'},
                           {name:'氛围',mode:'single',allowEmpty:false,words:'warm tone\\ncool tone'}];
              renderSlots(); return 1;})()""")
            await asyncio.sleep(0.4)
            nslot = await ev("document.querySelectorAll('#slots .slot').length")
            ok("E", "词槽渲染", (nslot or 0) >= 2, f"{nslot} 个")
            ok("E", "slotValues 单选", (await ev("JSON.stringify(slotValues(state.slots[0]))")) == '["soft light","hard light"]')
            r = await ev("JSON.stringify(combos().axes.map(a=>a.name+':'+a.values.length))")
            ok("E", "组合轴 2×2", "光线:2" in str(r) and "氛围:2" in str(r), r)

            # ============ G 多套提示词（数据层） ============
            print("\n[G] 多套提示词（数据层）")
            r = await ev("""(function(){
              state.scenes=[{name:'A',text:'1girl, white dress, {光线}, {氛围}'},
                            {name:'B',text:'1boy, black suit, {光线}, {氛围}'}];
              const p1 = renderPrompt({'光线':'soft light','氛围':'warm tone','场景':'A'});
              const p2 = renderPrompt({'光线':'soft light','氛围':'warm tone','场景':'B'});
              state.scenes=[];
              return JSON.stringify({a:p1,b:p2});})()""")
            d = json.loads(r) if str(r).startswith("{") else {"a": "", "b": ""}
            ok("G", "场景A 用自己模板", "white dress" in str(d.get("a", "")), str(d.get("a", ""))[:60])
            ok("G", "场景B 用自己模板", "black suit" in str(d.get("b", "")), str(d.get("b", ""))[:60])

            # ============ H 词槽位置 ============
            print("\n[H] 词槽拼接位置")
            await ev("""(function(){
              document.querySelector('#scene').value='1girl, solo, {光线}, {氛围}';
              return 1;})()""")
            r1 = await ev("""(function(){document.querySelector('#slotPos').value='placeholder';
              return renderPrompt({'光线':'soft light','氛围':'warm tone'});})()""")
            r2 = await ev("""(function(){document.querySelector('#slotPos').value='prepend';
              return renderPrompt({'光线':'soft light','氛围':'warm tone'});})()""")
            r3 = await ev("""(function(){document.querySelector('#slotPos').value='append';
              return renderPrompt({'光线':'soft light','氛围':'warm tone'});})()""")
            ok("H", "占位符", str(r1) == "1girl, solo, soft light, warm tone", r1)
            ok("H", "前置", str(r2).lower().startswith("soft light"), r2)
            ok("H", "后置", str(r3).lower().endswith("warm tone"), r3)
            await ev("(function(){document.querySelector('#slotPos').value='placeholder';return 1;})()")

            # ============ I 预检 / 组合数 ============
            print("\n[I] 预检与组合")
            ok("I", "预检函数", (await ev("typeof preflight")) == "function")
            ok("I", "ready() 可调用", (await ev("typeof ready")) == "function")
            ncomb = await ev("combos().list.length")
            ok("I", "组合数 > 0", (ncomb or 0) > 0, ncomb)
            cnt = await ev("document.querySelector('#countInfo') ? document.querySelector('#countInfo').textContent : ''")
            ok("I", "组合数显示", "个组合" in str(cnt), cnt)

            # ============ J 翻译 ============
            print("\n[J] 翻译")
            ok("J", "翻译函数 doTranslate", (await ev("typeof doTranslate")) == "function",
               await ev("typeof doTranslate"))
            ok("J", "查词函数 zhLookup", (await ev("typeof zhLookup")) == "function",
               await ev("typeof zhLookup"))
            zh = await ev("(function(){try{return zhOf('glowing neon lights');}catch(e){return 'NOFN';}})()")
            if zh == "NOFN":
                zh = await ev("(function(){try{return TAG_PRESETS? 'has':'no';}catch(e){return 'no';}})()")
            ok("J", "词库可查", zh not in ("", "NOFN"), zh)

            # ============ K 历史 / 运行记录 ============
            print("\n[K] 历史与运行记录")
            ok("K", "历史渲染函数", (await ev("typeof renderHistory")) == "function")
            ok("K", "保存运行记录", (await ev("typeof saveRun")) == "function")
            ok("K", "运行日志容器", await ev("!!document.querySelector('#logbox')") is True)
            await ev("log('info','回归测试')")
            lg = await ev("document.querySelector('#logbox').textContent")
            ok("K", "日志可写入", "回归测试" in str(lg), str(lg)[:60])

            # ============ L ⑧ 结果与打分 ============
            print("\n[L] ⑤ 结果与打分")
            ok("L", "卡片容器", await ev("!!document.querySelector('#cards')") is True)
            ok("L", "每页上限输入", await ev("!!document.querySelector('#cardLimit')") is True)
            ok("L", "只看未评分", await ev("!!document.querySelector('#onlyUnscored')") is True)
            await ev("""(function(){
              state.results=[];
              for(let i=0;i<60;i++){
                state.results.push({combo:{'光线':i%2?'soft light':'hard light'},
                  score:(i%4===0?null:3), img:{filename:'x'+i+'.png',subfolder:'t',type:'output'},
                  seed:1000+i, sec:10});
              }
              document.querySelector('#cardLimit').value='24';
              document.querySelector('#onlyUnscored').checked=false;
              rerenderCards(); return 1;})()""")
            await asyncio.sleep(0.8)
            shown = await ev("document.querySelectorAll('#cards .cell').length")
            ok("L", "最多 24 张", (shown or 0) <= 24, shown)
            await ev("moreCards()")
            await asyncio.sleep(0.6)
            shown2 = await ev("document.querySelectorAll('#cards .cell').length")
            ok("L", "显示更多生效", (shown2 or 0) > (shown or 0), f"{shown}→{shown2}")
            await ev("(function(){document.querySelector('#onlyUnscored').checked=true;rerenderCards();return 1;})()")
            await asyncio.sleep(0.5)
            shown3 = await ev("document.querySelectorAll('#cards .cell').length")
            ok("L", "只看未评分", (shown3 or 0) <= 24, shown3)
            await ev("(function(){document.querySelector('#onlyUnscored').checked=false;rerenderCards();return 1;})()")
            await asyncio.sleep(0.5)
            r = await ev("""(function(){
              const cell=document.querySelector('#cards .cell');
              if(!cell) return 'NO_CELL';
              const btns=cell.querySelectorAll('.scores button');
              if(!btns.length) return 'NO_BTN';
              btns[5].click();
              return 'ok';})()""")
            ok("L", "打分按钮可点", str(r) == "ok", r)
            await asyncio.sleep(0.3)
            scored = await ev("(state.results||[]).filter(x=>x.score===5).length")
            ok("L", "分数已写入", (scored or 0) > 0, f"{scored} 张 5 分")
            ok("L", "修复图片路径按钮", await ev("typeof repairPaths") == "function")

            # ============ M ⑨ 数据分析 ============
            print("\n[M] ⑥ 数据分析")
            await ev("""(function(){
              document.querySelector('#onlyUnscored').checked=false;
              state.slots=[{name:'光线',mode:'single',
                words:Array.from({length:30},(_,i)=>'light'+i).join('\\n')}];
              state.results=[];
              for(let i=0;i<30;i++) for(let k=0;k<3;k++)
                state.results.push({combo:{'光线':'light'+i},score:(i%5)+1,
                  img:{filename:'x.png',subfolder:'',type:'output'},seed:1,sec:5});
              analyze(); return 1;})()""")
            await asyncio.sleep(0.8)
            first_rows = await ev("document.querySelector('#analysis table').querySelectorAll('tr').length")
            ok("M", "主效应限 8 行", (first_rows or 0) <= 11, f"{first_rows} 行")
            txt = await ev("document.querySelector('#analysis').innerText")
            ok("M", "有「还有 N 个」", "还有" in str(txt))
            await ev("toggleAnalysisAll()")
            await asyncio.sleep(0.7)
            all_rows = await ev("document.querySelector('#analysis table').querySelectorAll('tr').length")
            ok("M", "展开全部", (all_rows or 0) >= 30, f"{all_rows} 行")
            await ev("toggleAnalysisAll()")
            await asyncio.sleep(0.4)

            await ev("renderWinners()")
            await asyncio.sleep(0.5)
            w = await ev("document.querySelector('#winnerBox').innerText")
            ok("M", "优胜组合", "优胜词" in str(w) and "均分" in str(w), str(w)[:60])
            ok("M", "套用按钮", "移到每组第一行" in str(w))

            await ev("""(function(){
              state.results=[];
              for(let i=0;i<3;i++){
                state.results.push({combo:{'光线':'soft light','场景':'A'},score:5,img:{filename:'x.png',subfolder:'',type:'output'},seed:1,sec:5});
                state.results.push({combo:{'光线':'soft light','场景':'B'},score:4.5,img:{filename:'x.png',subfolder:'',type:'output'},seed:2,sec:5});
                state.results.push({combo:{'光线':'hard light','场景':'A'},score:2,img:{filename:'x.png',subfolder:'',type:'output'},seed:3,sec:5});
                state.results.push({combo:{'光线':'hard light','场景':'B'},score:3,img:{filename:'x.png',subfolder:'',type:'output'},seed:4,sec:5});
              }
              renderRobust(); return 1;})()""")
            await asyncio.sleep(0.6)
            rb = await ev("document.querySelector('#robustBox').innerText")
            ok("M", "鲁棒性表", "跨套" in str(rb) or "稳定" in str(rb), str(rb)[:60])

            await ev("scoreAudit()")
            await asyncio.sleep(0.5)
            ok("M", "打分体检", (await ev("typeof scoreAudit")) == "function")
            ok("M", "生成报告函数", (await ev("typeof buildReport")) == "function")

            # ============ N 图结构 ============
            print("\n[N] 图结构")
            g = await ev("""JSON.stringify((function(){
              const r=buildGraph('1girl, solo', 24, 123, 5, 'test/x', 'lowres');
              const nodes=Object.values(r.graph||r);
              const types=nodes.map(x=>x.class_type);
              const intOk=nodes.every(x=>Object.values(x.inputs||{}).every(v=>!Array.isArray(v)||Number.isInteger(v[1])));
              const neg=nodes.filter(x=>x.class_type==='CLIPTextEncode').map(x=>x.inputs.text);
              return {types:types, intOk:intOk, neg:neg};})())""")
            gd = json.loads(g) if str(g).startswith("{") else {}
            ok("N", "有 Checkpoint", "CheckpointLoaderSimple" in gd.get("types", []), gd.get("types"))
            ok("N", "有 KSampler", "KSampler" in gd.get("types", []))
            ok("N", "有 SaveImage", "SaveImage" in gd.get("types", []))
            ok("N", "连线索引是整数", gd.get("intOk") is True)
            ok("N", "负面传入图", any("lowres" in str(x) for x in gd.get("neg", [])), gd.get("neg"))

            # ============ O 持久化 ============
            print("\n[O] 持久化")
            await ev("(function(){document.querySelector('#seedSetText').value='777\\n888';"
                     "document.querySelector('#seedSetText').dispatchEvent(new Event('input'));save();return 1;})()")
            await asyncio.sleep(0.5)
            ok("O", "种子写入 state", (await ev("JSON.stringify(state.seedSet)")) == "[777,888]",
               await ev("JSON.stringify(state.seedSet)"))
            ls = await ev("Object.keys(localStorage).length")
            ok("O", "localStorage 有配置", (ls or 0) > 0, f"{ls} 项")



            # ============ R 图片亮度 ============
            print("\n[R] 图片亮度")
            ok("R", "滑块存在", await ev("!!document.querySelector('#bri')") is True)
            ok("R", "在顶栏", await ev("(function(){const e=document.querySelector('#bri');return !!(e&&e.closest('header'));})()") is True)
            ok("R", "setBrightness 函数", (await ev("typeof setBrightness")) == "function")
            await ev("(function(){const e=document.querySelector('#bri');e.value=60;e.dispatchEvent(new Event('input'));return 1;})()")
            await asyncio.sleep(0.3)
            v1 = await ev("getComputedStyle(document.documentElement).getPropertyValue('--imgb').trim()")
            ok("R", "调到 0.60", v1 == "0.60", v1)
            ok("R", "重置函数", (await ev("typeof resetBrightness")) == "function")
            await ev("resetBrightness()")
            await asyncio.sleep(0.2)
            ok("R", "回到 100%", (await ev("document.querySelector('#briVal').textContent")) == "100%")

            # ============ Q 首屏 ============
            print("\n[Q] 首屏介绍")
            ok("Q", "sec0 存在", await ev("!!document.querySelector('#sec0')") is True)
            firstid = await ev("[...document.querySelectorAll('.card[id]')].map(x=>x.id)[0]")
            ok("Q", "排在第一位", firstid == "sec0", firstid)
            intro = await ev("document.querySelector('#sec0').innerText")
            ok("Q", "有功能说明", "能做什么" in str(intro) or "词槽实验" in str(intro), str(intro)[:50])
            ok("Q", "有流程", "设场景" in str(intro))
            await asyncio.sleep(1.5)
            ncv = await ev("document.querySelectorAll('#coverFrame img').length")
            ok("Q", "单张封面图", ncv == 1, f"{ncv} 张")
            nall = await ev("covers.length")
            ok("Q", "封面总数", isinstance(nall, int) and nall >= 1, f"{nall} 张")
            i0 = await ev("coverIdx")
            await ev("nextCover()")
            await asyncio.sleep(0.3)
            i1 = await ev("coverIdx")
            ok("Q", "能切下一张", i1 == (i0 + 1) % nall, f"{i0}→{i1}")
            await ev("prevCover()")
            await asyncio.sleep(0.3)
            ok("Q", "能切上一张", (await ev("coverIdx")) == i0, i0)
            nd = await ev("document.querySelectorAll('#coverDots i').length")
            ok("Q", "指示点", nd == nall, f"{nd}")
            cj = await ev("(async function(){const r=await fetch('covers.json?t='+Date.now(),{cache:'no-store'});"
                          "if(!r.ok) return 'HTTP'+r.status;const d=await r.json();return 'files:'+(d.files||[]).length;})()")
            ok("Q", "covers.json", str(cj).startswith("files:"), str(cj))
            ok("Q", "换一批函数", (await ev("typeof shuffleCovers")) == "function")
            ok("Q", "恢复默认函数", (await ev("typeof resetCovers")) == "function")
            ok("Q", "持久化函数", (await ev("typeof saveMyCovers")) == "function")
            ok("Q", "加图函数", (await ev("typeof onCoverFiles")) == "function")


            # ============ S 顶栏信息 ============
            print("\n[S] 顶栏张数/预计/进度")
            await ev("updateCount()")
            await asyncio.sleep(0.5)
            ok("S", "张数显示", "张" in str(await ev("document.getElementById('hpCount').textContent")))
            ok("S", "预计时间", str(await ev("document.getElementById('hpEta').textContent")) not in ("—",""))
            ok("S", "进度条存在", await ev("!!document.getElementById('hpBar')") is True)
            await ev("(function(){runInfo2.done=50;runInfo2.total=100;updateHeaderPlan();return 1;})()")
            await asyncio.sleep(0.3)
            ok("S", "进度可更新", str(await ev("document.getElementById('hpPct').textContent")) == "50%")
            await ev("(function(){runInfo2.done=0;runInfo2.total=0;updateHeaderPlan();return 1;})()")
            ok("S", "简单版有数据分析", await ev("getComputedStyle(document.getElementById('sec10')).display") != "none")
            ok("S", "目录有数据分析", await ev("!!document.querySelector('#toc a[data-for=sec10]')") is True)
            await ev("setMode('simple')")
            await asyncio.sleep(0.4)
            ok("S", "简单版隐藏预检", await ev("getComputedStyle(document.getElementById('sec3')).display") == "none")
            await ev("setMode('advanced')")
            await asyncio.sleep(0.3)


            # ============ U 进阶版布局 / 词槽插入 ============
            print("\n[U] 进阶版布局与词槽插入")
            await ev("setMode('advanced')")
            await asyncio.sleep(0.3)
            vis_adv = str(await ev("[...document.querySelectorAll('.card[id]')].filter(x=>getComputedStyle(x).display!=='none').map(x=>x.id).join(',')"))
            await ev("setMode('simple')")
            await asyncio.sleep(0.4)
            vis_simple = str(await ev("[...document.querySelectorAll('.card[id]')].filter(x=>getComputedStyle(x).display!=='none').map(x=>x.id).join(',')"))
            ok("U", "进阶版展开全部区块",
               all(s in vis_adv.split(",") for s in ("sec3", "sec5", "sec6", "sec7")), vis_adv)
            ok("U", "简单版保留主流程",
               all(s in vis_simple.split(",") for s in ("sec1", "sec2", "sec4", "sec8", "sec10")), vis_simple)
            sub = [s for s in vis_adv.split(",") if s in vis_simple.split(",")]
            ok("U", "两模式区块顺序一致", sub == vis_simple.split(","), f"{vis_simple} vs {sub}")
            ok("U", "简单版隐藏进阶按钮",
               (await ev("(function(){const b=document.querySelector('#rerunLowBtn');"
                         "return !b||getComputedStyle(b).display==='none';})()")) is True)
            await ev("setMode('advanced')")
            await asyncio.sleep(0.3)

            # 切换模式不跳走：以 ② 词槽 为锚点
            await ev("(function(){const y=document.querySelector('#sec2').offsetTop-100;"
                     "window.scrollTo({top:y,behavior:'instant'});return 1;})()")
            await asyncio.sleep(0.35)
            t0 = await ev("Math.round(document.querySelector('#sec2').getBoundingClientRect().top)")
            await ev("setMode('simple')")
            await asyncio.sleep(0.4)
            t1 = await ev("Math.round(document.querySelector('#sec2').getBoundingClientRect().top)")
            ok("U", "切换模式不跳走", isinstance(t0, int) and isinstance(t1, int) and abs(t0 - t1) <= 4,
               f"{t0}->{t1}")
            await ev("setMode('advanced')")
            await asyncio.sleep(0.3)

            # 词槽按钮：末尾 / 中间 / 选区替换
            await ev("""(function(){
              state.slots=[{name:'光线',mode:'single',words:'soft light\\nhard light'},
                           {name:'氛围',mode:'single',words:'warm tone\\ncool tone'}];
              renderSlots();
              const ta=document.querySelector('#scene');
              ta.value='1girl, white dress'; ta.dispatchEvent(new Event('input'));
              return 1;})()""")
            await asyncio.sleep(0.4)
            nch = await ev("document.querySelectorAll('#insBtns .inschip').length")
            ok("U", "按钮数 = 词槽 + 外部 3", (nch or 0) == 5, nch)
            r = await ev("""(function(){
              const ta=document.querySelector('#scene');
              const chips=document.querySelectorAll('#insBtns .inschip');
              ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
              chips[0].click();
              const end=ta.value;
              ta.setSelectionRange(5,5);
              chips[1].click();
              const mid=ta.value;
              const i=mid.indexOf('white dress');
              ta.setSelectionRange(i, i+11);
              chips[0].click();
              return JSON.stringify({end:end, mid:mid, sel:ta.value, state:state.scene,
                lines:document.querySelector('#sceneGutter').children.length});})()""")
            du = json.loads(r) if str(r).startswith("{") else {}
            ok("U", "末尾插入", du.get("end") == "1girl, white dress, {光线}", du.get("end"))
            ok("U", "中间插入", du.get("mid") == "1girl, {氛围}, white dress, {光线}", du.get("mid"))
            ok("U", "选区替换", du.get("sel") == "1girl, {氛围}, {光线}, {光线}", du.get("sel"))
            ok("U", "插入后状态同步", du.get("state") == du.get("sel") and du.get("lines") == 1,
               f"state={du.get('state')} lines={du.get('lines')}")
            r = await ev("""(function(){setSlotPos('append');
              return JSON.stringify({s:state.slotPos, cfg:collectConfig().slotPos,
                dom:document.querySelector('#slotPos').value});})()""")
            ds = json.loads(r) if str(r).startswith("{") else {}
            ok("U", "拼接位置写进配置", ds.get("s") == "append" and ds.get("cfg") == "append"
               and ds.get("dom") == "append", str(ds))
            await ev("setSlotPos('placeholder')")


            # ============ T 外部提示词 + 兼容性 ============
            print("\n[T] 外部提示词")
            await ev("loadExt(false)")
            await asyncio.sleep(1)
            ok("T", "面板存在", await ev("!!document.getElementById('extSec')") is True)
            cnts = json.loads(await ev("JSON.stringify([extFiles('quality').length,extFiles('positive').length,extFiles('winner').length,extFiles('negative').length])"))
            ok("T", "四类都有文件", all(c>0 for c in cnts), str(cnts))
            ok("T", "四个卡片", (await ev("document.querySelectorAll('#extGrid .extcard').length")) == 4)
            a1 = await ev("document.querySelector('#extGrid .extcard .nm').textContent")
            await ev("extNav('quality',1)")
            await asyncio.sleep(0.3)
            a2 = await ev("document.querySelector('#extGrid .extcard .nm').textContent")
            ok("T", "能翻页", str(a1) != str(a2), f"{a1}->{a2}")
            await ev("setExtMode('quality','off');setExtMode('positive','off');setExtMode('winner','off');setExtMode('negative','off');updateCount();")
            await asyncio.sleep(0.4)
            off = await ev("combos().list.length")
            await ev("setExtMode('quality','one');updateCount();")
            await asyncio.sleep(0.3)
            one = await ev("combos().list.length")
            ok("T", "只用当前不放大", one == off, f"{one} vs {off}")
            r = await ev("(function(){try{const c=compatCheck('1girl, lowres, standing, sitting','lowres, standing');return JSON.stringify(c.issues.map(x=>x.k));}catch(e){return 'THROW '+e.message;}})()")
            ok("T", "兼容性检测不报错", str(r).startswith("["), str(r)[:60])
            ok("T", "检出正负冲突", "overlap" in str(r), str(r))
            ok("T", "检出互斥", "exclusive" in str(r), str(r))
            chk_neg = await ev("(function(){const c=compatCheck('1girl, lowres','lowres, bad');return c.neg;})()")
            ok("T", "负面自动去重", "lowres" not in str(chk_neg), str(chk_neg))
            ok("T", "有记录面板", await ev("!!document.getElementById('compatBox')") is True)

            # 用页面自己的计划、组图、结果卡和 IndexedDB，仅替换生成服务。
            print("\n[V] CPU 模拟实验")
            result = await ev(r"""(async()=>{
              const checks={}, sent=[], oldPost=jpost, oldGet=jget;
              const oldFetch=window.fetch;
              const oldConfig=collectConfig();
              let interruptAfter=2;
              try{
                jpost=async(path,body)=>{
                  if(path!=='/prompt') throw Error('意外写请求 '+path);
                  sent.push(body.prompt); return {prompt_id:'mock-'+sent.length};
                };
                jget=async(path)=>{
                  if(path==='/queue') return {queue_running:[],queue_pending:[]};
                  if(!path.startsWith('/history/mock-')) return oldGet(path);
                  const id=path.slice('/history/'.length);
                  const graph=sent[Number(id.slice(5))-1];
                  const save=Object.keys(graph).find(k=>graph[k].class_type==='SaveImage');
                  if(sent.length===interruptAfter) abortFlag=true;
                  return {[id]:{status:{completed:true},outputs:{[save]:{images:[{
                    filename:id+'.png',subfolder:'CPU-test',type:'output'
                  }]}}}};
                };
                for(const k of ['quality','positive','winner','negative']) setExtMode(k,'off');
                state.slots=[{name:'光线',mode:'single',allowEmpty:false,words:'soft light\nhard light'}];
                state.loras=[]; $('#stripWords').value=''; $('#slotPos').value='placeholder';
                $('#scene').value='portrait, {光线}'; setNegVal('lowres');
                $('#steps').value='25,30'; $('#cfg').value='5,7';
                $('#seedMode').value='fixedset'; $('#seedSetText').value='101\n202';
                const config=JSON.parse(JSON.stringify(collectConfig()));
                const describe=()=>plannedBatch().tasks.map(t=>[t.spec.prompt,t.spec.negative,t.spec.steps,t.spec.cfg,t.seed]);
                const before=JSON.stringify(describe());
                $('#seedSetText').value='0'; $('#cfg').value='1'; $('#steps').value='1'; applyConfig(config);
                checks['配置往返保留 16 个任务及种子顺序']=describe().length===16 && JSON.stringify(describe())===before;
                $('#steps').value='25'; $('#cfg').value='5'; renderFinal();
                const tasks=describe(); const preview=$('#finalNegText').value;
                checks['两种光线各使用两个相同种子']=JSON.stringify(tasks.map(t=>t[4]))==='[101,202,101,202]';
                await runAll(false);
                const partial=await idbGet('results');
                checks['中断点持久化 2/4']=sent.length===2 && partial.length===2 && runInfo2.total===4;
                interruptAfter=-1;
                state.results=[]; cachedPlan=null;
                await runAll(true);
                const records=state.results.slice();
                checks['重新读取清单后只补两个任务']=sent.length===4 && records.length===4 &&
                  new Set(records.map(r=>r.taskIndex)).size===4 && runInfo2.done===4;
                const inputs=g=>Object.values(g).filter(n=>n.class_type==='CLIPTextEncode').map(n=>n.inputs.text);
                checks['每个工作流与预览、结果记录一致']=preview==='lowres' && sent.length===4 &&
                  sent.every((g,i)=>JSON.stringify(inputs(g))===JSON.stringify(tasks[i].slice(0,2)) &&
                    records[i].negative===preview && records[i].prompt===tasks[i][0]);
                checks['无人工评分时没有优胜词']=records.length===4 && records.every(r=>!isRated(r)) && !calcWinners();
                $('#onlyUnscored').checked=true; rerenderCards();
                const card=$('#cards').children[0], selected=records[3];
                card.querySelectorAll('.scores button')[3].click();
                const rated=(await idbGet('results')).filter(isRated);
                checks['人工 3 分与未评区分，历史同步']=rated.length===1 && rated[0].score===3 &&
                  $('#cards').children.length===3 && (await idbGet('history'))[0].results.filter(isRated).length===1;
                $('#onlyUnscored').checked=false; rerenderCards(); $('#w').value='512'; setNegVal('changed');
                const top=$('#cards').firstElementChild;
                top.querySelector('.cardops button').click();
                for(let n=0;n<100 && state.results.length<7;n++) await new Promise(r=>setTimeout(r,20));
                const comparable=g=>Object.values(g).map(n=>{
                  const data={...n.inputs}; delete data.seed; delete data.filename_prefix; return [n.class_type,data];
                });
                checks['点重绘后的末张卡只换种子复验']=sent.length===7 && sent.slice(4).every(g=>
                  JSON.stringify(comparable(g))===JSON.stringify(comparable(sent[3]))) &&
                  inputs(sent[3])[0]!==inputs(sent[0])[0];
                state.results=records.slice(0,1);
                await refreshResults(false); state.results[0].score=4; state.results[0].auto=false;
                await persistScore(state.results[0]);
                const all=await idbGet('results');
                checks['旧页面刷新和评分保留七条记录']=all.length===7 && all[0].score===4 && all[3].score===3;
                state.results=records; records.forEach(r=>{r.score=3;r.auto=false;});
                renderWinners(); analyze();
                checks['同分标记并列']=!!$('#winnerBox').textContent.includes('并列') && Object.keys(state.__best).length===0;
                const reopened=(await idbGet('activeBatch')).id;
                await editDocuments(['results','pendingPrompt'],()=>({results:records.slice(0,3),
                  pendingPrompt:{batchId:reopened,index:3,pid:'mock-4'}}));
                const postCount=sent.length;
                await runAll(true);
                checks['恢复已提交并完成的任务不重复提交']=sent.length===postCount &&
                  state.results.length===4 && (await idbGet('pendingPrompt'))===null;
                // A minimal PNG metadata fixture; the test only reads the prompt chunk.
                const metadata=new TextEncoder().encode('prompt\0'+JSON.stringify(sent[3]));
                const png=new Uint8Array(8+12+metadata.length);
                png.set([137,80,78,71,13,10,26,10]); new DataView(png.buffer).setUint32(8,metadata.length);
                png.set([116,69,88,116],12); png.set(metadata,16);
                window.fetch=async()=>new Response(png);
                const recovered=await originalConditions({img:records[3].img});
                checks['旧图按 PNG 元数据恢复原工作流']=JSON.stringify(comparable(buildGraph(
                  recovered.prompt,recovered.steps,303,recovered.cfg,'cpu/test',recovered.negative,recovered.settings
                ).graph))===JSON.stringify(comparable(sent[3]));
                window.fetch=oldFetch; $('#trialN').value='2';
                await trialRunN();
                checks['试跑未评时不显示虚假命中率']=$('#preflightOut').textContent.includes('人工已评 0 张') &&
                  $('#preflightOut').textContent.includes('命中率 待评分');
                return JSON.stringify(checks);
              }finally{
                jpost=oldPost; jget=oldGet; window.fetch=oldFetch; applyConfig(oldConfig);
              }
            })()""")
            if str(result).startswith("{"):
                for name, passed in json.loads(result).items():
                    ok("V", name, passed)
            else:
                ok("V", "完整模拟流程", False, result)

            # 隔离的浏览器目录保存真实 DirectoryHandle，复用正常选择、刷新和编译入口。
            print("\n[W] 外部 TXT 文件夹")
            folder_checks = await ev(r"""(async()=>{
              const checks={}, picker=window.showDirectoryPicker;
              const root=await navigator.storage.getDirectory();
              const dir=await root.getDirectoryHandle('镜头 TXT',{create:true});
              const write=async(name,text)=>{
                const file=await dir.getFileHandle(name,{create:true});
                const writer=await file.createWritable(); await writer.write(text); await writer.close();
              };
              try{
                await write('1 soft.txt','# 说明\nsoft light\nstudio');
                await write('2 copy.txt','soft light, studio');
                await write("3 hard's.TXT",'rim light');
                await write('4 empty.txt','# 仅注释'); await write('ignore.md','no');
                await dir.getDirectoryHandle('子目录',{create:true});
                const config=collectConfig();
                applyConfig({...config,scene:'portrait',slots:[],steps:'20',cfg:'5',seedMode:'fixed',
                  repeat:1,negative:'lowres',stripWords:'',extLocalTemplate:'',extReplace:false});
                for(const k of ['quality','positive','winner','negative']) setExtMode(k,'off');
                const others=extFiles('quality').map(f=>f.file).join(',');
                window.showDirectoryPicker=async()=>dir;
                await pickExtFolder('positive'); setExtMode('positive','one');
                checks['任意文件夹每个 TXT 一条，忽略其它文件、注释、空项并去重']=
                  extFiles('positive').length===4 && extIncluded('positive').length===2 &&
                  extValues('positive')[0]==='soft light, studio';
                extNav('positive',1); renderFinal();
                checks['翻到下一个有效 TXT 后预览对应实际任务']=
                  extCurrent('positive').file==="3 hard's.TXT" &&
                  $('#finalPosText').value.includes('rim light') && $('#finalNegText').value==='lowres' &&
                  $('#finalPosText').value===plannedBatch().tasks[0].spec.prompt;
                setExtMode('positive','all'); finalIdx=0; renderFinal(); finalNav(1);
                checks['全部轮换有两组，末尾预览可逐组核对']=plannedBatch().tasks.length===2 &&
                  $('#finalPosText').value===plannedBatch().tasks[1].spec.prompt &&
                  $('#extSec').lastElementChild.id==='finalSec' &&
                  extFiles('quality').map(f=>f.file).join(',')===others;
                if(!state.extOpen.positive) toggleExtList('positive');
                const boxes=$('#extGrid').querySelectorAll('[data-k="positive"] .flist input:enabled');
                boxes[1].click();
                checks['特殊文件名勾选和预览一致']=extValues('positive').length===1 &&
                  !$('#finalPosText').value.includes('rim light');
                await write('1 soft.txt','window light'); await write('5 new.txt','overcast');
                await refreshExtFolder('positive');
                checks['原目录修改和新增 TXT 可直接刷新']=extFiles('positive').length===5 &&
                  extValues('positive').includes('window light') && extValues('positive').includes('overcast');
                delete selectedFolders.positive; await loadExt(false);
                checks['从 IndexedDB 恢复目录和 TXT']=selectedFolders.positive?.folder==='镜头 TXT' &&
                  extValues('positive').includes('window light');
                window.showDirectoryPicker=async()=>{throw new DOMException('取消','AbortError')};
                await pickExtFolder('positive');
                checks['取消选择保留原目录']=selectedFolders.positive?.folder==='镜头 TXT';
                await defaultExtFolder('positive');
                checks['可切回原素材目录']=!selectedFolders.positive && extFiles('positive').length>0;
                return JSON.stringify(checks);
              }finally{window.showDirectoryPicker=picker;}
            })()""")
            if str(folder_checks).startswith("{"):
                for name, passed in json.loads(folder_checks).items():
                    ok("W", name, passed)
            else:
                ok("W", "目录选择与重新读取", False, folder_checks)

            # ============ P 无报错 ============
            print("\n[P] 运行期报错")
            errs = await ev("JSON.stringify(window.__errs||[])")
            elist = json.loads(errs) if str(errs).startswith("[") else []
            ok("P", "无未捕获错误", len(elist) == 0, str(elist)[:150])

    finally:
        if "--keep" in sys.argv and any(not r[2] for r in RESULTS):
            print("\n(保留浏览器，手动查看)")
        else:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except Exception:
                proc.kill()

    total = len(RESULTS)
    bad = [r for r in RESULTS if not r[2]]
    print("\n" + "=" * 50)
    print(f"共 {total} 项，通过 {total - len(bad)}，失败 {len(bad)}")
    if bad:
        print("\n失败项：")
        for g, nm, _, dt in bad:
            print(f"  [{g}] {nm}   {dt}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    try:
        code = asyncio.run(asyncio.wait_for(main(), timeout=300))
    except asyncio.TimeoutError:
        print("\n!! 测试超时")
        code = 2
    sys.exit(code)
