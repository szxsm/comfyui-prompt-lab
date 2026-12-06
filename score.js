'use strict';
const $=s=>document.querySelector(s),lib=LabArchive;
let runs=[],selected=location.hash.slice(1),limit=36,renderId=0;
const rated=r=>r.score!=null && !r.auto && !(r.score===3 && r.auto===undefined);
function node(tag,text){const el=document.createElement(tag);if(text!=null)el.textContent=text;return el;}
function current(){return runs.find(h=>h.id===selected);}
function report(e){$('#message').textContent=e.message||String(e);}
function action(id,fn){$(id).onclick=async()=>{const b=$(id);b.disabled=true;$('#message').textContent='';try{await fn();}catch(e){report(e);}finally{b.disabled=false;}};}
// 按同一站点的 IndexedDB 读取历史，选中的实验由其 ID 标识。
// Read history from same-origin IndexedDB and select the experiment by ID.
async function load(){
  runs=(await lib.checkpoint()).history;
  if(!runs.some(h=>h.id===selected))selected=runs[0]?.id||'';
  const select=$('#experiments');select.replaceChildren();
  for(const h of runs){
    const option=node('option',[(h.kind==='trial'?'试跑':'正式实验'),h.time||'',h.title||h.id.slice(0,8),h.results.length+' 张'].join(' · '));
    option.value=h.id;select.append(option);
  }
  select.value=selected;await render();
}
async function render(){
  const generation=++renderId,run=current(),box=$('#cards');box.replaceChildren();
  const rows=run?.results||[];
  $('#summary').textContent=run?'人工已评 '+rows.filter(rated).length+' / '+rows.length+' 张，优选 '+rows.filter(r=>r.preferred).length+' 张':'还没有实验。可以导入实验包或载入示例。';
  const visible=rows.filter(r=>(!$('#unrated').checked||!rated(r))&&(!$('#preferred').checked||r.preferred));
  $('#more').hidden=visible.length<=limit;
  for(const r of visible.slice(0,limit)){
    const card=node('article'),im=node('img');im.alt=r.img.filename;im.loading='lazy';card.append(im);
    lib.url(r,true).then(u=>{if(generation===renderId)im.src=u;}).catch(report);
    im.onclick=async()=>{try{$('#zoom img').src=await lib.url(r);$('#zoom').showModal();}catch(e){report(e);}};
    card.append(node('p',(r.kind==='trial'||run.kind==='trial'?'试跑':'正式')+' · '+r.img.filename+' · seed '+r.seed));
    const bar=node('div');bar.className='actions';
    async function change(patch){try{await lib.mark(run.id,r,patch);Object.assign(r,patch);await render();}catch(e){report(e);}}
    for(let n=0;n<=5;n++){
      const b=node('button',n),on=rated(r)&&r.score===n;b.setAttribute('aria-pressed',String(on));
      b.onclick=()=>change({score:on?null:n,auto:false});bar.append(b);
    }
    const pick=node('button','优选');pick.setAttribute('aria-pressed',String(!!r.preferred));pick.onclick=()=>change({preferred:!r.preferred});bar.append(pick);
    const details=node('details');details.append(node('summary','提示词与生成参数'),node('pre',JSON.stringify({
      positive:r.prompt,negative:r.negative??null,combo:r.combo,seed:r.seed,steps:r.steps,cfg:r.cfg,settings:r.settings??null
    },null,2)));card.append(bar,details);box.append(card);
  }
}
// 导入成功后刷新打分台并选中对应实验。
// Refresh the scoring page and select the experiment after import.
async function restore(file){const entry=await lib.importRun(file);selected=entry.id;await load();$('#message').textContent=entry.added?'实验已导入':'此实验已存在，已打开本地记录';}
$('#experiments').onchange=e=>{selected=e.target.value;limit=36;render();};
for(const id of ['#unrated','#preferred'])$(id).onchange=()=>{limit=36;render();};
$('#more').onclick=()=>{limit+=36;render();};
action('#refresh',load);
action('#imp',()=>$('#file').click());
$('#file').onchange=async e=>{try{if(e.target.files[0])await restore(e.target.files[0]);}catch(err){report(err);}finally{e.target.value='';}};
action('#sample',async()=>{const r=await fetch('examples/studio-light.zip');if(!r.ok)throw Error('找不到随附示例包');await restore(await r.blob());});
action('#exp',async()=>{if(!current())throw Error('请选择实验');$('#message').textContent='正在核对原图并打包…';lib.download(await lib.exportRun(selected),'实验_'+selected+'.zip');$('#message').textContent='实验包已导出';});
action('#analysis',()=>{const h=current();if(!h)throw Error('请选择实验');const {pending,plan,...experiment}=h;
  lib.download(new Blob([JSON.stringify({format:'promptlab-analysis',version:1,experiment,materials:plan?.materials||h.materials||{},taskCount:plan?.tasks?.length??null},null,2)],{type:'application/json'}),'分析_'+selected+'.json');});
window.addEventListener('focus',()=>load().catch(report));
load().catch(report);