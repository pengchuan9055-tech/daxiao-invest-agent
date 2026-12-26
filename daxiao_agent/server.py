# -*- coding: utf-8 -*-
"""基于 Starlette 的「大霄智投」后端 API 与静态资源服务。"""
from __future__ import annotations

import asyncio
from typing import Any, Dict

from openai import OpenAI
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .config import (
    LLM_PRESETS,
    STATIC_DIR,
    is_llm_ready,
    load_settings,
    mask_settings,
    save_settings,
)
from .core.agent import chat_with_agent, clear_chat_history, load_chat_history
from .core.knowledge import get_kb
from .core.market_data import fetch_live_news, search_securities, search_web_news
from .core.portfolio import delete_holding, get_portfolio_report, update_profile, upsert_holding
from .core.strategy import (
    analyze_market_regime,
    generate_trade_guidance,
    screen_bluechips,
    screen_etfs,
)


def _ok(data: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


def _err(msg: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": msg}, status_code=status)


async def homepage(request: Request):
    return FileResponse(STATIC_DIR / "index.html")


async def api_health(request: Request):
    s = load_settings()
    return _ok(
        {
            "ok": True,
            "name": "大霄智投",
            "llm_ready": is_llm_ready(s),
            "llm_provider": s.get("llm_provider"),
            "llm_model": s.get("llm_model"),
            "kb_chunks": get_kb().stats()["total_chunks"],
        }
    )


async def api_overview(request: Request):
    data = await asyncio.to_thread(analyze_market_regime)
    return _ok(data)


async def api_screen_stocks(request: Request):
    qp = request.query_params
    sector = qp.get("sector", "")
    min_div = 0.0
    try:
        min_div = float(qp.get("min_div", "0") or 0)
    except Exception:
        min_div = 0.0
    only_undervalued = qp.get("only_undervalued", "0").lower() in {"1", "true", "yes"}
    data = await asyncio.to_thread(screen_bluechips, sector, min_div, only_undervalued, 40)
    return _ok(data)


async def api_screen_etfs(request: Request):
    group = request.query_params.get("group", "")
    data = await asyncio.to_thread(screen_etfs, group)
    return _ok(data)


async def api_search(request: Request):
    q = request.query_params.get("q", "").strip()
    if not q:
        return _ok({"items": []})
    items = await asyncio.to_thread(search_securities, q, 10)
    return _ok({"items": items})


async def api_analyze(request: Request):
    qp = request.query_params
    q = qp.get("q", "").strip()
    if not q:
        return _err("请输入股票或 ETF 代码/名称")
    cost = None
    shares = None
    try:
        if qp.get("cost"):
            cost = float(qp.get("cost"))
    except Exception:
        cost = None
    try:
        if qp.get("shares"):
            shares = float(qp.get("shares"))
    except Exception:
        shares = None
    step = int(get_portfolio_report()["profile"].get("current_step", 4))
    data = await asyncio.to_thread(generate_trade_guidance, q, cost, shares, step)
    return _ok(data, 200 if data.get("ok") else 404)


async def api_news(request: Request):
    q = request.query_params.get("q", "").strip()
    limit = 15
    try:
        limit = max(3, min(30, int(request.query_params.get("limit", "15") or 15)))
    except Exception:
        limit = 15
    if q:
        items = await asyncio.to_thread(search_web_news, q, limit)
    else:
        items = await asyncio.to_thread(fetch_live_news, limit)
    return _ok({"keyword": q, "items": items})


async def api_kb_stats(request: Request):
    return _ok(get_kb().stats())


async def api_kb_search(request: Request):
    q = request.query_params.get("q", "").strip()
    if not q:
        return _ok({"items": []})
    hits = get_kb().search(q, top_k=8)
    return _ok({"query": q, "items": hits})


async def api_kb_import(request: Request):
    ctype = request.headers.get("content-type", "")
    if "multipart/form-data" in ctype:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            return _err("请选择要上传的 .txt / .md / .docx 文件")
        raw = await upload.read()
        filename = getattr(upload, "filename", "upload.txt") or "upload.txt"
        res = await asyncio.to_thread(get_kb().import_file, filename, raw)
        return _ok(res, 200 if res.get("ok") else 400)
    else:
        body: Dict[str, Any] = await request.json()
        title = str(body.get("title") or "自定义笔记").strip()
        content = str(body.get("content") or "").strip()
        if len(content) < 20:
            return _err("内容至少需要 20 个字")
        added = get_kb().add_document(title=title, content=content, source="手动粘贴学习", kind="custom")
        return _ok({"ok": True, "added_chunks": added, "total_chunks": get_kb().stats()["total_chunks"]})


async def api_kb_learn_web(request: Request):
    kw = "李大霄"
    try:
        body = await request.json()
        if isinstance(body, dict) and body.get("keyword"):
            kw = str(body["keyword"]).strip()
    except Exception:
        pass
    articles = await asyncio.to_thread(search_web_news, kw, 10)
    added_total = 0
    learned_titles = []
    kb = get_kb()
    for a in articles:
        title = a.get("title", "").strip()
        summary = a.get("summary", "").strip()
        if not title or len(summary) < 15:
            continue
        cnt = kb.add_document(
            title=title,
            content=f"{title}\n{summary}",
            source=f"联网学习：{a.get('source', '财经资讯')}",
            kind="web",
            url=a.get("url", ""),
            date=a.get("time", ""),
        )
        if cnt > 0:
            added_total += cnt
            learned_titles.append(title)
    return _ok(
        {
            "ok": True,
            "keyword": kw,
            "fetched": len(articles),
            "added_chunks": added_total,
            "learned_titles": learned_titles,
            "total_chunks": kb.stats()["total_chunks"],
        }
    )


async def api_portfolio_get(request: Request):
    data = await asyncio.to_thread(get_portfolio_report)
    return _ok(data)


async def api_portfolio_profile(request: Request):
    body = await request.json()
    data = await asyncio.to_thread(update_profile, body if isinstance(body, dict) else {})
    return _ok({"ok": True, "portfolio": data})


async def api_portfolio_holding_save(request: Request):
    body = await request.json()
    res = await asyncio.to_thread(upsert_holding, body if isinstance(body, dict) else {})
    return _ok(res, 200 if res.get("ok") else 400)


async def api_portfolio_holding_delete(request: Request):
    code = request.path_params["code"]
    res = await asyncio.to_thread(delete_holding, code)
    return _ok(res)


async def api_settings_get(request: Request):
    s = load_settings()
    return _ok(
        {
            "settings": mask_settings(s),
            "presets": LLM_PRESETS,
            "llm_ready": is_llm_ready(s),
        }
    )


async def api_settings_save(request: Request):
    body = await request.json()
    updated = save_settings(body if isinstance(body, dict) else {})
    return _ok(
        {
            "ok": True,
            "settings": mask_settings(updated),
            "llm_ready": is_llm_ready(updated),
        }
    )


async def api_settings_test(request: Request):
    s = load_settings()
    if request.headers.get("content-type", "").startswith("application/json"):
        try:
            body = await request.json()
            if isinstance(body, dict):
                merged = dict(s)
                for k, v in body.items():
                    if k == "llm_api_key" and isinstance(v, str) and (not v or v.startswith("****")):
                        continue
                    merged[k] = v
                s = merged
        except Exception:
            pass

    base_url = (s.get("llm_base_url") or "").strip()
    model = (s.get("llm_model") or "").strip()
    key = (s.get("llm_api_key") or "ollama").strip() or "ollama"
    if not base_url or not model:
        return _err("请先填写 Base URL 和模型名称")
    if s.get("llm_provider") != "ollama" and not s.get("llm_api_key"):
        return _err("请先填写 API Key")

    def _ping() -> str:
        client = OpenAI(api_key=key, base_url=base_url, timeout=20.0)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "请用一句不超过15个字的话回复：连接成功，做好人买好股。"}],
            max_tokens=40,
        )
        return (resp.choices[0].message.content or "").strip()

    try:
        reply = await asyncio.to_thread(_ping)
        return _ok({"ok": True, "reply": reply})
    except Exception as exc:
        return _err(f"连通性测试失败：{exc}", status=502)


async def api_chat_history(request: Request):
    return _ok({"messages": load_chat_history()})


async def api_chat_send(request: Request):
    body = await request.json()
    msg = str((body or {}).get("message") or "").strip()
    res = await asyncio.to_thread(chat_with_agent, msg)
    return _ok(res, 200 if res.get("ok") else 400)


async def api_chat_clear(request: Request):
    clear_chat_history()
    return _ok({"ok": True})


routes = [
    Route("/", homepage),
    Route("/api/health", api_health),
    Route("/api/overview", api_overview),
    Route("/api/screen/stocks", api_screen_stocks),
    Route("/api/screen/etfs", api_screen_etfs),
    Route("/api/search", api_search),
    Route("/api/analyze", api_analyze),
    Route("/api/news", api_news),
    Route("/api/knowledge/stats", api_kb_stats),
    Route("/api/knowledge/search", api_kb_search),
    Route("/api/knowledge/import", api_kb_import, methods=["POST"]),
    Route("/api/knowledge/learn-web", api_kb_learn_web, methods=["POST"]),
    Route("/api/portfolio", api_portfolio_get),
    Route("/api/portfolio/profile", api_portfolio_profile, methods=["POST"]),
    Route("/api/portfolio/holding", api_portfolio_holding_save, methods=["POST"]),
    Route("/api/portfolio/holding/{code}", api_portfolio_holding_delete, methods=["DELETE"]),
    Route("/api/settings", api_settings_get, methods=["GET"]),
    Route("/api/settings", api_settings_save, methods=["POST"]),
    Route("/api/settings/test", api_settings_test, methods=["POST"]),
    Route("/api/chat/history", api_chat_history, methods=["GET"]),
    Route("/api/chat/history", api_chat_clear, methods=["DELETE"]),
    Route("/api/chat", api_chat_send, methods=["POST"]),
    Mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static"),
]

app = Starlette(routes=routes)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
