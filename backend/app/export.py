import json
import re
from pathlib import Path
from . import db, engine, main


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def public_id(run):
    digits = re.sub(r"\D", "", run["created_at"] or "")[:14]
    return f"{digits}-{run['id']}" if digits else str(run["id"])


def export_run(rid, outdir, pid=None):
    pid = pid or str(rid)
    out = Path(outdir) / f"run-{pid}"
    dump(out / "series.json", main.series(rid))
    dump(out / "events.json", main.events(rid, 0, 300))
    dump(out / "members.json", main.members(rid))
    dump(out / "comments.json", main.comments(rid))
    dump(out / "teams.json", main.teams(rid))
    dump(out / "report.json", main.report(rid))
    run = dict(db.query("SELECT * FROM runs WHERE id=?", (rid,))[0])
    run["id"] = pid
    items = [engine.latest_summary(rid, q["qkey"]) for q in
             db.query("SELECT qkey FROM questions WHERE run_id=?", (rid,))]
    dump(out / "current.json", {"run": run, "items": items})


def export_all(outdir):
    out = Path(outdir)
    runs = main.runs()
    idmap = {r["id"]: public_id(r) for r in runs}
    for r in runs:
        export_run(r["id"], outdir, idmap[r["id"]])
    current_ids = set(idmap.values())
    old = []
    if (out / "runs.json").exists():
        try:
            old = json.loads((out / "runs.json").read_text(encoding="utf-8"))
        except Exception:
            old = []
    merged = [dict(r, id=idmap[r["id"]]) for r in runs]
    merged += [r for r in old if r.get("id") not in current_ids]
    merged.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    dump(out / "runs.json", merged)
    cur = main.current()
    if cur.get("run"):
        cur["run"] = dict(cur["run"], id=idmap.get(cur["run"]["id"], cur["run"]["id"]))
    dump(out / "current.json", cur)
    cfg = main.config()
    cfg["key_configured"] = False
    dump(out / "config.json", cfg)
