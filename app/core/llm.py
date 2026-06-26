import os
import time
import httpx
import logging
import asyncio
from typing import Tuple

logger = logging.getLogger("prantoledger.llm")

# In-memory pool state
_pool = []  # list of dict: {"key": str, "alias": str, "state": str, "cooldown_until": float, "semaphore": asyncio.Semaphore}
_used_in_window = 0

def init_pool():
    global _pool
    _pool = []
    
    # Read GROQ_API_KEYS
    keys_str = os.getenv("GROQ_API_KEYS", "")
    keys = []
    if keys_str:
        # Split by comma
        for part in keys_str.split(","):
            part = part.strip()
            if part:
                # Could be in format keyalias=keyvalue or just keyvalue
                if "=" in part:
                    _, val = part.split("=", 1)
                    val = val.strip()
                    if val:
                        keys.append(val)
                else:
                    keys.append(part)
    else:
        # Try fallback
        single_key = os.getenv("GROQ_API_KEY", "")
        if single_key:
            keys.append(single_key)
            
    # Truncate to first 8 keys to respect harness latency budget
    keys = keys[:8]
    
    for i, k in enumerate(keys, start=1):
        _pool.append({
            "key": k,
            "alias": f"key#{i}",
            "state": "ready",
            "cooldown_until": 0.0,
            "semaphore": asyncio.Semaphore(2)  # Max 2 concurrent requests
        })
        
    logger.info(f"Initialized Groq key pool with {len(_pool)} keys.")

def get_pool_status() -> dict:
    now = time.time()
    ready_count = 0
    for k in _pool:
        # Refresh state from cooling
        if k["state"] == "cooling" and now >= k["cooldown_until"]:
            k["state"] = "ready"
        if k["state"] == "ready":
            ready_count += 1
            
    return {
        "groq_pool_size": len(_pool),
        "groq_pool_ready": ready_count,
        "groq_used_in_window": _used_in_window
    }

def _mark_failed(alias: str, status_code_or_err: str):
    now = time.time()
    for k in _pool:
        if k["alias"] == alias:
            k["state"] = "cooling"
            # Cooldown rules from PRD Section 10.5.4
            if status_code_or_err == "429":
                cooldown = 30
            elif status_code_or_err in ("401", "403"):
                cooldown = 60
            elif status_code_or_err.startswith("5") or status_code_or_err in ("TimeoutException", "NetworkError", "ConnectionError"):
                cooldown = 15
            else:
                cooldown = 15
            k["cooldown_until"] = now + cooldown
            logger.warning(f"Key {alias} marked cooling for {cooldown}s due to error: {status_code_or_err}")
            break

async def maybe_polish(template_reply: str, lang: str) -> Tuple[str, int, str]:
    """
    Polishes the template reply using Groq.
    Returns: (polished_text, groq_attempts, groq_last_alias)
    """
    global _used_in_window
    
    # Rebuild pool on first call if not initialized
    if not _pool:
        init_pool()
        if not _pool:
            return template_reply, 0, ""
            
    now = time.time()
    ready_keys = []
    for k in _pool:
        # Refresh cooling keys
        if k["state"] == "cooling" and now >= k["cooldown_until"]:
            k["state"] = "ready"
        if k["state"] == "ready":
            ready_keys.append(k)
            
    if not ready_keys:
        return template_reply, 0, ""
        
    groq_attempts = 0
    groq_last_alias = ""
    
    # Try ready keys
    for k in ready_keys:
        groq_attempts += 1
        groq_last_alias = k["alias"]
        _used_in_window += 1
        
        try:
            # Respect the per-key concurrency limit (semaphore = 2)
            async with k["semaphore"]:
                async with httpx.AsyncClient(timeout=3.5) as client:
                    r = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {k['key']}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": "llama-3.3-70b-versatile",
                            "temperature": 0.0,
                            "max_tokens": 200,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": (
                                        "Rewrite the following customer support reply in the same language, "
                                        "keep all safety constraints (no PIN/OTP request, no refund promise), "
                                        "keep it short, and never invent new financial commitments. "
                                        "Return only the rewritten text."
                                    )
                                },
                                {
                                    "role": "user",
                                    "content": template_reply
                                }
                            ]
                        }
                    )
                    
                    if r.status_code == 429 or r.status_code == 401 or r.status_code == 403 or (500 <= r.status_code < 600):
                        _mark_failed(k["alias"], str(r.status_code))
                        continue
                        
                    r.raise_for_status()
                    res_json = r.json()
                    polished = res_json["choices"][0]["message"]["content"].strip()
                    return polished, groq_attempts, groq_last_alias
                    
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            _mark_failed(k["alias"], type(e).__name__)
            continue
        except Exception as e:
            _mark_failed(k["alias"], type(e).__name__)
            continue
            
    # Pool exhausted
    return template_reply, groq_attempts, groq_last_alias
