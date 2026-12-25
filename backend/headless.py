import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app import db, engine, export


def publish(site):
    subprocess.run(["git", "-C", str(site), "add", "data"], check=True)
    changed = subprocess.run(["git", "-C", str(site), "diff", "--cached", "--quiet"])
    if changed.returncode == 0:
        return
    subprocess.run(["git", "-C", str(site), "commit", "-m", "更新推演结果数据"], check=True)
    subprocess.run(["git", "-C", str(site), "push", "origin", "gh-pages"], check=True)


async def amain(args):
    db.init_db()
    rid = engine.start(args.mode, args.seed)
    task = engine._tasks[rid]
    site = Path(args.site) if args.site else None

    async def publisher():
        while not task.done():
            await asyncio.sleep(25)
            try:
                await asyncio.to_thread(export.export_all, site / "data")
                if args.push:
                    await asyncio.to_thread(publish, site)
            except Exception as e:
                print("进度发布重试", type(e).__name__, str(e)[:200], flush=True)

    pub = asyncio.create_task(publisher()) if site else None
    await task
    if pub:
        pub.cancel()
    if site:
        export.export_all(site / "data")
        if args.push:
            publish(site)
    run = db.query("SELECT * FROM runs WHERE id=?", (rid,))[0]
    print("RUN_RESULT " + json.dumps({
        "id": rid, "status": run["status"], "mode": run["mode"],
        "cost_yuan": run["cost_yuan"], "calls": run["calls"],
        "error": run["error"],
    }, ensure_ascii=False), flush=True)
    if run["status"] == "error":
        sys.exit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", default="full", choices=["full", "demo"])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--site", default="")
    p.add_argument("--push", action="store_true")
    args = p.parse_args()
    asyncio.run(amain(args))
