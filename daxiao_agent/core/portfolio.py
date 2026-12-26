# -*- coding: utf-8 -*-
"""个人余钱档案、散户六步骤自测与实时持仓体检模块。"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any, Dict, List

from ..config import PORTFOLIO_FILE
from .market_data import fetch_china_10y_yield, fetch_tencent_quotes, is_etf_symbol, normalize_symbol
from .strategy import BLUECHIP_POOL, ETF_POOL, resolve_security, score_stock

_LOCK = threading.Lock()

DEFAULT_PORTFOLIO: Dict[str, Any] = {
    "profile": {
        "spare_cash_budget": 100000.0,  # 总余钱预算（元）
        "current_step": 4,               # 散户六步骤自测（1-6）
        "no_leverage_confirmed": True,   # 已确认远离杠杆、只用余钱
        "family_agreed": True,           # 已征得家庭支持
    },
    "holdings": [],
}


def _load_raw() -> Dict[str, Any]:
    if not PORTFOLIO_FILE.exists():
        return json.loads(json.dumps(DEFAULT_PORTFOLIO))
    try:
        data = json.loads(PORTFOLIO_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            prof = dict(DEFAULT_PORTFOLIO["profile"])
            prof.update(data.get("profile") or {})
            return {"profile": prof, "holdings": list(data.get("holdings") or [])}
    except Exception:
        pass
    return json.loads(json.dumps(DEFAULT_PORTFOLIO))


def _save_raw(data: Dict[str, Any]) -> None:
    PORTFOLIO_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def update_profile(updates: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        data = _load_raw()
        prof = data["profile"]
        if "spare_cash_budget" in updates:
            try:
                prof["spare_cash_budget"] = max(0.0, float(updates["spare_cash_budget"]))
            except Exception:
                pass
        if "current_step" in updates:
            try:
                prof["current_step"] = max(1, min(6, int(updates["current_step"])))
            except Exception:
                pass
        if "no_leverage_confirmed" in updates:
            prof["no_leverage_confirmed"] = bool(updates["no_leverage_confirmed"])
        if "family_agreed" in updates:
            prof["family_agreed"] = bool(updates["family_agreed"])
        _save_raw(data)
    return get_portfolio_report()


def upsert_holding(item: Dict[str, Any]) -> Dict[str, Any]:
    raw_code = str(item.get("code") or item.get("symbol") or "").strip()
    resolved = resolve_security(raw_code)
    if not resolved:
        return {"ok": False, "error": f"无法识别代码或名称：{raw_code}"}
    sym = normalize_symbol(resolved["symbol"])
    try:
        cost = max(0.0, float(item.get("cost") or 0))
        shares = max(0.0, float(item.get("shares") or 0))
    except Exception:
        return {"ok": False, "error": "成本价或股数必须是数字"}

    if cost <= 0 or shares <= 0:
        # 自动拉现价作为参考（用于仅加入自选/观察）
        qs = fetch_tencent_quotes([sym], ttl=15.0)
        q = qs.get(sym)
        if q and cost <= 0:
            cost = float(q["price"])
        if shares <= 0:
            shares = 100.0

    note = str(item.get("note") or "").strip()
    with _LOCK:
        data = _load_raw()
        holdings: List[Dict[str, Any]] = data["holdings"]
        found = False
        for h in holdings:
            if normalize_symbol(h.get("symbol", "")) == sym:
                h["cost"] = round(cost, 3)
                h["shares"] = round(shares, 2)
                h["note"] = note
                h["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                found = True
                break
        if not found:
            holdings.append(
                {
                    "symbol": sym,
                    "code": resolved["code"],
                    "name": resolved["name"],
                    "cost": round(cost, 3),
                    "shares": round(shares, 2),
                    "note": note,
                    "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
            )
        _save_raw(data)
    return {"ok": True, "portfolio": get_portfolio_report()}


def delete_holding(code_or_symbol: str) -> Dict[str, Any]:
    sym = normalize_symbol(code_or_symbol)
    digits = code_or_symbol.strip().lower()
    with _LOCK:
        data = _load_raw()
        data["holdings"] = [
            h
            for h in data["holdings"]
            if normalize_symbol(h.get("symbol", "")) != sym and str(h.get("code", "")).lower() != digits
        ]
        _save_raw(data)
    return {"ok": True, "portfolio": get_portfolio_report()}


def get_portfolio_report() -> Dict[str, Any]:
    data = _load_raw()
    profile = data["profile"]
    budget = float(profile.get("spare_cash_budget") or 100000.0)
    current_step = int(profile.get("current_step") or 4)
    holdings = data["holdings"]

    if not holdings:
        return {
            "profile": profile,
            "summary": {
                "total_cost": 0.0,
                "total_market_value": 0.0,
                "total_pnl": 0.0,
                "total_pnl_pct": 0.0,
                "position_ratio": 0.0,
                "cash_reserve": round(budget, 2),
                "warnings": _build_profile_warnings(profile, 0.0),
            },
            "holdings": [],
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

    syms = [normalize_symbol(h["symbol"]) for h in holdings]
    quotes = fetch_tencent_quotes(syms, ttl=20.0)
    bond_10y = float(fetch_china_10y_yield().get("yield_10y") or 1.60)
    core_set = {x["symbol"] for x in BLUECHIP_POOL} | {x["symbol"] for x in ETF_POOL}

    total_cost = 0.0
    total_mv = 0.0
    enriched: List[Dict[str, Any]] = []
    warnings = _build_profile_warnings(profile, 0.0)

    for h in holdings:
        sym = normalize_symbol(h["symbol"])
        q = quotes.get(sym)
        cost = float(h.get("cost") or 0)
        shares = float(h.get("shares") or 0)
        price = float(q["price"]) if q else cost
        name = q["name"] if q else h.get("name", sym)
        etf_flag = (q.get("is_etf", False) if q else False) or is_etf_symbol(sym, name)

        mv = round(price * shares, 2)
        c_val = round(cost * shares, 2)
        pnl = round(mv - c_val, 2)
        pnl_pct = round((price / cost - 1.0) * 100.0, 2) if cost > 0 else 0.0
        total_cost += c_val
        total_mv += mv
        weight_pct = round(mv / budget * 100.0, 1) if budget > 0 else 0.0

        # 个股体检结论
        if etf_flag:
            score_val = 75.0 if sym in core_set else 62.0
            if pnl_pct >= 30:
                advice, light = "摘熟苹果：分批止盈", "yellow"
            elif pnl_pct <= -12 and sym in core_set:
                advice, light = "优质ETF回调：余钱可定投", "green"
            else:
                advice, light = "稳健持有少交易", "green"
            red_flags: List[str] = []
        else:
            sc = score_stock(q, bond_10y=bond_10y, is_core_pool=(sym in core_set)) if q else {"total_score": 50, "red_flags": [], "light": "yellow"}
            score_val = sc["total_score"]
            red_flags = sc["red_flags"]
            if any("ST" in f or "亏损" in f for f in red_flags):
                advice, light = "黑五类排雷：尽快认错调仓", "red"
            elif pnl_pct >= 35 or (q and (q.get("pe_ttm") or 0) > 45):
                advice, light = "摘熟苹果：逢高分批兑现", "yellow"
            elif score_val >= 72 and pnl_pct <= 5:
                advice, light = "低估高息：可耐心持有/逢低加仓", "green"
            elif len(red_flags) >= 2:
                advice, light = "估值偏高/风险警示：谨慎减仓", "red"
            else:
                advice, light = "合理持有，跟踪分红与估值", "green"

            if current_step < 6:
                warnings.append(f"{name} 为个股（第6步），您当前自测为第 {current_step} 步，请注意控制个股占比。")

        limit_pct = 25.0 if etf_flag else 15.0
        if budget > 0 and weight_pct > limit_pct:
            warnings.append(f"{name} 仓位占总余钱 {weight_pct:.1f}%（超过建议上限 {limit_pct:.0f}%），建议分散降低单一风险。")

        enriched.append(
            {
                "symbol": sym,
                "code": h.get("code", sym[2:]),
                "name": name,
                "is_etf": etf_flag,
                "cost": cost,
                "shares": shares,
                "price": price,
                "change_pct": q.get("change_pct", 0) if q else 0,
                "market_value": mv,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "weight_pct": weight_pct,
                "pe_ttm": q.get("pe_ttm") if q else None,
                "pb": q.get("pb") if q else None,
                "dividend_yield": q.get("dividend_yield") if q else None,
                "score": score_val,
                "advice": advice,
                "light": light,
                "red_flags": red_flags,
                "note": h.get("note", ""),
            }
        )

    total_pnl = round(total_mv - total_cost, 2)
    total_pnl_pct = round(total_pnl / total_cost * 100.0, 2) if total_cost > 0 else 0.0
    pos_ratio = round(total_mv / budget * 100.0, 1) if budget > 0 else 0.0
    if pos_ratio > 90:
        warnings.append(f"当前余钱仓位已达 {pos_ratio:.1f}%，后备“援军”偏少，建议留出适量现金/货币基金。")

    # 去重提醒
    warnings = list(dict.fromkeys(warnings))
    return {
        "profile": profile,
        "summary": {
            "total_cost": round(total_cost, 2),
            "total_market_value": round(total_mv, 2),
            "total_pnl": total_pnl,
            "total_pnl_pct": total_pnl_pct,
            "position_ratio": pos_ratio,
            "cash_reserve": round(max(0.0, budget - total_mv), 2),
            "warnings": warnings,
        },
        "holdings": enriched,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def _build_profile_warnings(profile: Dict[str, Any], _pos: float) -> List[str]:
    w: List[str] = []
    if not profile.get("no_leverage_confirmed", True):
        w.append("红线警示：李大霄再三强调普通人一定要远离杠杆与融资融券！")
    if not profile.get("family_agreed", True):
        w.append("家庭纪律提醒：股票投资是家庭整体决策，建议与家人充分沟通后再投入余钱。")
    return w
