import asyncio
import json
import random
from . import db, llm, seed

_tasks = {}

FORECAST_SCHEMA = (
    '只输出 JSON 对象，字段为 prob（0到100的整数，表示成功概率百分数）、'
    'rationale（中文理由，200字以内，写出具体依据）、'
    'evidence_ids（你参考的证据编号数组，没有可填空数组）、'
    'trigger（首报或本次改报的触发原因，一句话）。'
)

def log_event(run_id, day, etype, alias=None, qkey=None, payload=None):
    db.execute("INSERT INTO events(run_id,day,etype,alias,qkey,payload) VALUES(?,?,?,?,?,?)",
               (run_id, day, etype, alias, qkey, json.dumps(payload, ensure_ascii=False) if payload is not None else None))

def get_members(run_id):
    rows = db.query("SELECT * FROM members WHERE run_id=?", (run_id,))
    for r in rows:
        r["persona"] = json.loads(r["persona"])
    return rows

def visible_evidence(day, total_days, qkey):
    frac = day / total_days
    return db.query("SELECT id,summary,pub_date FROM evidence WHERE unlock_frac<=? AND qkeys LIKE ?",
                    (frac, f"%{qkey}%"))

def new_evidence_today(day, total_days, qkey):
    lo, hi = (day - 1) / total_days, day / total_days
    return db.query("SELECT id FROM evidence WHERE unlock_frac>? AND unlock_frac<=? AND qkeys LIKE ?",
                    (lo, hi, f"%{qkey}%"))

def latest_forecasts(run_id, qkey):
    return db.query(
        "SELECT f.* FROM forecasts f JOIN (SELECT alias,MAX(id) AS mid FROM forecasts "
        "WHERE run_id=? AND qkey=? GROUP BY alias) t ON f.id=t.mid", (run_id, qkey))

def snapshot(run_id, qkey, day):
    rows = latest_forecasts(run_id, qkey)
    if not rows:
        return None
    mean = round(sum(r["prob"] for r in rows) / len(rows), 2)
    seq = db.query("SELECT COUNT(*) AS c FROM snapshots WHERE run_id=? AND qkey=?", (run_id, qkey))[0]["c"] + 1
    db.execute("INSERT INTO snapshots(run_id,qkey,day,seq,mean_prob,n_members) VALUES(?,?,?,?,?,?)",
               (run_id, qkey, day, seq, mean, len(rows)))
    return mean

def member_history(run_id, qkey, alias):
    return db.query("SELECT prob,rationale,version FROM forecasts WHERE run_id=? AND qkey=? AND alias=? "
                    "ORDER BY id DESC LIMIT 1", (run_id, qkey, alias))

async def do_forecast(run, q, member, day, total_days, mean_info, rng):
    persona = member["persona"]
    alias = member["alias"]
    qkey = q["qkey"]
    ev = visible_evidence(day, total_days, qkey)
    ev_text = "\n".join(f"[{e['id']}]（{e['pub_date']}）{e['summary']}" for e in ev) or "暂无证据"
    history = member_history(run["id"], qkey, alias)
    comments = db.query(
        "SELECT alias,text FROM comments WHERE run_id=? AND qkey=? AND target_alias=? ORDER BY id DESC LIMIT 3",
        (run["id"], qkey, alias))
    comment_text = "\n".join(f"{c['alias']}评论你：{c['text']}" for c in comments) or "无"
    role = "受过训练的资深预测者，习惯先找基准概率再用证据调整" if member["is_pro"] else "通识背景的普通预测者，凭公开信息与直觉判断"
    system = (
        f"你是众包预测平台上的预测者{alias}，{role}。"
        f"你的背景为{member['region']}、{member['age_band']}、{member['edu']}。"
        "时间设定为2024年秋季，你只能依据题目给出的证据与常识推理，不得使用2024年12月之后发生的事实。"
        f"你对本题的初始直觉概率约为{persona['base_q1' if qkey=='Q1' else 'base_q2']}%，"
        "可以参考他人观点，但要形成自己的判断，概率允许偏离直觉。"
        + FORECAST_SCHEMA)
    parts = [
        f"【题目{qkey}】{q['title']}", q["detail"],
        f"【当前进度】开放期第{day}天，共{total_days}天",
        f"【可见证据】\n{ev_text}",
        f"【平台现状】{mean_info}",
        f"【针对你的评论】{comment_text}",
    ]
    if history:
        parts.append(f"【你上一次的预测】{history[0]['prob']}%，理由为{history[0]['rationale']}，"
                     "本次请说明维持或修订的判断")
    else:
        parts.append("【任务】这是你首次回答本题，请给出概率与理由")
    text, _ = await llm.chat(run["id"], system, "\n\n".join(parts), max_tokens=600, json_mode=True)
    data = llm.parse_json(text)
    prob = max(0, min(100, int(round(float(data.get("prob", 50))))))
    rationale = str(data.get("rationale", ""))[:400]
    ev_ids = json.dumps(data.get("evidence_ids", []), ensure_ascii=False)
    trigger = str(data.get("trigger", ""))[:100]
    version = (history[0]["version"] + 1) if history else 1
    db.execute("INSERT INTO forecasts(run_id,qkey,alias,prob,rationale,evidence_ids,trigger,version,day) "
               "VALUES(?,?,?,?,?,?,?,?,?)",
               (run["id"], qkey, alias, prob, rationale, ev_ids, trigger, version, day))
    mean = snapshot(run["id"], qkey, day)
    log_event(run["id"], day, "改报" if history else "首报", alias, qkey,
              {"prob": prob, "rationale": rationale, "mean": mean, "version": version})
    return {"alias": alias, "prob": prob, "rationale": rationale}

async def do_comment(run, q, target, member, day):
    system = (f"你是众包预测平台上的预测者{member['alias']}，正在异步讨论区发言。"
              "时间设定为2024年秋季。直接输出评论正文，中文100字以内，"
              "可以质疑对方论据、补充遗漏因素、请教判定标准，语气自然，不要客套话。")
    user = (f"【题目】{q['title']}\n【对方预测】{target['alias']}给出{target['prob']}%，"
            f"理由为{target['rationale']}\n【任务】针对这条预测写一条评论")
    text, _ = await llm.chat(run["id"], system, user, max_tokens=200)
    likes = random.Random(f"{run['id']}-{day}-{member['alias']}").randint(0, 4)
    db.execute("INSERT INTO comments(run_id,qkey,alias,target_alias,text,likes,day) VALUES(?,?,?,?,?,?,?)",
               (run["id"], q["qkey"], member["alias"], target["alias"], text.strip()[:300], likes, day))
    log_event(run["id"], day, "评论", member["alias"], q["qkey"],
              {"target": target["alias"], "text": text.strip()[:300]})

async def do_team(run, q, members, day):
    pros = [m for m in members if m["is_pro"]] or members
    rng = random.Random(run["id"] * 100 + day)
    leader = rng.choice(pros)
    mates = rng.sample(members, min(9, len(members)))
    names = [leader["alias"]] + [m["alias"] for m in mates if m["alias"] != leader["alias"]]
    latest = latest_forecasts(run["id"], q["qkey"])[:6]
    brief = "\n".join(f"{f['alias']}给出{f['prob']}%，理由为{f['rationale'][:80]}" for f in latest) or "暂无预测"
    system = "你是众包预测队伍的讨论记录员，把队内协作整理成150字以内的纪要，包含共享的研究线索与对判定标准的核对结论。"
    user = f"【题目】{q['title']}\n【队伍成员】{'、'.join(names)}\n【近期预测】\n{brief}\n【任务】输出队内讨论纪要"
    text, _ = await llm.chat(run["id"], system, user, max_tokens=300)
    db.execute("INSERT INTO teams(run_id,qkey,leader,members,memo,day) VALUES(?,?,?,?,?,?)",
               (run["id"], q["qkey"], leader["alias"], json.dumps(names, ensure_ascii=False), text.strip(), day))
    log_event(run["id"], day, "组队", leader["alias"], q["qkey"], {"members": names, "memo": text.strip()})

def mean_info(run_id, qkey):
    rows = latest_forecasts(run_id, qkey)
    if not rows:
        return "本题尚无人提交，群体概率未生成"
    mean = sum(r["prob"] for r in rows) / len(rows)
    return f"当前{len(rows)}人提交，群体平均概率为{mean:.1f}%"

async def run_day(run, day, members, questions, rng):
    total_days = run["total_days"]
    cap = 6 if run["mode"] == "full" else 2
    joined = [m for m in members if m["join_day"] == day]
    for m in joined:
        log_event(run["id"], day, "入场", m["alias"], None, {"is_pro": m["is_pro"]})
    active = [m for m in members if m["join_day"] <= day]
    for q in questions:
        qkey = q["qkey"]
        fresh_ev = bool(new_evidence_today(day, total_days, qkey))
        submitters = []
        for m in active:
            if m in joined:
                submitters.append((m, "新成员入场"))
                continue
            history = member_history(run["id"], qkey, m["alias"])
            if rng.random() > m["persona"]["activity"]:
                continue
            if not history:
                submitters.append((m, "首次作答"))
                continue
            commented = db.query("SELECT id FROM comments WHERE run_id=? AND qkey=? AND target_alias=? AND day>=?",
                                 (run["id"], qkey, m["alias"], day - 2))
            rows = latest_forecasts(run["id"], qkey)
            mean = sum(r["prob"] for r in rows) / len(rows) if rows else 50
            drift = abs(mean - history[0]["prob"])
            if fresh_ev or commented or drift >= m["persona"]["update_threshold"]:
                submitters.append((m, "证据更新或观点碰撞"))
        submitters = submitters[:cap]
        if submitters:
            info = mean_info(run["id"], qkey)
            results = await asyncio.gather(
                *[do_forecast(run, q, m, day, total_days, info, rng) for m, _ in submitters],
                return_exceptions=True)
            new_targets = []
            for (m, _), res in zip(submitters, results):
                if isinstance(res, Exception):
                    log_event(run["id"], day, "调用失败", m["alias"], qkey, {"error": str(res)[:200]})
                else:
                    new_targets.append(res)
            commenters = [m for m in active if rng.random() < m["persona"]["comment_prop"]]
            jobs = []
            for target in new_targets[:2]:
                pool = [m for m in commenters if m["alias"] != target["alias"]]
                if pool:
                    jobs.append(do_comment(run, q, target, rng.choice(pool), day))
            if jobs:
                await asyncio.gather(*jobs, return_exceptions=True)
        if day % 7 == 3 and len(active) >= 4:
            try:
                await do_team(run, q, active, day)
            except Exception as e:
                log_event(run["id"], day, "调用失败", None, qkey, {"error": str(e)[:200]})
    db.execute("UPDATE runs SET current_day=? WHERE id=?", (day, run["id"]))

async def briefing(run, members, day1_questions):
    pro_names = [m["alias"] for m in members if m["is_pro"]][:8]
    system = "你是兰德预测平台的讲师，为资深预测者撰写200字以内的背景介绍，涵盖两道题的技术背景与判定标准，语气平实。"
    user = "\n".join(f"{q['qkey']}，{q['title']}。{q['detail']}" for q in day1_questions)
    text, _ = await llm.chat(run["id"], system, user, max_tokens=400)
    log_event(run["id"], 1, "背景介绍会", None, None, {"text": text.strip(), "audience": pro_names})

async def finalize(run, members, questions):
    for q in questions:
        qkey = q["qkey"]
        rows = db.query("SELECT alias,prob,rationale FROM forecasts WHERE run_id=? AND qkey=? ORDER BY id",
                        (run["id"], qkey))
        corpus = "\n".join(f"{r['alias']}（{r['prob']}%）：{r['rationale']}" for r in rows)[:12000]
        system = ("你是平台管理员助手，负责归纳预测者提交的理由。"
                  '只输出 JSON 对象，字段为 overview（120字以内的综合摘要）、'
                  'pro（认为可能成功的论点数组，每条50字以内，至多6条）、'
                  'con（认为可能失败的论点数组，每条50字以内，至多6条）。忠实于原文，不要新增论点。')
        text, _ = await llm.chat(run["id"], system, f"【题目】{q['title']}\n【全部预测理由】\n{corpus}",
                                 max_tokens=1200, json_mode=True)
        content = llm.parse_json(text)
        content["final"] = latest_summary(run["id"], qkey)
        db.execute("INSERT INTO summaries(run_id,qkey,kind,content) VALUES(?,?,?,?)",
                   (run["id"], qkey, "reasons", json.dumps(content, ensure_ascii=False)))
    pros = [m for m in members if m["is_pro"]]
    async def ask(m):
        system = (f"你是资深预测者{m['alias']}，刚参与完中国光刻技术预测。"
                  '只输出 JSON 对象，字段为 option（政策选项名称，10字以内）、'
                  'actor（实施主体）、detail（具体措施，60字以内）。')
        user = "问题：美国政府可以采取哪些政策行动，以保持或扩大在半导体与人工智能领域的竞争领先优势？由哪些主体实施？"
        text, _ = await llm.chat(run["id"], system, user, max_tokens=250, json_mode=True)
        d = llm.parse_json(text)
        return {"alias": m["alias"], "option": str(d.get("option", "")), "actor": str(d.get("actor", "")),
                "detail": str(d.get("detail", ""))}
    answers = await asyncio.gather(*[ask(m) for m in pros], return_exceptions=True)
    policies = [a for a in answers if not isinstance(a, Exception)]
    db.execute("INSERT INTO summaries(run_id,qkey,kind,content) VALUES(?,?,?,?)",
               (run["id"], "ALL", "policy", json.dumps(policies, ensure_ascii=False)))
    compare = {"items": [latest_summary(run["id"], q["qkey"]) for q in questions],
               "note": "到期裁决结果由研究者录入后计算Brier分数，本报告为历史回放模拟"}
    db.execute("INSERT INTO summaries(run_id,qkey,kind,content) VALUES(?,?,?,?)",
               (run["id"], "ALL", "compare", json.dumps(compare, ensure_ascii=False)))

def latest_summary(run_id, qkey):
    rows = latest_forecasts(run_id, qkey)
    q = db.query("SELECT expert_prob,title,event_deadline FROM questions WHERE run_id=? AND qkey=?",
                 (run_id, qkey))[0]
    crowd = round(sum(r["prob"] for r in rows) / len(rows), 1) if rows else None
    expert = round(q["expert_prob"] * 100, 1)
    return {"qkey": qkey, "title": q["title"], "event_deadline": q["event_deadline"],
            "crowd": crowd, "expert": expert,
            "diff": round(crowd - expert, 1) if crowd is not None else None,
            "n": len(rows), "submissions": db.query(
                "SELECT COUNT(*) AS c FROM forecasts WHERE run_id=? AND qkey=?", (run_id, qkey))[0]["c"]}

async def simulate(run_id):
    try:
        run = db.query("SELECT * FROM runs WHERE id=?", (run_id,))[0]
        members = get_members(run_id)
        questions = db.query("SELECT * FROM questions WHERE run_id=?", (run_id,))
        rng = random.Random(run["seed"] + run["current_day"])
        for day in range(run["current_day"] + 1, run["total_days"] + 1):
            status = db.query("SELECT status FROM runs WHERE id=?", (run_id,))[0]["status"]
            if status != "running":
                return
            run = db.query("SELECT * FROM runs WHERE id=?", (run_id,))[0]
            if day == 1:
                try:
                    await briefing(run, members, questions)
                except Exception as e:
                    log_event(run_id, 1, "调用失败", None, None, {"error": str(e)[:200]})
            log_event(run_id, day, "日开始", None, None, {"day": day})
            await run_day(run, day, members, questions, rng)
        run = db.query("SELECT * FROM runs WHERE id=?", (run_id,))[0]
        if run["status"] != "running":
            return
        log_event(run_id, run["total_days"], "截止封存", None, None, None)
        await finalize(run, members, questions)
        db.execute("UPDATE runs SET status='done', finished_at=datetime('now','localtime') WHERE id=?", (run_id,))
        log_event(run_id, run["total_days"], "运行完成", None, None, None)
    except Exception as e:
        db.execute("UPDATE runs SET status='error', error=? WHERE id=?", (str(e)[:500], run_id))

def start(mode, seed_value=42):
    existing = db.query("SELECT id FROM runs WHERE status='running'")
    if existing:
        raise ValueError("已有正在运行的实验，请先暂停或等待完成")
    total_days = 35 if mode == "full" else 7
    run_id = db.execute("INSERT INTO runs(mode,status,total_days,seed) VALUES(?,'running',?,?)",
                        (mode, total_days, seed_value))
    seed.seed_evidence()
    seed.seed_run(run_id, mode, seed_value)
    log_event(run_id, 0, "创建运行", None, None, {"mode": mode})
    _tasks[run_id] = asyncio.create_task(simulate(run_id))
    return run_id

def resume(run_id):
    task = _tasks.get(run_id)
    if task and not task.done():
        db.execute("UPDATE runs SET status='running' WHERE id=?", (run_id,))
        return
    db.execute("UPDATE runs SET status='running', error=NULL WHERE id=?", (run_id,))
    _tasks[run_id] = asyncio.create_task(simulate(run_id))

def pause(run_id):
    db.execute("UPDATE runs SET status='paused' WHERE id=?", (run_id,))
