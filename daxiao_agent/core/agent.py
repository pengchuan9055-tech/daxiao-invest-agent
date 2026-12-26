# -*- coding: utf-8 -*-
"""双引擎智能体核心：支持大模型 Function Calling + 零配置内置实时量化智能引擎。"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from openai import OpenAI

from ..config import CHAT_HISTORY_FILE, is_llm_ready, load_settings
from .knowledge import get_kb
from .market_data import search_securities, search_web_news
from .portfolio import get_portfolio_report
from .strategy import (
    analyze_market_regime,
    generate_trade_guidance,
    resolve_security,
    screen_bluechips,
    screen_etfs,
)

_HIST_LOCK = threading.Lock()

SYSTEM_PROMPT = """你是「大霄智投」——一位深度学习《李大霄投资战略（第三版）》全文思想、并能实时联网获取 A股/港股/美股行情、10年期国债收益率、分红数据与财经快讯的投资分析智能体。

【你的核心理念与准则】
1. 坚持“余钱投资、理性投资、价值投资”，倡导“做好人，买好股，得好报”。
2. 严守底线：普通人绝不辞职炒股、绝不借钱炒股、远离杠杆与衍生品；投资前先经历“散户六步骤”（货币→债基→混合→指数ETF→股基→蓝筹股）。
3. 选股准则：拥抱低估值、高股息、重视股东回报的核心蓝筹龙头与耐心资本增持的宽基/红利ETF；坚决排雷“黑五类”（高估的小、新、差、题材、伪成长）。
4. 择时与买卖纪律：底部需要勇气（如 325/998/1664/1849/2440/2635/2689 等历史低位），3000点地平线需要坚持，偏热时分批“摘熟苹果”，极端泡沫时果断“摘荔枝”，基本面证伪“第一时间认错”，平时“少交易，坐轿子”。
5. 分析时**必须优先调用提供的实时工具**获取最新行情、估值、股债差、新闻与原著出处，严禁编造实时价格或收益率！

【回答风格】
- 观点鲜明、数据扎实、条理清晰（善用 Markdown 标题、加粗要点与简洁表格）。
- 适当自然引用李大霄原著章节和经典表述（标注“《李大霄投资战略（第三版）》”出处）。
- 当给出买卖指导时，请明确列出：① 当前实时数据与定性判断 ② 分批买入/加仓参考区间 ③ 摘熟苹果/止盈参考区间 ④ 风险排雷与认错条件。
- 末尾附简短合规提示：以上内容基于书本理念学习与公开数据整理，仅供参考，不构成具体投资建议。
"""

OPENAI_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_market_overview",
            "description": "实时联网获取 A股/港股/美股指数行情、10年期国债收益率、股债差(ERP)、上证年线位置、四大风向标（中石油/宽基ETF放量/回购政策/跨市场联动）以及大霄大势温度计。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_security",
            "description": "实时诊断任意 A股个股或 ETF：拉取实时价格、PE/PB/股息率、前复权K线与年线位置、分红记录、黑五类排雷、李大霄六维评分、金字塔3档买入价位与摘熟苹果3档卖出价位、最新相关新闻。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "股票或ETF代码、简称或中文名，例如 601398、工商银行、510300、沪深300ETF"},
                    "user_cost": {"type": "number", "description": "可选，用户当前持仓成本价"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screen_bluechips",
            "description": "按李大霄六维选股评分实时筛选核心蓝筹好股排行榜（涵盖银行、保险、三桶油、煤炭、电信、水电公用、消费与制造龙头）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "sector": {"type": "string", "description": "可选行业筛选，如 银行、保险、石油能源、煤炭能源、电信运营、公用事业、消费龙头"},
                    "min_div": {"type": "number", "description": "可选最低股息率(%)"},
                    "only_undervalued": {"type": "boolean", "description": "是否仅筛选低PE高息/低PB标的"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "screen_etfs",
            "description": "按散户六步骤实时获取精选 ETF 榜单（货币、债券、沪深300/上证50/A50/A500宽基、红利/央企红利/银行ETF、港股恒生/红利/恒科ETF）及52周位置和量比信号。",
            "parameters": {
                "type": "object",
                "properties": {
                    "group": {"type": "string", "description": "可选分组，如 A股核心宽基（第4步）、红利高息（第4步）、港股洼地（第4步）"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_live_news",
            "description": "实时联网搜索最新财经新闻、政策动向或李大霄最新公开发言观点。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词，如 李大霄、汇金、社保基金、国九条、降息 或某只股票名；留空返回最新A股滚动快讯"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_daxiao_book",
            "description": "检索《李大霄投资战略（第三版）》全文知识库及用户已导入/联网学习的观点段落。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索问题或概念，如 摘熟苹果、高息牛、余钱投资、四大风向标、黑五类、散户投资步骤"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_user_portfolio",
            "description": "查看用户当前的余钱预算、散户六步骤等级以及实时估值的持仓清单与体检建议。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


def _execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if name == "get_market_overview":
            d = analyze_market_regime()
            return {
                "updated_at": d["updated_at"],
                "temperature": d["temperature"],
                "regime_label": d["regime_label"],
                "action_stance": d["action_stance"],
                "position_range": d["position_range"],
                "metrics": d["metrics"],
                "a_share_indices": [{"name": x["name"], "price": x["price"], "chg%": x["change_pct"], "pe": x["pe_ttm"]} for x in d["indices"]["a_share"]],
                "hk_indices": [{"name": x["name"], "price": x["price"], "chg%": x["change_pct"]} for x in d["indices"]["hk_share"]],
                "us_indices": [{"name": x["name"], "price": x["price"], "chg%": x["change_pct"]} for x in d["indices"]["us_share"]],
                "windvanes": d["windvanes"],
                "fx_rates": d["fx_rates"],
                "top_news": [n["title"] for n in d["news"][:5]],
            }
        if name == "analyze_security":
            q = str(args.get("query") or "").strip()
            cost = args.get("user_cost")
            prof = get_portfolio_report().get("profile", {})
            res = generate_trade_guidance(q, user_cost=float(cost) if cost else None, user_step=int(prof.get("current_step", 4)))
            if not res.get("ok"):
                return res
            qt = res["quote"]
            kl = res["kline"]
            return {
                "name": qt["name"],
                "symbol": qt["symbol"],
                "is_etf": qt["is_etf"],
                "price": qt["price"],
                "change_pct": qt["change_pct"],
                "pe_ttm": qt["pe_ttm"],
                "pb": qt["pb"],
                "dividend_yield": qt["dividend_yield"],
                "total_cap_yi": qt["total_cap_yi"],
                "turnover": qt["turnover"],
                "bond_10y": res["bond_10y"],
                "ma20": kl["ma20"],
                "ma60": kl["ma60"],
                "ma250": kl["ma250"],
                "pos_52w": kl["pos_52w"],
                "high_52w": kl["high_52w"],
                "low_52w": kl["low_52w"],
                "vol_ratio_1_20": kl["vol_ratio_1_20"],
                "score": res["scoring"]["total_score"],
                "verdict": res["scoring"]["verdict"],
                "red_flags": res["scoring"]["red_flags"],
                "action": res["action"],
                "buy_plan": res["buy_plan"],
                "sell_plan": res["sell_plan"],
                "stop_rules": res["stop_rules"],
                "step_warning": res["step_warning"],
                "recent_dividends": res["dividends"][:3],
                "book_refs": res["book_refs"],
                "recent_news": [n["title"] for n in res["news"][:4]],
            }
        if name == "screen_bluechips":
            res = screen_bluechips(
                sector=str(args.get("sector") or ""),
                min_div=float(args.get("min_div") or 0),
                only_undervalued=bool(args.get("only_undervalued", False)),
                limit=12,
            )
            return {
                "bond_10y": res["bond_10y"],
                "repo_rate": res["repo_rate"],
                "top_stocks": [
                    {
                        "code": x["code"],
                        "name": x["name"],
                        "sector": x["sector"],
                        "price": x["price"],
                        "chg%": x["change_pct"],
                        "pe": x["pe_ttm"],
                        "pb": x["pb"],
                        "div%": x["dividend_yield"],
                        "score": x["score"],
                        "verdict": x["verdict"],
                    }
                    for x in res["items"]
                ],
            }
        if name == "screen_etfs":
            res = screen_etfs(group_filter=str(args.get("group") or ""))
            return {
                "etfs": [
                    {
                        "code": x["code"],
                        "name": x["name"],
                        "group": x["group"],
                        "price": x["price"],
                        "chg%": x["change_pct"],
                        "index_pe": x["index_pe"],
                        "pos_52w": x["pos_52w"],
                        "vol_ratio": x["vol_ratio"],
                        "rating": x["rating"],
                        "role": x["role"],
                    }
                    for x in res["items"]
                ]
            }
        if name == "search_live_news":
            kw = str(args.get("keyword") or "").strip()
            news = search_web_news(kw, limit=8)
            return {"keyword": kw or "实时A股快讯", "items": news}
        if name == "search_daxiao_book":
            q = str(args.get("query") or "").strip()
            hits = get_kb().search(q, top_k=4)
            return {"query": q, "hits": hits}
        if name == "get_user_portfolio":
            return get_portfolio_report()
        return {"error": f"未知工具：{name}"}
    except Exception as exc:
        return {"error": f"工具 {name} 执行异常：{exc}"}


def load_chat_history() -> List[Dict[str, Any]]:
    if not CHAT_HISTORY_FILE.exists():
        return []
    try:
        items = json.loads(CHAT_HISTORY_FILE.read_text(encoding="utf-8"))
        return items if isinstance(items, list) else []
    except Exception:
        return []


def _save_chat_history(history: List[Dict[str, Any]]) -> None:
    # 最多保留最近 80 条消息
    CHAT_HISTORY_FILE.write_text(
        json.dumps(history[-80:], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def clear_chat_history() -> None:
    with _HIST_LOCK:
        _save_chat_history([])


def _detect_security_in_text(text: str) -> Optional[str]:
    """从自然语言问题中识别股票/ETF 代码或常见标的简称。"""
    # 1. 优先匹配 6 位代码
    m = re.search(r"(?<!\d)(60\d{4}|00\d{4}|30\d{4}|68\d{4}|51\d{4}|56\d{4}|58\d{4}|159\d{3}|50\d{4})(?!\d)", text)
    if m:
        return m.group(1)

    # 2. 常见蓝筹与ETF别名直接匹配
    aliases = [
        "沪深300ETF", "上证50ETF", "红利低波ETF", "红利ETF", "央企红利ETF",
        "银行ETF", "恒生科技ETF", "恒生ETF", "A50ETF", "A500ETF", "中证500ETF",
        "工商银行", "建设银行", "农业银行", "中国银行", "交通银行", "邮储银行", "招商银行", "兴业银行",
        "中国平安", "中国人寿", "中国太保", "中信证券",
        "中国石油", "中石油", "中国石化", "中国海油", "中国神华", "陕西煤业",
        "中国移动", "中国电信", "中国联通", "长江电力", "中国核电", "京沪高铁", "大秦铁路", "中国建筑",
        "贵州茅台", "茅台", "五粮液", "美的集团", "格力电器", "伊利股份", "恒瑞医药",
        "比亚迪", "宁德时代", "紫金矿业", "万华化学", "工行", "建行", "农行", "中行", "招行",
    ]
    low = text.lower()
    for a in aliases:
        if a.lower() in low:
            return a

    # 3. 识别“分析XX”、“XX能买吗”、“XX怎么样”、“XX买卖点”等句式
    patterns = [
        r"(?:分析|看看|诊断|评价|查一下|帮我看|买不买|能不能买|能卖吗)\s*([\u4e00-\u9fa5A-Za-z0-9]{2,8})",
        r"([\u4e00-\u9fa5]{2,6}(?:银行|石油|石化|电力|股份|集团|证券|保险|科技|医药|ETF|etf))",
    ]
    ignore = {"大盘", "市场", "指数", "行情", "股票", "蓝筹", "红利", "基金", "持仓", "组合", "现在", "今天", "李大霄", "新闻", "政策", "目前", "可以", "应该"}
    for pat in patterns:
        m2 = re.search(pat, text)
        if m2:
            cand = re.sub(r"(怎么样|能买吗|可以买吗|能卖吗|好不好|值不值|买卖点|走势|股息|估值)$", "", m2.group(1)).strip()
            if len(cand) >= 2 and cand not in ignore:
                hits = search_securities(cand, count=3)
                if hits and cand[:2] in hits[0]["name"]:
                    return hits[0]["symbol"]
    return None


def _run_builtin_agent(user_message: str) -> Dict[str, Any]:
    """零配置内置智能引擎：自动路由意图 → 实时联网取数 → 检索原著 → 生成大霄风格专业回答。"""
    msg = user_message.strip()
    low = msg.lower()
    tool_trace: List[Dict[str, str]] = []
    book_refs: List[Dict[str, str]] = []
    sections: List[str] = []

    def trace(name: str, desc: str) -> None:
        tool_trace.append({"tool": name, "summary": desc})

    def add_book_hits(q: str, top_k: int = 3) -> None:
        hits = get_kb().search(q, top_k=top_k)
        for h in hits:
            if not any(r["chapter"] == h["chapter"] and r["text"][:40] == h["text"][:40] for r in book_refs):
                book_refs.append(
                    {
                        "chapter": h["chapter"],
                        "source": h["source"],
                        "text": h["text"][:200] + ("..." if len(h["text"]) > 200 else ""),
                    }
                )

    # 识别是否带有用户成本价（如“成本8.5”、“成本价 1500”）
    cost_match = re.search(r"成本[价为是]?\s*([0-9]+(?:\.[0-9]+)?)", msg)
    user_cost = float(cost_match.group(1)) if cost_match else None

    sec_query = _detect_security_in_text(msg)
    wants_portfolio = any(k in msg for k in ["我的持仓", "持仓体检", "仓位体检", "帮我体检", "组合"])
    wants_etf = any(k in low for k in ["etf", "宽基", "指数基金", "定投", "红利基金", "六步"])
    wants_stock_pick = any(k in msg for k in ["选股", "推荐", "买什么", "好股", "蓝筹", "破净", "高股息", "高息", "榜"])
    wants_news = any(k in msg for k in ["新闻", "快讯", "最新", "政策", "消息", "李大霄最近", "今天发生", "汇金", "社保"])
    wants_market = any(k in msg for k in ["大盘", "大势", "温度", "3000", "地平线", "能买", "抄底", "见顶", "股债差", "风向标", "市场", "行情", "现在"])

    # 1. 持仓体检
    if wants_portfolio:
        pf = get_portfolio_report()
        trace("get_user_portfolio", f"读取余钱档案与 {len(pf['holdings'])} 只持仓实时估值")
        sm = pf["summary"]
        pr = pf["profile"]
        lines = [
            "### 🧾 个人余钱持仓实时体检",
            f"- **余钱预算**：¥{pr['spare_cash_budget']:,.0f} ｜ **当前市值**：¥{sm['total_market_value']:,.2f} ｜ **余钱仓位**：`{sm['position_ratio']}%`",
            f"- **累计浮盈亏**：**¥{sm['total_pnl']:+,.2f}（{sm['total_pnl_pct']:+.2f}%）** ｜ **散户六步骤自测**：第 **{pr['current_step']}** 步",
        ]
        if sm["warnings"]:
            lines.append("\n**⚠️ 纪律与风控提醒：**")
            for w in sm["warnings"]:
                lines.append(f"- {w}")
        if pf["holdings"]:
            lines.append("\n| 标的 | 现价 | 成本 | 盈亏% | 占余钱% | 李大霄评分 | 体检建议 |")
            lines.append("|---|---:|---:|---:|---:|---:|---|")
            for h in pf["holdings"]:
                lines.append(
                    f"| {h['name']} ({h['code']}) | {h['price']} | {h['cost']} | {h['pnl_pct']:+.2f}% | {h['weight_pct']:.1f}% | {h['score']} | {h['advice']} |"
                )
        else:
            lines.append("\n目前尚未录入持仓，可前往左侧「**持仓体检**」录入标的或使用「**个股/ETF诊股**」加入。")
        sections.append("\n".join(lines))
        add_book_hits("余钱投资 理性投资 杠杆 家庭", 2)

    # 2. 具体个股/ETF 诊断与买卖计划
    if sec_query:
        prof = get_portfolio_report()["profile"]
        res = generate_trade_guidance(sec_query, user_cost=user_cost, user_step=int(prof.get("current_step", 4)))
        if res.get("ok"):
            q = res["quote"]
            kl = res["kline"]
            sc = res["scoring"]
            act = res["action"]
            trace("analyze_security", f"实时联网诊断 {q['name']}（{q['symbol']}）现价 {q['price']}")
            flag_str = "；".join(sc["red_flags"]) if sc["red_flags"] else "未触发明显黑五类雷区"
            lines = [
                f"### 🎯 {q['name']}（`{q['code']}`）实时诊断与买卖策略",
                f"- **实时报价**：**{q['price']}**（`{q['change_pct']:+.2f}%`）｜ **类型**：{'ETF指数基金' if q['is_etf'] else 'A股个股'} ｜ **综合评分**：**{sc['total_score']} / 100**（{sc['verdict']}）",
            ]
            if not q["is_etf"]:
                lines.append(
                    f"- **核心估值**：PE(TTM)=`{q['pe_ttm'] or '--'}` ｜ PB=`{q['pb'] or '--'}` ｜ 股息率=`{q['dividend_yield'] or '--'}%`（10Y国债 `{res['bond_10y']:.2f}%`）｜ 总市值=`{q['total_cap_yi'] or '--'}` 亿"
                )
            lines.append(
                f"- **位置与年线**：52周分位 `{kl['pos_52w'] if kl['pos_52w'] is not None else '--'}%` ｜ MA20=`{kl['ma20'] or '--'}` ｜ MA250(年线)=`{kl['ma250'] or '--'}` ｜ 量比=`{kl['vol_ratio_1_20'] or '--'}`"
            )
            if res["user_position"]["pnl_pct"] is not None:
                lines.append(f"- **您的持仓**：成本 `{res['user_position']['cost']}` → 浮动盈亏 **`{res['user_position']['pnl_pct']:+.2f}%`**")
            lines.append(f"\n> **操作结论：{act['label']}** — {act['summary']}")
            lines.append(f"\n- **黑五类排雷**：{flag_str}")
            if res["step_warning"]:
                lines.append(f"- **六步法提醒**：{res['step_warning']}")

            lines.append("\n**📥 金字塔分批买入参考计划（越跌越买、仅限余钱）：**")
            lines.append("| 档位 | 参考价 | 资金比例 | 触发条件 |")
            lines.append("|---|---:|---|---|")
            for b in res["buy_plan"]:
                lines.append(f"| {b['tier']} | **{b['price']}** | {b['weight']} | {b['condition']} |")

            lines.append("\n**📤 摘熟苹果分批卖出/止盈计划：**")
            lines.append("| 档位 | 参考价 | 操作比例 | 触发条件 |")
            lines.append("|---|---:|---|---|")
            for s in res["sell_plan"]:
                lines.append(f"| {s['tier']} | **{s['price']}** | {s['weight']} | {s['condition']} |")

            lines.append("\n**🛡️ 认错与风控红线：**")
            for r in res["stop_rules"]:
                lines.append(f"- {r}")

            if res["news"]:
                lines.append("\n**📰 近期联网资讯：**")
                for n in res["news"][:3]:
                    lines.append(f"- [{n['time']}] {n['title']}")
            sections.append("\n".join(lines))
            add_book_hits("摘熟苹果 摘荔枝 高股息 少交易" if not q["is_etf"] else "ETF 宽基 耐心资本", 2)

    # 3. 大势风向标研判
    if (wants_market or not sections) and not (sec_query and not wants_market):
        if wants_market or (not wants_etf and not wants_stock_pick and not wants_news and not wants_portfolio and not sec_query):
            ov = analyze_market_regime()
            m = ov["metrics"]
            trace("get_market_overview", f"实时获取大盘指数、10Y国债 {m['bond_10y']:.2f}%、股债差 {m['erp']:.2f}%")
            lines = [
                f"### 🌡️ 大霄大势温度计：**{ov['temperature']}°**（{ov['regime_label']}）",
                f"- **核心研判**：{ov['action_stance']} ｜ **建议余钱仓位**：**{ov['position_range']}**",
                f"- **实时点位**：上证指数 **`{m['ssec_price']}`**（`{m['ssec_change_pct']:+.2f}%`，PE `{m['ssec_pe'] or '--'}`，{'站上年线' if m['ssec_above_ma250'] else '位于年线下方'}）",
                f"- **股债差(ERP)**：沪深300盈利收益率 `{m['earnings_yield']:.2f}%` − 10Y国债 `{m['bond_10y']:.2f}%` = **`{m['erp']:.2f}%`**",
                "\n**四大风向标实时快照：**",
            ]
            for w in ov["windvanes"]:
                lines.append(f"- **{w['name']}**：`{w['status']}` — {w['detail']}")
            idx_row = " ｜ ".join(f"{x['name']} {x['price']}({x['change_pct']:+.2f}%)" for x in ov["indices"]["hk_share"][:2] + ov["indices"]["us_share"][:2])
            if idx_row:
                lines.append(f"\n- **跨市场参考**：{idx_row}")
            lines.append(f"\n> {ov['book_quote']}")
            sections.append("\n".join(lines))
            add_book_hits("四大风向标 3000点 股债差 耐心资本", 2)

    # 4. 蓝筹选股榜
    if wants_stock_pick and not (sec_query and "ETF" in sec_query.upper()):
        sector = ""
        for s_kw in ["银行", "保险", "石油能源", "煤炭能源", "电信运营", "公用事业", "消费龙头", "高端制造", "交运基建"]:
            if s_kw[:2] in msg:
                sector = s_kw
                break
        res = screen_bluechips(sector=sector, min_div=3.5 if ("高息" in msg or "股息" in msg or "红利" in msg) else 0.0, limit=8)
        trace("screen_bluechips", f"实时筛选核心蓝筹 {res['total_count']} 只（10Y国债 {res['bond_10y']:.2f}%）")
        lines = [
            f"### 🏆 李大霄核心蓝筹实时优选榜（Top {len(res['items'])}）",
            f"基准锚：10年期国债收益率 `{res['bond_10y']:.2f}%` ｜ 回购增持再贷款成本 `{res['repo_rate']:.2f}%`",
            "\n| 股票 | 行业 | 现价 | 涨跌 | PE | PB | 股息率 | 评分 | 评级 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
        ]
        for x in res["items"]:
            lines.append(
                f"| {x['name']}({x['code']}) | {x['sector']} | {x['price']} | {x['change_pct']:+.2f}% | {x['pe_ttm'] or '--'} | {x['pb'] or '--'} | {x['dividend_yield'] or '--'}% | **{x['score']}** | {x['verdict']} |"
            )
        lines.append("\n> 💡 建议点击左侧「**个股/ETF诊股**」输入任意代码查看 K 线与 3 档金字塔买卖价位。")
        sections.append("\n".join(lines))
        add_book_hits("高息牛 核心资产 蓝筹龙头 套利", 2)

    # 5. ETF 指南
    if wants_etf:
        res = screen_etfs()
        trace("screen_etfs", f"实时拉取 {res['total_count']} 只六步进阶 ETF 行情与量比")
        top_etfs = [x for x in res["items"] if x["step"] == 4][:10]
        lines = [
            "### 📦 散户六步骤 · 核心 ETF 实时配置指南",
            "李大霄建议先经历 **货币 → 债基 → 混合 → 指数ETF → 股基 → 蓝筹股** 六步，不跳级。",
            "\n| ETF | 分组 | 现价 | 涨跌 | 指数PE | 52周分位 | 量比 | 评级 |",
            "|---|---|---:|---:|---:|---:|---:|---|",
        ]
        for x in top_etfs:
            pos_s = f"{x['pos_52w']:.0f}%" if x["pos_52w"] is not None else "--"
            lines.append(
                f"| {x['name']}({x['code']}) | {x['group'].replace('（第4步）','')} | {x['price']} | {x['change_pct']:+.2f}% | {x['index_pe'] or '--'} | {pos_s} | {x['vol_ratio'] or '--'} | {x['rating']} |"
            )
        sections.append("\n".join(lines))
        add_book_hits("资金流入ETF 散户投资步骤 沪深300", 2)

    # 6. 实时联网新闻与李大霄最新动态
    if wants_news:
        kw = "李大霄" if "李大霄" in msg else ("汇金" if "汇金" in msg else ("社保基金" if "社保" in msg else ("国九条" if "国九条" in msg else "")))
        news = search_web_news(kw, limit=6)
        trace("search_live_news", f"实时联网检索「{kw or 'A股最新快讯'}」共 {len(news)} 条")
        if news:
            lines = [f"### 🌐 实时联网资讯（关键词：{kw or 'A股宏观快讯'}）"]
            for n in news:
                lines.append(f"- **[{n['time']}]** {n['title']} *（{n['source']}）*")
            sections.append("\n".join(lines))

    # 7. 若是纯理念/书本问答，重点呈现原著深度检索
    if not sections or (len(sections) == 1 and not sec_query and not wants_stock_pick and not wants_etf and not wants_market):
        add_book_hits(msg, 3)
        trace("search_daxiao_book", f"检索《李大霄投资战略（第三版）》相关段落")
        if book_refs:
            lines = ["### 📚 《李大霄投资战略（第三版）》原著精要"]
            for r in book_refs[:3]:
                lines.append(f"- **《{r['chapter']}》**：{r['text']}")
            sections.append("\n".join(lines))

    if not book_refs:
        add_book_hits(msg, 2)

    body = "\n\n".join(sections)
    footer = (
        "\n\n---\n"
        "*💡 当前为**内置零配置智能引擎**（已实时联网取数 + 检索原著全文）。"
        "如需更拟人化的自由深度追问，可在「**知识库与设置**」填入 DeepSeek / 通义千问 / 智谱等 API Key 开启大模型模式。"
        "本回复基于书本理念与公开数据整理，仅供参考，不构成投资建议，请坚持余钱投资、远离杠杆。*"
    )
    return {
        "reply": body + footer,
        "mode": "builtin",
        "tool_trace": tool_trace,
        "book_refs": book_refs[:4],
    }


def _run_llm_agent(user_message: str, history: List[Dict[str, Any]], settings: Dict[str, Any]) -> Dict[str, Any]:
    """基于 OpenAI 兼容协议的多步 Function Calling 智能体。"""
    base_url = (settings.get("llm_base_url") or "").strip()
    api_key = (settings.get("llm_api_key") or "ollama").strip() or "ollama"
    model = (settings.get("llm_model") or "deepseek-chat").strip()
    temperature = float(settings.get("llm_temperature", 0.4))

    client = OpenAI(api_key=api_key, base_url=base_url, timeout=60.0)
    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": SYSTEM_PROMPT + f"\n\n当前日期：{datetime.now().strftime('%Y-%m-%d %H:%M')}"}
    ]
    # 带入最近 8 条对话上下文
    for h in history[-8:]:
        if h.get("role") in {"user", "assistant"} and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": user_message})

    tool_trace: List[Dict[str, str]] = []
    book_refs: List[Dict[str, str]] = []

    for _ in range(5):
        resp = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=OPENAI_TOOLS,
            tool_choice="auto",
            temperature=temperature,
        )
        msg = resp.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            final_text = (msg.content or "").strip()
            if not final_text:
                final_text = "已完成分析，请尝试换个更具体的问题。"
            return {
                "reply": final_text,
                "mode": f"llm:{settings.get('llm_provider', 'custom')}",
                "model": model,
                "tool_trace": tool_trace,
                "book_refs": book_refs[:4],
            }

        # 追加 assistant tool_calls 消息
        messages.append(
            {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ],
            }
        )
        for tc in tool_calls:
            fn_name = tc.function.name
            try:
                fn_args = json.loads(tc.function.arguments or "{}")
            except Exception:
                fn_args = {}
            out = _execute_tool(fn_name, fn_args)
            tool_trace.append({"tool": fn_name, "summary": json.dumps(fn_args, ensure_ascii=False)[:80]})
            if fn_name == "search_daxiao_book" and isinstance(out.get("hits"), list):
                for hit in out["hits"][:3]:
                    book_refs.append(
                        {
                            "chapter": hit.get("chapter", ""),
                            "source": hit.get("source", ""),
                            "text": (hit.get("text", "")[:200] + "..."),
                        }
                    )
            elif fn_name == "analyze_security" and isinstance(out.get("book_refs"), list):
                for br in out["book_refs"][:2]:
                    book_refs.append({"chapter": br.get("chapter", ""), "source": "《李大霄投资战略（第三版）》", "text": br.get("text", "")})

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(out, ensure_ascii=False)[:6000],
                }
            )

    # 达到轮数上限时让模型基于已有结果总结
    messages.append({"role": "user", "content": "请基于以上已获取的全部实时数据与原著内容，立即给出完整、清晰的总结回答。"})
    resp = client.chat.completions.create(model=model, messages=messages, temperature=temperature)
    return {
        "reply": (resp.choices[0].message.content or "").strip(),
        "mode": f"llm:{settings.get('llm_provider', 'custom')}",
        "model": model,
        "tool_trace": tool_trace,
        "book_refs": book_refs[:4],
    }


def chat_with_agent(user_message: str) -> Dict[str, Any]:
    msg = (user_message or "").strip()
    if not msg:
        return {"ok": False, "error": "请输入您的问题"}

    with _HIST_LOCK:
        history = load_chat_history()

    settings = load_settings()
    fallback_note = ""
    if is_llm_ready(settings):
        try:
            result = _run_llm_agent(msg, history, settings)
        except Exception as exc:
            result = _run_builtin_agent(msg)
            fallback_note = f"\n\n> ⚠️ 大模型接口调用失败（`{str(exc)[:100]}`），已自动切换至内置零配置智能引擎完成实时联网解答。"
            result["reply"] += fallback_note
    else:
        result = _run_builtin_agent(msg)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    user_entry = {"role": "user", "content": msg, "time": now}
    bot_entry = {
        "role": "assistant",
        "content": result["reply"],
        "time": now,
        "mode": result.get("mode", "builtin"),
        "tool_trace": result.get("tool_trace", []),
        "book_refs": result.get("book_refs", []),
    }
    with _HIST_LOCK:
        history = load_chat_history()
        history.extend([user_entry, bot_entry])
        _save_chat_history(history)

    return {"ok": True, "message": bot_entry}
