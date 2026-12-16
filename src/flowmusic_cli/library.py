"""Content-addressed local audio references, versions and A/B audition."""

import json
from html import escape
from pathlib import Path

from .audit import checked, state
from .auth import Row
from .errors import Problem, invalid
from .manifest import local, save_new
from .media import audio_info, safe_path
from .preview import HEAD
from .store import Store, digest


def entry(store: Store, key: str, root: Path | None) -> Row:
    with store.open() as db:
        row = db.execute("SELECT * FROM library WHERE id=?", (key,)).fetchone()
    if not row:
        raise invalid("Unknown audio asset.")
    checked(Path(row["path"]), root)
    return dict(row) | {"tags": json.loads(row["tags"])}


def resolve(directory: Path, key: str, root: Path | None) -> Path:
    if not (directory / "catalog.sqlite").is_file():
        raise invalid("No audio library here.")
    store = Store(directory, readonly=True)
    row = entry(store, key, root)
    path = checked(Path(row["path"]), root)
    if state(path, key, root) != "ok":
        raise invalid("Asset missing or changed. Re-index the original audio.")
    return path


def metadata(p: Row, previous: Row) -> tuple[str, str, int]:
    title = p.get("title", previous["title"]).strip()
    raw = p.get("tags", ",".join(previous["tags"]))
    tags = list(dict.fromkeys(t.strip() for t in raw.split(",") if t.strip()))
    if not 1 <= len(title) <= 150 or len(tags) > 30 or any(len(t) > 50 for t in tags):
        raise invalid("Use a title up to 150 characters and up to 30 short tags.")
    return title, json.dumps(tags, ensure_ascii=False), p.get("rating", previous["rating"])


def add(store: Store, p: Row, root: Path | None) -> Row:
    path = safe_path(p["file"], root)
    seconds = audio_info(path)[0]
    asset = digest(path)
    parent = p.get("parent")
    family = entry(store, parent, root)["family"] if parent else asset
    title, tags, rating = metadata(p, {"title": path.stem, "tags": [], "rating": 0})
    with store.open() as db:
        old = db.execute("SELECT * FROM library WHERE id=?", (asset,)).fetchone()
        if old:
            checked(Path(old["path"]), root)
            if parent and parent != old["parent"]:
                raise invalid("Identical content already has a place in the revision tree.")
            if state(Path(old["path"]), asset, root) != "ok":
                db.execute("UPDATE library SET path=? WHERE id=?", (str(path), asset))
        else:
            db.execute(
                """INSERT INTO library(id,title,tags,rating,parent,family,path,duration)
                VALUES(?,?,?,?,?,?,?,?)""",
                (asset, title, tags, rating, parent, family, str(path), seconds),
            )
    return entry(store, asset, root) | {"reused": bool(old)}


def search(store: Store, p: Row, root: Path | None, family: str | None = None) -> list[Row]:
    query = p.get("query", "").casefold()
    tag = p.get("tag", "").casefold()
    results: list[Row] = []
    with store.open() as db:
        for row in db.execute(
            """SELECT * FROM library WHERE rating>=? AND
                (? IS NULL OR family=?) ORDER BY rowid DESC""",
            (p.get("min_rating", 0), family, family),
        ):
            tags: list[str] = json.loads(row["tags"])
            if tag and tag not in {t.casefold() for t in tags}:
                continue
            if query and query not in " ".join([row["title"], *tags]).casefold():
                continue
            try:
                checked(Path(row["path"]), root)
            except Problem:
                continue
            results.append(dict(row) | {"tags": tags})
            if len(results) >= p.get("limit", 1000):
                break
    return results


SCRIPT = """<p>点击 A / B 在同一时间点切换。音量保持原始混音。</p></main>
<script>
const audio=Array.from(document.querySelectorAll("audio"));
const buttons=Array.from(document.querySelectorAll("button"));
let current=0;
function swap(i){
  const t=audio[current].currentTime;
  audio[current].pause();
  current=i;
  const to=audio[i];
  to.currentTime=t<to.duration?t:0;
  to.play();
}
audio.forEach((a,i)=>{
 a.onplay=()=>{if(!a.paused){current=i;audio[1-i].pause();}};
 buttons[i].onclick=()=>swap(i);
});
document.onkeydown=e=>{
 if(e.ctrlKey||e.altKey||e.metaKey)return;
 if(e.key.toLowerCase()==="a")swap(0);
 if(e.key.toLowerCase()==="b")swap(1);
};
</script></html>"""


def compare(store: Store, p: Row, root: Path | None) -> Row:
    if p["first"] == p["second"]:
        raise invalid("Select two distinct revisions.")
    folder = safe_path(p["out_dir"], root)
    paths = [resolve(store.path.parent, p[k], root) for k in ("first", "second")]
    page = local("compare.html", folder, root)
    cards: list[str] = []
    outputs: list[Path] = []
    for key, label, path in zip(("first", "second"), ("A", "B"), paths, strict=True):
        item = entry(store, p[key], root)
        name = label + path.suffix.lower()
        outputs.append(local(name, folder, root))
        cards.append(
            f"<article><h2>{label} · {escape(item['title'])}"
            f"<button>切到 {label}</button></h2>"
            f'<audio controls preload="metadata" src="{name}"></audio></article>'
        )
    if any(x.exists() for x in [page, *outputs]):
        raise invalid("Use an empty comparison folder.")
    for path, out in zip(paths, outputs, strict=True):
        save_new(out, path.read_bytes())
    save_new(page, (HEAD + "<h1>版本试听</h1>" + "".join(cards) + SCRIPT).encode())
    return {"preview": str(page), "audio": [str(path) for path in outputs]}


def library(directory: Path, kind: str, p: Row, root: Path | None) -> Row:
    store = Store(directory)
    if kind == "library_add":
        return add(store, p, root)
    if kind == "library_list":
        return {"items": search(store, p, root)}
    if kind == "library_compare":
        return compare(store, p, root)
    item = entry(store, p["asset"], root)
    if kind == "library_update":
        with store.open() as db:
            db.execute(
                "UPDATE library SET title=?,tags=?,rating=? WHERE id=?",
                (*metadata(p, item), item["id"]),
            )
        return entry(store, item["id"], root)
    return item | {
        "state": state(Path(item["path"]), item["id"], root),
        "versions": search(store, {}, root, item["family"]),
    }
