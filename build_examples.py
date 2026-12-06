"""Build the original portable example assets without ComfyUI or third-party packages."""
import hashlib
import json
import math
from pathlib import Path
import struct
import zipfile
import zlib

ROOT=Path(__file__).resolve().parent

def dump(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2).encode('utf-8')

def png(size,side):
    pixels=bytearray()
    for y in range(size):
        pixels.append(0)
        for x in range(size):
            u=(x+.5)/size;v=(y+.5)/size
            a=(u-.5)/.29;b=(v-.49)/.29
            if a*a+b*b<1:
                z=math.sqrt(1-a*a-b*b)
                light=max(0,side*a*.55-b*.55+z*.62)
                c=[int(i*(.35+.65*light)) for i in (180,204,213)]
            else:
                shadow=math.exp(-((u-.5+side*.065)/.24)**2-((v-.79)/.045)**2)
                c=[int(i*(.88+.1*v-.28*shadow)) for i in (75,94,109)]
            pixels.extend(c)
    def chunk(t,b):
        return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(pixels),9))+chunk(b'IEND',b'')

def main():
    for folder in ['examples','templates','workflows','发行素材/封面']:(ROOT/folder).mkdir(parents=True,exist_ok=True)
    config=dict(app='promptlab',version=3,ckpt='',loras=[],w=512,h=512,steps='20',cfg='5',
                sampler='euler',scheduler='normal',seed='42',seedMode='fixed',repeat=1,
                scene='ceramic sphere, neutral background, {光线}',negative='text, watermark',
                slotPos='placeholder',slots=[dict(name='光线',mode='single',words='light from left\nlight from right',allowEmpty=False,enabled=True)],
                ext={k:dict(mode='off',idx=0) for k in ('positive','negative','quality','winner')})
    (ROOT/'templates/基础实验.json').write_bytes(dump(config))
    assets={}
    h=dict(config,id='studio-light-example-v1',kind='batch',title='球体光向 · 离线示例',time='示例',results=[])
    for i,(tag,side) in enumerate([('light from left',-1),('light from right',1)]):
        raw=png(480,side); digest=hashlib.sha256(raw).hexdigest()
        image='images/'+digest+'.png'; thumb='thumbs/'+digest+'.png'
        assets[image]=raw;assets[thumb]=png(144,side)
        (ROOT/'发行素材/封面'/('studio-'+str(i+1)+'.png')).write_bytes(raw)
        h['results'].append(dict(imageId='studio-'+str(i),asset=digest,mime='image/png',media=image,thumbnail=thumb,
              img=dict(filename='studio-'+str(i+1)+'.png',type='output',subfolder='example'),
              kind='batch',prompt=config['scene'].replace('{光线}',tag),negative=config['negative'],combo={'光线':tag},
              score=3 if i==0 else None,auto=False,preferred=i==0,seed=42,steps=20,cfg=5,
              settings=dict(ckpt='',loras=[],w=512,h=512,sampler='euler',scheduler='normal',autoScore=False),
              source='procedural illustration; parameters illustrate the example configuration'))
    with zipfile.ZipFile(ROOT/'examples/studio-light.zip','w',compression=zipfile.ZIP_STORED) as out:
        for path,raw in assets.items():out.writestr(path,raw)
        out.writestr('manifest.json',dump(dict(format='promptlab-experiment',version=1,run=h)))
    graph={}
    nodes=[];links=[]
    def add(typ,pos,inputs,outputs,widgets,api):
        idx=len(nodes)+1
        ports=[]
        for name,src,outslot,dtype in inputs:
            lid=len(links)+1
            links.append([lid,src,outslot,idx,len(ports),dtype])
            nodes[src-1]['outputs'][outslot]['links'].append(lid)
            ports.append(dict(name=name,type=dtype,link=lid))
            api[name]=[str(src),outslot]
        nodes.append(dict(id=idx,type=typ,pos=pos,size=[290,150],flags={},order=idx-1,mode=0,inputs=ports,
                          outputs=[dict(name=t,type=t,links=[]) for t in outputs],
                          properties={'Node name for S&R':typ},widgets_values=widgets))
        graph[str(idx)]={'class_type':typ,'inputs':api}
    ck='select-installed-checkpoint.safetensors'
    pos=h['results'][0]['prompt'];neg=config['negative']
    add('CheckpointLoaderSimple',[30,220],[],['MODEL','CLIP','VAE'],[ck],{'ckpt_name':ck})
    for i,txt in enumerate([pos,neg]):
        add('CLIPTextEncode',[370,40+i*200],[('clip',1,1,'CLIP')],['CONDITIONING'],[txt],{'text':txt})
    add('EmptyLatentImage',[370,460],[],['LATENT'],[512,512,1],dict(width=512,height=512,batch_size=1))
    add('KSampler',[730,140],[('model',1,0,'MODEL'),('positive',2,0,'CONDITIONING'),('negative',3,0,'CONDITIONING'),('latent_image',4,0,'LATENT')],['LATENT'],
        [42,'fixed',20,5,'euler','normal',1],dict(seed=42,steps=20,cfg=5,sampler_name='euler',scheduler='normal',denoise=1))
    add('VAEDecode',[1080,150],[('samples',5,0,'LATENT'),('vae',1,2,'VAE')],['IMAGE'],[],{})
    add('SaveImage',[1410,150],[('images',6,0,'IMAGE')],[],['promptlab/studio'],{'filename_prefix':'promptlab/studio'})
    (ROOT/'workflows/studio-api.json').write_bytes(dump(graph))
    (ROOT/'workflows/studio.json').write_bytes(dump(dict(last_node_id=7,last_link_id=len(links),nodes=nodes,links=links,groups=[],config={},extra={},version=.4)))
if __name__=='__main__':main()
