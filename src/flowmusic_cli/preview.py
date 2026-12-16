"""Portable HTML for comparing local mix lengths. No network resources."""

from html import escape
from pathlib import Path

from .auth import Row
from .errors import invalid
from .manifest import save_new

HEAD = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none';style-src 'unsafe-inline';media-src 'self' file:;
 script-src 'unsafe-inline'">
<title>短视频配乐试听</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f3ec;color:#1c302d;
font:16px/1.5 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:870px;margin:5vh auto;padding:0 20px}
header{font:bold 13px monospace;letter-spacing:.13em;color:#376963}
h1{font-size:clamp(26px,5vw,43px);line-height:1.15;margin:16px 0;overflow-wrap:anywhere}
p{color:#566660;font-size:14px}
article{padding:20px 24px;background:white;border:1px solid #dce2db;border-radius:16px;
margin:16px 0;box-shadow:0 5px 22px #39483b08}
h2{font-size:21px;margin:0 0 14px;display:flex;align-items:center;justify-content:space-between}
a{color:#267369;font-size:14px;font-weight:500;text-underline-offset:4px}
audio{width:100%;height:42px;margin-top:14px}
nav{position:relative;background:#f2f4f3;border-radius:6px;height:12px;overflow:hidden}
i{display:block;height:100%;position:absolute}
div{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
button{font:inherit;font-size:13px;border:none;border-radius:5px;cursor:pointer;
background:#f5f6f2;padding:6px 10px;color:inherit;overflow-wrap:anywhere}
button:before{content:"";border-left:4px solid var(--tone);margin-right:6px}
button:hover,button.active{background:#1c3835;color:#fff}b{font-variant-numeric:tabular-nums}
</style><main><header>FLOW MUSIC &nbsp; / &nbsp; CUTS</header>"""

END = """</main><script>
if(!navigator.language.toLowerCase().startsWith("zh")){
  document.documentElement.lang="en";
  document.title="Soundtrack cuts";
  const title=document.querySelector("h1");
  title.textContent=title.textContent.split(" · ").pop();
  document.querySelector("main>p").textContent=
    "Choose a cue to listen from that point. Switching cuts pauses the previous player.";
  for(const h of document.querySelectorAll("h2")){
    h.firstChild.textContent=h.firstChild.textContent.replace(" 秒"," s");
    h.querySelector("a").textContent="Download WAV ↓";
  }
}
const all=[...document.querySelectorAll('audio')];
for(const el of all){
  const buttons=[...el.parentNode.querySelectorAll('button')];
  el.onplay=()=>all.forEach(other=>{if(el!==other)other.pause()});
  for(const b of buttons)b.onclick=()=>{el.currentTime=Number(b.dataset.start);el.play()};
  el.ontimeupdate=()=>buttons.forEach(b=>b.classList.toggle('active',
    el.currentTime>=Number(b.dataset.start)&&el.currentTime<Number(b.dataset.end)));
}
</script></html>"""

COLORS = ("#5aac9d", "#eeb65c", "#739ab5", "#df876d")


def card(cut: Row) -> str:
    length = cut["seconds"]
    filename = escape(Path(cut["audio"]["path"]).name)
    bars: list[str] = []
    labels: list[str] = []
    for i, c in enumerate(cut["cues"]):
        color = COLORS[i % len(COLORS)]
        start, end = c["start"], c["end"]
        bars.append(
            f'<i style="left:{start * 100 / length:.4f}%;width:{(end - start) * 100 / length:.4f}%;'
            f'background:{color}"></i>'
        )
        labels.append(
            f'<button data-start="{start}" data-end="{end}" style="--tone:{color}">'
            f"<b>{start:g}s</b> {escape(c['label'])}</button>"
        )
    return (
        f'<article><h2>{length} 秒<a href="{filename}" download>下载 WAV ↓</a></h2>'
        f"<nav>{''.join(bars)}</nav><div>{''.join(labels)}</div>"
        f'<audio controls preload="metadata" src="{filename}"></audio></article>'
    )


def preview(path: Path, name: str, cuts: list[Row]) -> str:
    intro = (
        f"<h1>{escape(name)}</h1>"
        "<p>点击段落从对应位置试听。切换版本时自动暂停上一首。所有音频均在本地。</p>"
    )
    raw = (HEAD + intro + "".join(map(card, cuts)) + END).encode()
    if path.exists():
        if path.stat().st_size != len(raw) or path.read_bytes() != raw:
            raise invalid("Preview exists with different contents. Use another directory.")
    else:
        save_new(path, raw)
    return str(path)
