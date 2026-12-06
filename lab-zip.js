/* ZIP32. Exports use STORE because PNG/JPEG/WebP already carry compressed data. */
'use strict';
const PromptZip=(()=>{
  const table=Uint32Array.from({length:256},(_,n)=>{for(let i=0;i<8;i++) n=n&1?(n>>>1)^0xedb88320:n>>>1;return n>>>0;});
  function crc(bytes){let n=0xffffffff;for(const b of bytes)n=(n>>>8)^table[(n^b)&255];return (n^0xffffffff)>>>0;}
  function header(size,signature){const bytes=new Uint8Array(size),v=new DataView(bytes.buffer);v.setUint32(0,signature,true);return {bytes,v};}
  // 图片本身已经压缩，归档使用 ZIP STORE 保留原始字节。
  // Use ZIP STORE for already compressed images to preserve their original bytes.
  function pack(files){
    const local=[],central=[];let pos=0,cdSize=0;
    for(const [path,body] of files){
      const name=new TextEncoder().encode(path),sum=crc(body);
      const l=header(30,0x04034b50),c=header(46,0x02014b50);
      l.v.setUint16(4,20,true);l.v.setUint16(6,2048,true);l.v.setUint32(14,sum,true);
      l.v.setUint32(18,body.length,true);l.v.setUint32(22,body.length,true);l.v.setUint16(26,name.length,true);
      c.v.setUint16(4,20,true);c.v.setUint16(6,20,true);c.v.setUint16(8,2048,true);
      c.v.setUint32(16,sum,true);c.v.setUint32(20,body.length,true);c.v.setUint32(24,body.length,true);
      c.v.setUint16(28,name.length,true);c.v.setUint32(42,pos,true);
      local.push(l.bytes,name,body);central.push(c.bytes,name);pos+=30+name.length+body.length;cdSize+=46+name.length;
    }
    if(files.size>=65535||pos+cdSize>=0xffffffff) throw Error('单个实验包超过 ZIP32 上限');
    const end=header(22,0x06054b50);
    end.v.setUint16(8,files.size,true);end.v.setUint16(10,files.size,true);end.v.setUint32(12,cdSize,true);end.v.setUint32(16,pos,true);
    return new Blob([...local,...central,end.bytes],{type:'application/zip'});
  }
  async function unpack(blob){
    const bytes=new Uint8Array(await blob.arrayBuffer()),v=new DataView(bytes.buffer);
    const u16=i=>v.getUint16(i,true),u32=i=>v.getUint32(i,true);
    let end=bytes.length-22;
    while(end>=Math.max(0,bytes.length-65557)&&u32(end)!==0x06054b50)end--;
    if(end<0||u32(end)!==0x06054b50)throw Error('ZIP 尾部损坏');
    let off=u32(end+16);const out=new Map();
    for(let i=0;i<u16(end+10);i++){
      if(u32(off)!==0x02014b50) throw Error('ZIP 目录损坏');
      const method=u16(off+10),len=u32(off+20),raw=u32(off+24),nameLen=u16(off+28),local=u32(off+42);
      const name=new TextDecoder().decode(bytes.subarray(off+46,off+46+nameLen));
      if(u32(local)!==0x04034b50 || out.has(name)||method!==0||len!==raw)throw Error('请使用实验台导出的原始 ZIP 包');
      const start=local+30+u16(local+26)+u16(local+28),body=bytes.subarray(start,start+len);
      if(body.length!==len||crc(body)!==u32(off+16))throw Error('文件校验失败：'+name);
      out.set(name,body);off+=46+nameLen+u16(off+30)+u16(off+32);
    }
    return out;
  }
  return {pack,unpack};
})();