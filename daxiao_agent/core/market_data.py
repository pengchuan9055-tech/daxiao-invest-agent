# -*- coding: utf-8 -*-
"""全实时联网金融数据层：行情、K线、国债收益率、分红预案、汇率、搜索与财经快讯。

仅使用实测畅通的公开接口：
- 腾讯行情 qt.gtimg.cn（GBK 解码）
- 腾讯前复权 K 线 web.ifzq.gtimg.cn
- 东方财富 datacenter-web.eastmoney.com（10年期国债收益率、上市公司分红预案）
- 东方财富 searchapi.eastmoney.com（全市场股票/ETF 代码联想搜索）
- 东方财富 search-api-web.eastmoney.com（实时关键词资讯/李大霄最新观点搜索）
- 新浪财经 feed.mix.sina.com.cn（实时滚动财经快讯）
- 新浪外汇 hq.sinajs.cn（USD/CNY, USD/CNH, USD/HKD）
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import load_settings
from .http_client import CACHE, resilient_get


def _safe_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None:
        return default
    s = str(val).strip()
    if not s or s in {"-", "--", "N/A", "null"}:
        return default
    try:
        num = float(s)
        if math.isnan(num) or math.isinf(num):
            return default
        return num
    except Exception:
        return default


def normalize_symbol(code: str) -> str:
    """将 6 位代码或带前缀代码规范化为腾讯行情 symbol（sh/sz/bj/hk/us）。"""
    c = (code or "").strip()
    low = c.lower()
    if low.startswith(("sh", "sz", "bj", "hk", "us")):
        if low.startswith(("hk", "us")):
            return c[:2].lower() + c[2:]
        return low
    digits = re.sub(r"\D", "", c)
    if len(digits) == 5:
        return f"hk{digits}"
    if len(digits) == 6:
        if digits.startswith(("6", "5", "9", "7", "688")):
            return f"sh{digits}"
        if digits.startswith(("0", "3", "1", "2")):
            return f"sz{digits}"
        if digits.startswith(("4", "8")):
            return f"bj{digits}"
    return low


def is_etf_symbol(symbol: str, name: str = "") -> bool:
    s = symbol.lower()
    code = s[2:] if s.startswith(("sh", "sz", "bj")) else s
    if s.startswith("sh") and code.startswith(("51", "56", "58", "50")):
        return True
    if s.startswith("sz") and code.startswith(("159", "16")):
        return True
    if "ETF" in (name or "").upper() or "基金" in (name or ""):
        return True
    return False


def is_index_symbol(symbol: str) -> bool:
    s = symbol.lower()
    return s in {
        "sh000001", "sz399001", "sz399006", "sh000300", "sh000016",
        "sh000922", "sh000688", "sh000905", "sh000852", "sh000932",
        "hkhsi", "hkhscei", "hkhstech", "usdji", "usixic", "usinx",
    }


def _parse_tencent_line(symbol: str, raw_value: str) -> Optional[Dict[str, Any]]:
    parts = raw_value.strip().strip('"').split("~")
    if len(parts) < 33:
        return None
    sym = normalize_symbol(symbol)
    low = sym.lower()
    name = parts[1].strip()
    code = parts[2].strip()
    price = _safe_float(parts[3], 0.0) or 0.0
    prev_close = _safe_float(parts[4], 0.0) or 0.0
    open_p = _safe_float(parts[5], 0.0) or 0.0
    volume = _safe_float(parts[6], 0.0) or 0.0
    change = _safe_float(parts[31], 0.0) or 0.0
    change_pct = _safe_float(parts[32], 0.0) or 0.0
    high = _safe_float(parts[33] if len(parts) > 33 else None, price) or price
    low_p = _safe_float(parts[34] if len(parts) > 34 else None, price) or price
    quote_time = parts[30].strip() if len(parts) > 30 else ""

    if low.startswith(("hk", "us")):
        market = "HK" if low.startswith("hk") else "US"
        # 港/美股 [46] 是英文名，切勿解析为 PB
        return {
            "symbol": sym,
            "code": code,
            "name": name,
            "market": market,
            "is_etf": False,
            "is_index": is_index_symbol(sym),
            "price": round(price, 3),
            "prev_close": round(prev_close, 3),
            "open": round(open_p, 3),
            "high": round(high, 3),
            "low": round(low_p, 3),
            "change": round(change, 3),
            "change_pct": round(change_pct, 2),
            "volume": volume,
            "amount_yi": None,
            "turnover": None,
            "pe_ttm": None,
            "pb": None,
            "dividend_yield": None,
            "float_cap_yi": None,
            "total_cap_yi": None,
            "time": quote_time,
        }

    # A 股 / 指数 / ETF
    amount_wan = _safe_float(parts[37] if len(parts) > 37 else None)
    turnover = _safe_float(parts[38] if len(parts) > 38 else None)
    pe_ttm = _safe_float(parts[39] if len(parts) > 39 else None)
    float_cap_yi = _safe_float(parts[44] if len(parts) > 44 else None)
    total_cap_yi = _safe_float(parts[45] if len(parts) > 45 else None)
    pb_raw = _safe_float(parts[46] if len(parts) > 46 else None)
    pb = pb_raw if (pb_raw is not None and pb_raw > 0) else None
    pe_dyn = _safe_float(parts[52] if len(parts) > 52 else None)
    pe_static = _safe_float(parts[53] if len(parts) > 53 else None)
    dv_raw = _safe_float(parts[64] if len(parts) > 64 else None)
    # 指数与 ETF 不把 [64] 当个股股息率（指数此处常为空）
    idx_flag = is_index_symbol(sym)
    etf_flag = is_etf_symbol(sym, name)
    dividend_yield = None
    if not idx_flag and not etf_flag and dv_raw is not None and 0 <= dv_raw <= 30:
        dividend_yield = round(dv_raw, 2)
    # 52周高低点（腾讯部分字段 [67]/[68] 或靠 K 线精确计算）
    amount_yi = round(amount_wan / 10000.0, 2) if amount_wan is not None else None
    pe_best = pe_ttm if pe_ttm is not None else (pe_dyn if pe_dyn is not None else pe_static)

    return {
        "symbol": sym,
        "code": code,
        "name": name,
        "market": "A",
        "is_etf": etf_flag,
        "is_index": idx_flag,
        "price": round(price, 3 if etf_flag else 2),
        "prev_close": round(prev_close, 3 if etf_flag else 2),
        "open": round(open_p, 3 if etf_flag else 2),
        "high": round(high, 3 if etf_flag else 2),
        "low": round(low_p, 3 if etf_flag else 2),
        "change": round(change, 3 if etf_flag else 2),
        "change_pct": round(change_pct, 2),
        "volume": volume,
        "amount_yi": amount_yi,
        "turnover": round(turnover, 2) if turnover is not None else None,
        "pe_ttm": round(pe_best, 2) if pe_best is not None else None,
        "pe_static": round(pe_static, 2) if pe_static is not None else None,
        "pb": round(pb, 2) if pb is not None else None,
        "dividend_yield": dividend_yield,
        "float_cap_yi": round(float_cap_yi, 2) if float_cap_yi is not None else None,
        "total_cap_yi": round(total_cap_yi, 2) if total_cap_yi is not None else None,
        "time": quote_time,
    }


def fetch_tencent_quotes(symbols: List[str], ttl: float = 20.0) -> Dict[str, Dict[str, Any]]:
    """批量拉取实时行情，自动分片（每批最多 45 只），GBK 解码。"""
    clean_syms = list(dict.fromkeys(normalize_symbol(s) for s in symbols if s))
    if not clean_syms:
        return {}
    cache_key = "quotes:" + ",".join(sorted(clean_syms))
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached

    result: Dict[str, Dict[str, Any]] = {}
    batch_size = 45
    for i in range(0, len(clean_syms), batch_size):
        batch = clean_syms[i : i + batch_size]
        url = "https://qt.gtimg.cn/q=" + ",".join(batch)
        try:
            resp = resilient_get(url, timeout=8.0, prefer_direct=True)
            raw_text = resp.content.decode("gbk", errors="ignore")
            for line in raw_text.splitlines():
                line = line.strip()
                if not line or "=" not in line:
                    continue
                lhs, rhs = line.split("=", 1)
                sym_key = lhs.replace("v_", "").strip()
                rhs = rhs.rstrip(";").strip()
                parsed = _parse_tencent_line(sym_key, rhs)
                if parsed:
                    result[parsed["symbol"]] = parsed
                    # 兼容小写 key 查表
                    result[parsed["symbol"].lower()] = parsed
        except Exception:
            continue

    # 只保留规范化后的主 key
    normalized_out: Dict[str, Dict[str, Any]] = {}
    for s in clean_syms:
        if s in result:
            normalized_out[s] = result[s]
        elif s.lower() in result:
            normalized_out[s] = result[s.lower()]
    if normalized_out:
        CACHE.set(cache_key, normalized_out, ttl)
    return normalized_out


def fetch_kline(symbol: str, count: int = 260, ttl: float = 300.0) -> Dict[str, Any]:
    """拉取前复权日 K 线，并计算 MA20 / MA60 / MA250(年线)、52周分位与近5/20日量比。"""
    sym = normalize_symbol(symbol)
    cache_key = f"kline:{sym}:{count}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached

    bars: List[Dict[str, Any]] = []
    try:
        url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,{count},qfq"
        resp = resilient_get(url, timeout=8.0, prefer_direct=True)
        payload = resp.json()
        node = (payload.get("data") or {}).get(sym) or {}
        raw_bars = node.get("qfqday") or node.get("day") or []
        for row in raw_bars:
            if not isinstance(row, list) or len(row) < 6:
                continue
            bars.append(
                {
                    "date": str(row[0]),
                    "open": float(row[1]),
                    "close": float(row[2]),
                    "high": float(row[3]),
                    "low": float(row[4]),
                    "volume": float(row[5]),
                }
            )
    except Exception:
        bars = []

    def _ma(vals: List[float], win: int) -> Optional[float]:
        if len(vals) < win:
            return None
        return round(sum(vals[-win:]) / win, 3)

    closes = [b["close"] for b in bars]
    highs = [b["high"] for b in bars]
    lows = [b["low"] for b in bars]
    vols = [b["volume"] for b in bars]

    ma20 = _ma(closes, 20)
    ma60 = _ma(closes, 60)
    ma120 = _ma(closes, 120)
    ma250 = _ma(closes, min(250, len(closes))) if len(closes) >= 180 else None

    # 计算供前端绘图的序列 MA
    for i, b in enumerate(bars):
        b["ma20"] = round(sum(closes[i - 19 : i + 1]) / 20, 3) if i >= 19 else None
        b["ma60"] = round(sum(closes[i - 59 : i + 1]) / 60, 3) if i >= 59 else None
        b["ma250"] = round(sum(closes[i - 249 : i + 1]) / 250, 3) if i >= 249 else None

    high_52w = max(highs[-250:]) if highs else None
    low_52w = min(lows[-250:]) if lows else None
    latest_close = closes[-1] if closes else None
    pos_52w = None
    if latest_close is not None and high_52w is not None and low_52w is not None and high_52w > low_52w:
        pos_52w = round((latest_close - low_52w) / (high_52w - low_52w) * 100.0, 1)

    vol_ratio_5_20 = None
    if len(vols) >= 20:
        avg5 = sum(vols[-5:]) / 5.0
        avg20 = sum(vols[-20:]) / 20.0
        if avg20 > 0:
            vol_ratio_5_20 = round(avg5 / avg20, 2)

    vol_ratio_1_20 = None
    if len(vols) >= 21:
        avg20_prev = sum(vols[-21:-1]) / 20.0
        if avg20_prev > 0:
            vol_ratio_1_20 = round(vols[-1] / avg20_prev, 2)

    ret_20d = round((closes[-1] / closes[-21] - 1.0) * 100.0, 2) if len(closes) >= 21 and closes[-21] > 0 else None
    ret_60d = round((closes[-1] / closes[-61] - 1.0) * 100.0, 2) if len(closes) >= 61 and closes[-61] > 0 else None

    above_ma250 = (latest_close >= ma250) if (latest_close is not None and ma250 is not None) else None
    bias_ma250 = round((latest_close / ma250 - 1.0) * 100.0, 2) if (latest_close is not None and ma250) else None
    bias_ma20 = round((latest_close / ma20 - 1.0) * 100.0, 2) if (latest_close is not None and ma20) else None

    out = {
        "symbol": sym,
        "bars": bars[-180:],  # 返回最近180根供图表流畅渲染
        "bar_count": len(bars),
        "ma20": ma20,
        "ma60": ma60,
        "ma120": ma120,
        "ma250": ma250,
        "above_ma250": above_ma250,
        "bias_ma250": bias_ma250,
        "bias_ma20": bias_ma20,
        "high_52w": round(high_52w, 3) if high_52w is not None else None,
        "low_52w": round(low_52w, 3) if low_52w is not None else None,
        "pos_52w": pos_52w,
        "vol_ratio_5_20": vol_ratio_5_20,
        "vol_ratio_1_20": vol_ratio_1_20,
        "ret_20d": ret_20d,
        "ret_60d": ret_60d,
    }
    if bars:
        CACHE.set(cache_key, out, ttl)
    return out


def fetch_china_10y_yield() -> Dict[str, Any]:
    """获取最新中国 10 年期国债收益率（东方财富 datacenter）。"""
    cached = CACHE.get("bond_10y")
    if cached is not None:
        return cached
    try:
        resp = resilient_get(
            "https://datacenter-web.eastmoney.com/api/data/v1/get",
            params={
                "reportName": "RPTA_WEB_TREASURYYIELD",
                "columns": "SOLAR_DATE,EMM00166466,EMM00588704",
                "pageNumber": 1,
                "pageSize": 3,
                "sortColumns": "SOLAR_DATE",
                "sortTypes": "-1",
            },
            timeout=7.0,
            prefer_direct=True,
        )
        rows = ((resp.json().get("result") or {}).get("data")) or []
        if rows:
            latest = rows[0]
            y10 = _safe_float(latest.get("EMM00166466"))
            y2 = _safe_float(latest.get("EMM00588704"))
            if y10 is not None:
                out = {
                    "yield_10y": round(y10, 4),
                    "yield_2y": round(y2, 4) if y2 is not None else None,
                    "date": str(latest.get("SOLAR_DATE", ""))[:10],
                    "live": True,
                }
                CACHE.set("bond_10y", out, 1800.0)
                return out
    except Exception:
        pass

    fallback = float(load_settings().get("default_bond_10y", 1.60))
    return {"yield_10y": fallback, "yield_2y": None, "date": "默认参考值", "live": False}


def fetch_stock_dividends(code: str, limit: int = 6) -> List[Dict[str, Any]]:
    """查询个股近几年分红实施/预案记录。"""
    digits = re.sub(r"\D", "", code or "")
    if len(digits) != 6:
        return []
    cache_key = f"div:{digits}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = resilient_get(
            "https://datacenter-web.eastmoney.com/api/data/v1/get",
            params={
                "reportName": "RPT_SHAREBONUS_DET",
                "columns": "SECURITY_CODE,SECURITY_NAME_ABBR,REPORT_DATE,IMPL_PLAN_PROFILE,EX_DIVIDEND_DATE,PRETAX_BONUS_RMB",
                "filter": f'(SECURITY_CODE="{digits}")',
                "sortColumns": "REPORT_DATE",
                "sortTypes": "-1",
                "pageSize": limit,
            },
            timeout=7.0,
            prefer_direct=True,
        )
        rows = ((resp.json().get("result") or {}).get("data")) or []
        out = [
            {
                "report_date": str(r.get("REPORT_DATE", ""))[:10],
                "plan": str(r.get("IMPL_PLAN_PROFILE", "") or ""),
                "ex_date": str(r.get("EX_DIVIDEND_DATE", "") or "")[:10],
                "pretax_per_10": _safe_float(r.get("PRETAX_BONUS_RMB")),
            }
            for r in rows
            if r.get("IMPL_PLAN_PROFILE")
        ]
        CACHE.set(cache_key, out, 3600.0)
        return out
    except Exception:
        return []


def fetch_fx_rates() -> Dict[str, Any]:
    """拉取 USD/CNY、USD/CNH、USD/HKD 实时汇率（李大霄重点关注的货币市场与港币信号）。"""
    cached = CACHE.get("fx_rates")
    if cached is not None:
        return cached
    out: Dict[str, Any] = {}
    try:
        resp = resilient_get(
            "https://hq.sinajs.cn/list=fx_susdcny,fx_susdcnh,fx_susdhkd",
            headers={"Referer": "https://finance.sina.com.cn/"},
            timeout=6.0,
            prefer_direct=True,
        )
        raw = resp.content.decode("gbk", errors="ignore")
        mapping = {
            "fx_susdcny": ("usd_cny", "在岸人民币 USD/CNY"),
            "fx_susdcnh": ("usd_cnh", "离岸人民币 USD/CNH"),
            "fx_susdhkd": ("usd_hkd", "美元兑港币 USD/HKD"),
        }
        for line in raw.splitlines():
            for key, (field, label) in mapping.items():
                if f"hq_str_{key}=" in line:
                    vals = line.split('"', 2)[1].split(",")
                    if len(vals) >= 9:
                        price = _safe_float(vals[8]) or _safe_float(vals[1])
                        date_s = vals[-1].strip() if vals[-1] else ""
                        if price:
                            out[field] = {"label": label, "rate": round(price, 4), "date": date_s}
        if out:
            CACHE.set("fx_rates", out, 300.0)
    except Exception:
        pass
    return out


def search_securities(keyword: str, count: int = 10) -> List[Dict[str, Any]]:
    """按股票代码、中文名称或拼音首字母搜索全市场 A股/ETF/港股（腾讯 smartbox 实时联想）。"""
    q = (keyword or "").strip()
    if not q:
        return []
    cache_key = f"secsearch:{q}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    results: List[Dict[str, Any]] = []
    try:
        resp = resilient_get(
            "https://smartbox.gtimg.cn/s3/",
            params={"v": "2", "q": q, "t": "all"},
            timeout=6.0,
            prefer_direct=True,
        )
        raw = resp.content.decode("gbk", errors="ignore")
        m = re.search(r'v_hint="(.*)"', raw)
        if m and m.group(1):
            # 还原 \uXXXX 中文转义
            hint = m.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")
            for entry in hint.split("^"):
                parts = entry.split("~")
                if len(parts) < 5:
                    continue
                mkt, code, name, _py, sec_type = parts[0], parts[1], parts[2], parts[3], parts[4]
                if mkt not in {"sh", "sz", "bj", "hk"}:
                    continue
                symbol = f"{mkt}{code}"
                type_label = "ETF" if "ETF" in sec_type.upper() or is_etf_symbol(symbol, name) else (
                    "港股" if mkt == "hk" else ("指数" if sec_type.upper() == "ZS" else "A股")
                )
                results.append(
                    {
                        "symbol": symbol,
                        "code": code,
                        "name": name,
                        "type": type_label,
                        "is_etf": type_label == "ETF",
                    }
                )
                if len(results) >= count:
                    break
        if results:
            CACHE.set(cache_key, results, 600.0)
    except Exception:
        pass
    return results


def fetch_stock_notices(code: str, limit: int = 4) -> List[Dict[str, Any]]:
    """获取上市公司最新公告（东方财富 np-anotice-stock）。"""
    digits = re.sub(r"\D", "", code or "")
    if len(digits) != 6:
        return []
    try:
        resp = resilient_get(
            "https://np-anotice-stock.eastmoney.com/api/security/ann",
            params={
                "sr": -1,
                "page_size": limit,
                "page_index": 1,
                "ann_type": "A",
                "stock_list": digits,
                "f_node": "0",
                "s_node": "0",
                "client_source": "web",
            },
            timeout=6.0,
            prefer_direct=True,
        )
        rows = ((resp.json().get("data") or {}).get("list")) or []
        return [
            {
                "title": str(r.get("title", "")).strip(),
                "summary": "",
                "url": f"https://data.eastmoney.com/notices/detail/{digits}/{r.get('art_code', '')}.html",
                "source": "上市公司公告",
                "time": str(r.get("notice_date", ""))[:10],
            }
            for r in rows
            if r.get("title")
        ]
    except Exception:
        return []


def fetch_live_news(limit: int = 15) -> List[Dict[str, Any]]:
    """拉取新浪 7×24 财经电报实时快讯（失败时自动回退新浪滚动新闻）。"""
    cache_key = f"sina_live:{limit}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    items: List[Dict[str, Any]] = []
    # 1. 优先新浪 7×24 财经直播流
    try:
        resp = resilient_get(
            "https://zhibo.sina.com.cn/api/zhibo/feed",
            params={"zhibo_id": 152, "type": 0, "page": 1, "page_size": limit},
            timeout=7.0,
            prefer_direct=True,
        )
        lst = (((resp.json().get("result") or {}).get("data") or {}).get("feed") or {}).get("list") or []
        for row in lst:
            rich = str(row.get("rich_text", "") or "").strip()
            if not rich:
                continue
            m = re.match(r"【([^】]+)】\s*(.*)", rich)
            title = m.group(1) if m else rich[:50]
            summary = m.group(2)[:180] if m else rich[:180]
            dt_str = str(row.get("create_time", ""))[5:16]
            items.append(
                {
                    "title": title,
                    "summary": summary,
                    "url": str(row.get("docurl", "") or "").strip() or "https://finance.sina.com.cn/7x24/",
                    "source": "新浪7×24快讯",
                    "time": dt_str,
                }
            )
    except Exception:
        pass

    # 2. 兜底新浪滚动财经新闻
    if not items:
        try:
            resp = resilient_get(
                "https://feed.mix.sina.com.cn/api/roll/get",
                params={"pageid": 153, "lid": 2516, "k": "", "num": limit, "page": 1},
                timeout=7.0,
                prefer_direct=True,
            )
            data = ((resp.json().get("result") or {}).get("data")) or []
            for row in data:
                ts = row.get("ctime")
                dt_str = ""
                if ts:
                    try:
                        dt_str = datetime.fromtimestamp(int(ts)).strftime("%m-%d %H:%M")
                    except Exception:
                        dt_str = str(ts)
                items.append(
                    {
                        "title": str(row.get("title", "")).strip(),
                        "summary": str(row.get("intro", "") or row.get("summary", "")).strip()[:160],
                        "url": str(row.get("url", "")).strip(),
                        "source": str(row.get("media_name", "") or "新浪财经").strip(),
                        "time": dt_str,
                    }
                )
        except Exception:
            pass

    if items:
        CACHE.set(cache_key, items, 120.0)
    return items


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def search_web_news(keyword: str, limit: int = 8) -> List[Dict[str, Any]]:
    """按任意关键词（李大霄、汇金、社保基金、国九条、个股名等）实时联网检索最新财经新闻。"""
    kw = (keyword or "").strip()
    if not kw:
        return fetch_live_news(limit)
    cache_key = f"so_news:{kw}:{limit}"
    cached = CACHE.get(cache_key)
    if cached is not None:
        return cached
    items: List[Dict[str, Any]] = []
    try:
        from bs4 import BeautifulSoup

        resp = resilient_get(
            "https://news.so.com/ns",
            params={"q": kw, "rank": "pdate"},
            timeout=8.0,
            prefer_direct=True,
        )
        soup = BeautifulSoup(resp.text, "html.parser")
        seen_titles = set()
        for li in soup.select("li.res-list, .news-item, .g-card"):
            h3 = li.find("h3")
            link = (h3.find("a") if h3 else None) or li.find("a")
            if not link and not h3:
                continue
            title = (h3.get_text("", strip=True) if h3 else link.get_text("", strip=True)).strip()
            if not title or len(title) < 6:
                continue
            url = str(link.get("href", "") or "").strip() if link else ""
            src_el = li.select_one(".sitename, .newsinfo span, .p-author")
            time_el = li.select_one(".posttime, .newsinfo .time")
            desc_el = li.select_one(".content, .res-desc, p")
            full_meta = li.get_text(" ", strip=True)
            source = src_el.get_text(strip=True) if src_el else "财经资讯"
            pub_time = time_el.get_text(strip=True) if time_el else ""
            if not pub_time:
                tm = re.search(r"(\d{4}-\d{2}-\d{2}|\d+天前|\d+小时前|\d+分钟前|昨天|今天)", full_meta)
                if tm:
                    pub_time = tm.group(1)
            if title in seen_titles:
                continue
            seen_titles.add(title)
            summary = desc_el.get_text(" ", strip=True) if desc_el else ""
            if summary == title:
                summary = ""
            # 若 title 尾部粘连了来源/时间，尽量保持清爽
            items.append(
                {
                    "title": title[:110],
                    "summary": summary[:260] or full_meta[:200],
                    "url": url,
                    "source": source[:20] or "实时资讯",
                    "time": pub_time[:16] or "最新",
                }
            )
            if len(items) >= limit:
                break
    except Exception:
        pass

    # 若关键词是纯6位股票代码或未命中，追加上市公司公告兜底
    if not items and re.fullmatch(r"\d{6}", kw):
        items = fetch_stock_notices(kw, limit=limit)
    if not items:
        # 从新浪 7×24 快讯中按词筛选兜底
        live = fetch_live_news(30)
        items = [x for x in live if kw.lower() in (x["title"] + x["summary"]).lower()][:limit]

    if items:
        CACHE.set(cache_key, items, 180.0)
    return items
