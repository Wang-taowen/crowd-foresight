import json
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import db, engine
from .config import FRONTEND_DIR, MODEL, COST_LIMIT_YUAN, PRICE_IN, PRICE_OUT, API_KEY

app = FastAPI(title="众包智能体推演平台")
db.init_db()

class RunReq(BaseModel):
    mode: str = "full"
    seed: int = 42

class JudgeReq(BaseModel):
    qkey: str
    outcome: int

def get_run_or_404(rid):
    rows = db.query("SELECT * FROM runs WHERE id=?", (rid,))
    if not rows:
        raise HTTPException(404, "运行不存在")
    return rows[0]

@app.get("/api/health")
def health():
    return {"ok": True, "model": MODEL}

@app.get("/api/config")
def config():
    return {"model": MODEL, "cost_limit": COST_LIMIT_YUAN,
            "price_in": PRICE_IN, "price_out": PRICE_OUT,
            "key_configured": bool(API_KEY) and "填入" not in API_KEY}

@app.get("/api/runs")
def runs():
    return db.query("SELECT id,mode,status,total_days,current_day,member_count,cost_yuan,calls,created_at "
                    "FROM runs ORDER BY id DESC LIMIT 10")

@app.post("/api/runs")
async def create_run(req: RunReq):
    if req.mode not in ("full", "demo"):
        raise HTTPException(400, "mode 只能是 full 或 demo")
    try:
        rid = engine.start(req.mode, req.seed)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": rid}

@app.get("/api/runs/current")
def current():
    rows = db.query("SELECT * FROM runs ORDER BY id DESC LIMIT 1")
    if not rows:
        return {"run": None}
    run = rows[0]
    questions = db.query("SELECT qkey FROM questions WHERE run_id=?", (run["id"],))
    return {"run": run, "items": [engine.latest_summary(run["id"], q["qkey"]) for q in questions]}

@app.post("/api/runs/{rid}/pause")
def pause(rid: int):
    get_run_or_404(rid)
    engine.pause(rid)
    return {"ok": True}

@app.post("/api/runs/{rid}/resume")
async def resume(rid: int):
    get_run_or_404(rid)
    engine.resume(rid)
    return {"ok": True}

@app.get("/api/runs/{rid}/series")
def series(rid: int):
    get_run_or_404(rid)
    out = {}
    for q in db.query("SELECT qkey FROM questions WHERE run_id=?", (rid,)):
        out[q["qkey"]] = db.query(
            "SELECT day,seq,mean_prob,n_members FROM snapshots WHERE run_id=? AND qkey=? ORDER BY seq",
            (rid, q["qkey"]))
    return out

@app.get("/api/runs/{rid}/events")
def events(rid: int, after: int = 0, limit: int = 300):
    return db.query("SELECT * FROM events WHERE run_id=? AND id>? ORDER BY id DESC LIMIT ?",
                    (rid, after, limit))

@app.get("/api/runs/{rid}/members")
def members(rid: int):
    rows = db.query("SELECT * FROM members WHERE run_id=? ORDER BY is_pro DESC, alias", (rid,))
    out = []
    for m in rows:
        item = {k: m[k] for k in ("alias", "is_pro", "region", "age_band", "edu", "join_day")}
        item["persona"] = json.loads(m["persona"])
        for qkey in ("Q1", "Q2"):
            f = db.query("SELECT prob,version FROM forecasts WHERE run_id=? AND qkey=? AND alias=? "
                         "ORDER BY id DESC LIMIT 1", (rid, qkey, m["alias"]))
            item[qkey] = f[0] if f else None
        out.append(item)
    return out

@app.get("/api/runs/{rid}/comments")
def comments(rid: int):
    return db.query("SELECT * FROM comments WHERE run_id=? ORDER BY id DESC LIMIT 200", (rid,))

@app.get("/api/runs/{rid}/forecasts")
def forecasts(rid: int, qkey: str = "Q1"):
    return db.query("SELECT * FROM forecasts WHERE run_id=? AND qkey=? ORDER BY id DESC LIMIT 150",
                    (rid, qkey))

@app.get("/api/runs/{rid}/teams")
def teams(rid: int):
    return db.query("SELECT * FROM teams WHERE run_id=? ORDER BY id", (rid,))

@app.get("/api/runs/{rid}/report")
def report(rid: int):
    get_run_or_404(rid)
    summaries = db.query("SELECT * FROM summaries WHERE run_id=? ORDER BY id", (rid,))
    questions = db.query("SELECT * FROM questions WHERE run_id=?", (rid,))
    stats = {}
    for q in questions:
        qkey = q["qkey"]
        total = db.query("SELECT COUNT(*) AS c FROM forecasts WHERE run_id=? AND qkey=?", (rid, qkey))[0]["c"]
        pro = db.query("SELECT COUNT(*) AS c FROM forecasts f JOIN members m ON f.alias=m.alias AND f.run_id=m.run_id "
                       "WHERE f.run_id=? AND f.qkey=? AND m.is_pro=1", (rid, qkey))[0]["c"]
        people = db.query("SELECT COUNT(DISTINCT alias) AS c FROM forecasts WHERE run_id=? AND qkey=?",
                          (rid, qkey))[0]["c"]
        stats[qkey] = {"submissions": total, "pro_submissions": pro, "people": people}
    return {"summaries": summaries, "items": [engine.latest_summary(rid, q["qkey"]) for q in questions],
            "questions": questions, "stats": stats}

@app.post("/api/runs/{rid}/adjudicate")
def adjudicate(rid: int, req: JudgeReq):
    get_run_or_404(rid)
    item = engine.latest_summary(rid, req.qkey)
    if item["crowd"] is None:
        raise HTTPException(400, "本题还没有预测数据")
    y = 1 if req.outcome else 0
    crowd_p = item["crowd"] / 100
    expert_p = item["expert"] / 100
    result = {"qkey": req.qkey, "outcome": y,
              "crowd_brier": round((crowd_p - y) ** 2, 4),
              "expert_brier": round((expert_p - y) ** 2, 4),
              "crowd": item["crowd"], "expert": item["expert"]}
    db.execute("INSERT INTO summaries(run_id,qkey,kind,content) VALUES(?,?,?,?)",
               (rid, req.qkey, "brier", json.dumps(result, ensure_ascii=False)))
    return result

@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")

app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")
