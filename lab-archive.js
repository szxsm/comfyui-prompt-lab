/* Shared by the V1 generator and its independent scoring page. */
'use strict';
const LabArchive=(()=>{
  let connection;
  function db(){
    if(!connection) connection=new Promise((resolve,reject)=>{
      const r=indexedDB.open('promptlab',1);
      r.onupgradeneeded=()=>r.result.createObjectStore('docs',{keyPath:'id'});
      r.onsuccess=()=>resolve(r.result);
      r.onerror=()=>{connection=null;reject(r.error);};
    });
    return connection;
  }
  async function read(id){
    const database=await db();
    return new Promise((resolve,reject)=>{
      const r=database.transaction('docs').objectStore('docs').get(id);
      r.onsuccess=()=>resolve(r.result?.val); r.onerror=()=>reject(r.error);
    });
  }
  async function edit(keys,fn){
    const database=await db();
    return new Promise((resolve,reject)=>{
      const tx=database.transaction('docs','readwrite'),store=tx.objectStore('docs'),docs={};
      let count=keys.length, result, error;
      tx.oncomplete=()=>resolve(result);
      tx.onabort=()=>reject(error||tx.error||Error('存储中止'));
      for(const key of keys){
        const req=store.get(key);
        req.onsuccess=()=>{
          docs[key]=req.result?.val;
          if(--count) return;
          try{
            result=fn(docs);
            for(const [id,val] of Object.entries(result)) store.put({id,val});
          }catch(e){error=e;tx.abort();}
        };
      }
    });
  }
  const keys=['results','history','activeBatch','pendingPrompt','currentExperiment'];
  const key=r=>r.imageId||JSON.stringify([r.img?.type||'output',r.img?.subfolder||'',r.img?.filename||'']);
  // 保留旧实验标识，把当前结果并入历史，使中断后仍可继续。
  // Keep experiment identities stable when folding current results into history.
  function snapshot(d,fallback={}){
    const plan=d.activeBatch, rows=d.results||[];
    const history=(d.history||[]).map(h=>h.id?h:{...h,id:crypto.randomUUID()});
    if(!plan && !rows.length) return {history};
    let id=plan?.id||d.currentExperiment;
    if(!id){
      const matching=history.find(h=>h.results?.length===rows.length && h.results.every((r,i)=>key(r)===key(rows[i])));
      id=matching?.id||crypto.randomUUID();
    }
    const prior=history.find(h=>h.id===id);
    const run={...fallback,...prior,...plan?.config,id,time:prior?.time||new Date().toLocaleString('zh-CN'),
      kind:prior?.kind||'batch',results:rows,plan:plan||prior?.plan||null,pending:d.pendingPrompt||null};
    return {currentExperiment:id,history:[run,...history.filter(h=>h.id!==id)]};
  }
  async function checkpoint(fallback){return edit(keys,d=>snapshot(d,fallback));}
  async function activate(id){
    return navigator.locks.request('promptlab-batch',{ifAvailable:true},async lock=>{
      if(!lock) throw Error('跑批期间请在独立打分台查看历史');
      return edit(keys,d=>{
        const {history}=snapshot(d);
        const run=history.find(h=>h.id===id);
        if(!run) throw Error('实验已不存在');
        if(run.kind==='trial') throw Error('请在独立打分台查看试跑');
        return {history,currentExperiment:id,results:run.results,activeBatch:run.plan||null,pendingPrompt:run.pending||null};
      });
    });
  }
  // 按实验与图片标识更新评分，只有活动实验才同步当前结果。
  // Update the selected experiment and image. Mirror the change into current results only for the active experiment.
  async function mark(id,image,patch){
    const k=key(image);
    return edit(['results','history','currentExperiment','activeBatch'],d=>{
      const h=(d.history||[]).find(x=>x.id===id), current=(d.activeBatch?.id||d.currentExperiment)===id;
      const changes={};
      if(h){const r=h.results.find(x=>key(x)===k);if(r){Object.assign(r,patch);changes.history=d.history;}}
      if(current){const r=(d.results||[]).find(x=>key(x)===k);if(r){Object.assign(r,patch);changes.results=d.results;}}
      return changes;
    });
  }
  const urls=new Map();
  function view(r){return '/view?'+new URLSearchParams({filename:r.img.filename,subfolder:r.img.subfolder||'',type:r.img.type||'output'});}
  async function original(r){
    if(r.asset){const blob=await read('asset:'+r.asset);if(blob) return blob;}
    const resp=await fetch(view(r));if(!resp.ok) throw Error('找不到图片 '+r.img.filename);
    const blob=await resp.blob();
    if(!blob.type.startsWith('image/')) throw Error('无效图片 '+r.img.filename);
    return blob;
  }
  async function url(r,thumb=false){
    if(!r.asset) return view(r);
    const id=(thumb?'thumb:':'asset:')+r.asset;
    if(!urls.has(id)){
      const blob=await read(id); if(!blob) return thumb?url(r,false):view(r);
      urls.set(id,URL.createObjectURL(blob));
    }
    return urls.get(id);
  }
  async function thumb(blob){
    const bmp=await createImageBitmap(blob);
    const scale=Math.min(1,320/Math.max(bmp.width,bmp.height));
    const c=document.createElement('canvas'); c.width=Math.max(1,Math.round(bmp.width*scale)); c.height=Math.max(1,Math.round(bmp.height*scale));
    c.getContext('2d').drawImage(bmp,0,0,c.width,c.height); bmp.close();
    return new Promise((res,rej)=>c.toBlob(b=>b?res(b):rej(Error('缩略图生成失败')),'image/png'));
  }
  async function hash(bytes){
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
  }
  function download(blob,name){const a=document.createElement('a'),u=URL.createObjectURL(blob);a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),60000);}
  async function cache(r){
    const image=await original(r),bytes=await image.arrayBuffer(),digest=await hash(bytes);
    const small=await thumb(image);
    await edit(['asset:'+digest],d=>d['asset:'+digest]?{}:{['asset:'+digest]:image,['thumb:'+digest]:small});
    r.asset=digest;
  }
  // 逐张读取原图并计算摘要；缺图时报告文件名，避免导出残缺实验。
  // Read and hash each original. Report missing files before producing the archive.
  async function exportRun(id){
    const runs=(await checkpoint()).history,run=structuredClone(runs.find(h=>h.id===id));
    if(!run) throw Error('请先选择实验');
    const files=new Map(), problems=[];
    for(const [i,r] of run.results.entries()){
      try{
        const blob=await original(r),data=new Uint8Array(await blob.arrayBuffer()),digest=await hash(data);
        const mime=blob.type.split(';')[0],ext=({'image/png':'png','image/jpeg':'jpg','image/webp':'webp'})[mime];
        if(!ext) throw Error('不支持的图片格式 '+mime);
        r.asset=digest;r.media='images/'+digest+'.'+ext;r.thumbnail='thumbs/'+digest+'.png';r.mime=mime;
        if(!files.has(r.media)){
          files.set(r.media,data);
          files.set(r.thumbnail,new Uint8Array(await (await thumb(blob)).arrayBuffer()));
        }
      }catch(e){problems.push('#'+(i+1)+' '+r.img.filename+' '+e.message);}
    }
    if(problems.length) throw Error('无法完整导出，请修复以下原图后重试：\n'+problems.join('\n'));
    run.pending=null;
    files.set('manifest.json',new TextEncoder().encode(JSON.stringify({format:'promptlab-experiment',version:1,run},null,2)));
    return PromptZip.pack(files);
  }
  // 先校验清单和图片，再用一笔事务写入；重复导入保留本地评分。
  // Validate the manifest and images before one atomic write. Re-import preserves local ratings.
  async function importRun(file){
    const files=await PromptZip.unpack(file);
    const doc=JSON.parse(new TextDecoder().decode(files.get('manifest.json')));
    const h=doc.run;
    if(doc.format!=='promptlab-experiment'||doc.version!==1||!h||typeof h.id!=='string'||!h.id||!Array.isArray(h.results))
      throw Error('无法识别实验包版本或数据');
    const assets={}; const ids=new Set();
    for(const [i,r] of h.results.entries()){
      if(!r.img||typeof r.img.filename!=='string'||typeof r.prompt!=='string'||!r.combo||typeof r.combo!=='object'||!(/^[a-f0-9]{64}$/).test(r.asset)||
        !(r.score==null || (Number.isInteger(r.score)&&r.score>=0&&r.score<=5))) throw Error('第 '+(i+1)+' 条记录无效');
      const bytes=files.get(r.media),small=files.get(r.thumbnail);
      if(!bytes||!small||await hash(bytes)!==r.asset) throw Error('原图缺失或校验失败：'+r.img.filename);
      if(!['image/png','image/jpeg','image/webp'].includes(r.mime)) throw Error('图片格式无效');
      const tag='asset:'+r.asset;
      if(!assets[tag]){
        assets[tag]=new Blob([bytes],{type:r.mime}); assets['thumb:'+r.asset]=new Blob([small],{type:'image/png'});
        for(const item of [assets[tag],assets['thumb:'+r.asset]]) (await createImageBitmap(item)).close();
      }
      r.imageId=r.imageId||h.id+':'+i;
      if(ids.has(r.imageId)) throw Error('图片记录 ID 重复');ids.add(r.imageId);
    }
    h.pending=null;
    const result=await edit(['history'],d=>{
      if((d.history||[]).some(x=>x.id===h.id)) return {};
      return {...assets,history:[h,...(d.history||[])]};
    });
    return {id:h.id,added:!!result.history};
  }
  return {db,edit,read,keys,key,snapshot,checkpoint,activate,mark,view,url,cache,original,exportRun,importRun,download};
})();