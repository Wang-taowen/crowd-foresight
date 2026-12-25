import json
from pathlib import Path
from . import db, engine, main


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def export_run(rid, outdir):
    out = Path(outdir) / f"run-{rid}"
    dump(out / "series.json", main.series(rid))
    dump(out / "events.json", main.events(rid, 0, 300))
    dump(out / "members.json", main.members(rid))
    dump(out / "comments.json", main.comments(rid))
    dump(out / "teams.json", main.teams(rid))
    dump(out / "report.json", main.report(rid))
    run = db.query("SELECT * FROM runs WHERE id=?", (rid,))[0]
    items = [engine.latest_summary(rid, q["qkey"]) for q in
             db.query("SELECT qkey FROM questions WHERE run_id=?", (rid,))]
    dump(out / "current.json", {"run": run, "items": items})


def export_all(outdir):
    out = Path(outdir)
    for r in main.runs():
        export_run(r["id"], outdir)
    dump(out / "runs.json", main.runs())
    dump(out / "current.json", main.current())
    cfg = main.config()
    cfg["key_configured"] = False
    dump(out / "config.json", cfg)
