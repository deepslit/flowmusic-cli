"""A local, self-contained, sample-aligned loop for reviewing a Flow Music edit."""

import base64
import json
from pathlib import Path

from .auth import Row
from .errors import invalid
from .manifest import save_new
from .media import audio_info, available
from .sound import RATE, STEREO, execute, inputs

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
<title>Flow Music · Edit review</title>
<style>
*{box-sizing:border-box}body{background:#111c20;color:#ebf4ee;font:16px system-ui;
margin:0;display:grid;min-height:100vh;place-items:center}
main{width:min(92%,760px);padding:clamp(15px,4vw,40px);background:#1c2d31;border-radius:24px}
header,footer{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;
font:14px monospace;color:#8aead0}h1{font-size:clamp(25px,5vw,46px);margin:24px 0 6px}
p{color:#b8c8c7;line-height:1.6}section{display:flex;gap:10px;flex-wrap:wrap;margin:24px 0}
button{flex:1;cursor:pointer;border:1px solid #648582;border-radius:12px;background:transparent;
padding:14px 9px;font:bold 16px system-ui;color:inherit;white-space:nowrap}
button[aria-pressed=true]{background:#86edcd;color:#102723}canvas{width:100%;height:142px}
figure{margin:24px 0 10px;position:relative}i{position:absolute;height:100%;width:2px;
top:0;background:white}small{color:#b5ceca}button:focus-visible{outline:3px solid #fbce83}
</style><main><header><b>FLOWMUSIC / A–B</b><span id="time"></span></header>
<h1>REGION</h1><p>Loop the edit and its transitions · 循环试听修改区域与前后衔接</p>
<figure><canvas width="1400" height="284"></canvas><i></i></figure>
<footer><span>BEGIN s</span><span>END s</span></footer>
<section><button aria-pressed="true">A · Original 原版</button>
<button aria-pressed="false">B · Edit 修改版</button>
<button id="play">▶ Play 播放</button></section>
<small>A / B · Switch in time 同步切换　 Space · Play or pause 播放或暂停</small></main>
<script>
const [start,end,left,right]=TIMES, raw=SAMPLES;
const buttons=document.querySelectorAll("button"), play=buttons[2];
const canvas=document.querySelector("canvas"), pen=canvas.getContext("2d");
const clock=document.querySelector("#time"), cursor=document.querySelector("i");
const tracks=raw.map(v=>new Int16Array(Uint8Array.from(atob(v),c=>c.charCodeAt(0)).buffer));
const length=tracks[0].length/2, duration=length/48000;
const x=t=>(t-left)/duration*canvas.width;
pen.fillStyle="#2b4145";pen.fillRect(0,0,1400,284);
pen.fillStyle="#39555a";pen.fillRect(x(start),0,x(end)-x(start),284);
tracks.forEach((t,j)=>{
 pen.fillStyle=j?"#ffcb82":"#86edcd";
 for(let i=0;i<1400;i+=5){
  let peak=0;
  for(let n=Math.floor(i*t.length/1400);n<Math.floor((i+5)*t.length/1400);n++)
   peak=Math.max(peak,Math.abs(t[n]));
  const h=1+peak/515;pen.fillRect(i,71+142*j-h,3,h*2);
 }
});
let ctx,origin,selected=0;
const gains=[];
function render(){
 const t=ctx?Math.max(0,ctx.currentTime-origin)%duration:0;
 cursor.style.left=t/duration*100+"%";
 clock.textContent="AB"[selected]+"  "+(left+t).toFixed(3)+" s";
 requestAnimationFrame(render);
}
function select(j){
 selected=j;
 [0,1].forEach(k=>{
   buttons[k].setAttribute("aria-pressed",String(k===j));
   if(ctx)gains[k].gain.setTargetAtTime(Number(k===j),ctx.currentTime,.002);
 });
}
async function toggle(){
 if(!ctx){
  ctx=new AudioContext();
  const sources=tracks.map((t,j)=>{
   const buf=ctx.createBuffer(2,length,48000);
   for(let k=0;k<2;k++){
    const a=buf.getChannelData(k);
    for(let n=0;n<length;n++)a[n]=t[2*n+k]/32768;
   }
   const node=ctx.createBufferSource(),gain=ctx.createGain();
   node.buffer=buf;node.loop=true;node.connect(gain);gain.connect(ctx.destination);
   gains.push(gain);gain.gain.value=Number(j===selected);return node;
  });
  origin=ctx.currentTime+.04;sources.forEach(s=>s.start(origin));
  await ctx.resume();
 }else if(ctx.state==="running")await ctx.suspend();else await ctx.resume();
 play.textContent=ctx.state==="running"?"Ⅱ Pause 暂停":"▶ Play 播放";
}
buttons[0].onclick=()=>select(0);buttons[1].onclick=()=>select(1);play.onclick=toggle;
document.onkeydown=e=>{
 if(e.altKey||e.ctrlKey||e.metaKey||e.repeat)return;
 if(e.key===" "){e.preventDefault();toggle();}
 if(e.key.toLowerCase()==="a")select(0);
 if(e.key.toLowerCase()==="b")select(1);
};
render();
</script></html>"""


def snippet(path: Path, first: int, last: int) -> str:
    filt = f"{STEREO},atrim=start_sample={first}:end_sample={last}"
    pcm = execute([*inputs(path), "-map", "0:a:0", "-af", filt, "-f", "s16le", "pipe:1"]).stdout
    if len(pcm) != (last - first) * 4:
        raise invalid("Insufficient decoded audio. Shorten the range or context.")
    return base64.b64encode(pcm).decode("ascii")


def audition(original: Path, revision: Path, target: Path, p: Row) -> Row:
    if target.suffix.lower() != ".html":
        raise invalid("Use an .html output file.")
    available(target)
    start, end, context = (round(p[k] * RATE) for k in ("start", "end", "context"))
    if not 0 < end - start <= 60 * RATE:
        raise invalid("Choose an edit region up to 60 seconds.")
    files = (original, revision)
    common = min(round(audio_info(path)[0] * RATE) for path in files)
    if end > common:
        raise invalid("Both versions must contain the entire edit region.")
    first, last = max(0, start - context), min(common, end + context)
    times = [n / RATE for n in (start, end, first, last)]
    samples = [snippet(path, first, last) for path in files]
    page = (
        PAGE.replace("REGION", f"{times[0]:g} – {times[1]:g} s")
        .replace("BEGIN", f"{times[2]:g}")
        .replace("END s", f"{times[3]:g} s")
        .replace("TIMES", json.dumps(times))
        .replace("SAMPLES", json.dumps(samples))
    )
    save_new(target, page.encode("utf-8"))
    return {
        "preview": str(target),
        "start": times[0],
        "end": times[1],
        "loop_start": times[2],
        "loop_end": times[3],
        "frames": last - first,
        "rate": RATE,
    }
