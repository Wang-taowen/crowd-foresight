import asyncio
import json
import httpx
from . import db
from .config import API_KEY, BASE_URL, MODEL, MAX_CONCURRENCY, COST_LIMIT_YUAN, PRICE_IN, PRICE_OUT

_semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
_client = None

class CostLimitExceeded(Exception):
    pass

class LLMError(Exception):
    pass

def _client_get():
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(150.0, connect=20.0))
    return _client

def current_cost(run_id):
    rows = db.query("SELECT cost_yuan FROM runs WHERE id=?", (run_id,))
    return rows[0]["cost_yuan"] if rows else 0.0

async def chat(run_id, system, user, max_tokens=700, temperature=0.9, json_mode=False):
    if not API_KEY or "填入" in API_KEY:
        raise LLMError("尚未配置 DEEPSEEK_API_KEY")
    if current_cost(run_id) >= COST_LIMIT_YUAN:
        raise CostLimitExceeded(f"累计费用达到熔断线 {COST_LIMIT_YUAN} 元，运行已暂停")
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "thinking": {"type": "disabled"},
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    last_err = None
    async with _semaphore:
        for attempt in range(4):
            try:
                resp = await _client_get().post(
                    f"{BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                    json=body,
                )
                if resp.status_code != 200:
                    last_err = f"HTTP {resp.status_code} {resp.text[:200]}"
                    if resp.status_code in (429, 500, 502, 503, 504):
                        await asyncio.sleep(2 * (attempt + 1))
                        continue
                    raise LLMError(last_err)
                data = resp.json()
                usage = data.get("usage", {})
                pt = usage.get("prompt_tokens", 0)
                ct = usage.get("completion_tokens", 0)
                hit = usage.get("prompt_cache_hit_tokens", 0)
                miss = max(0, pt - hit)
                cost = (miss / 1e6) * PRICE_IN + (hit / 1e6) * PRICE_IN * 0.02 + (ct / 1e6) * PRICE_OUT
                db.execute(
                    "UPDATE runs SET prompt_tokens=prompt_tokens+?, completion_tokens=completion_tokens+?, "
                    "calls=calls+1, cost_yuan=cost_yuan+? WHERE id=?",
                    (pt, ct, cost, run_id))
                return data["choices"][0]["message"]["content"], usage
            except (httpx.HTTPError, asyncio.TimeoutError, KeyError, json.JSONDecodeError) as e:
                last_err = str(e)
                await asyncio.sleep(2 * (attempt + 1))
    raise LLMError(f"模型调用多次失败，最后错误为 {last_err}")

def parse_json(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("输出中没有 JSON 对象")
    return json.loads(text[start:end + 1])
