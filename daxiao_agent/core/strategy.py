# -*- coding: utf-8 -*-
"""李大霄投资战略量化研判引擎：大势温度计、六维选股评分、散户六步ETF指南、金字塔买卖计划。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from ..config import load_settings
from .knowledge import CORE_FRAMEWORK, get_kb
from .market_data import (
    fetch_china_10y_yield,
    fetch_fx_rates,
    fetch_kline,
    fetch_live_news,
    fetch_stock_dividends,
    fetch_tencent_quotes,
    is_etf_symbol,
    is_index_symbol,
    normalize_symbol,
    search_securities,
    search_web_news,
)

# ─── 内置：40 只核心蓝筹观察池（覆盖银行/保险/能源/电信/公用/消费/制造科技龙头） ───────────
BLUECHIP_POOL: List[Dict[str, str]] = [
    # 国有大行 & 优质银行
    {"symbol": "sh601398", "sector": "银行", "tag": "国有大行核心"},
    {"symbol": "sh601939", "sector": "银行", "tag": "国有大行高息"},
    {"symbol": "sh601288", "sector": "银行", "tag": "国有大行高息"},
    {"symbol": "sh601988", "sector": "银行", "tag": "国有大行高息"},
    {"symbol": "sh601658", "sector": "银行", "tag": "国有大行"},
    {"symbol": "sh601328", "sector": "银行", "tag": "国有大行破净"},
    {"symbol": "sh600036", "sector": "银行", "tag": "零售银行龙头"},
    {"symbol": "sh601166", "sector": "银行", "tag": "股份行高息"},
    {"symbol": "sh600016", "sector": "银行", "tag": "股份行低估值"},
    # 保险 & 非银金融
    {"symbol": "sh601318", "sector": "保险", "tag": "综合金融龙头"},
    {"symbol": "sh601628", "sector": "保险", "tag": "寿险央企龙头"},
    {"symbol": "sh601601", "sector": "保险", "tag": "险资高息龙头"},
    {"symbol": "sh601336", "sector": "保险", "tag": "寿险蓝筹"},
    {"symbol": "sh600030", "sector": "券商", "tag": "投行航母龙头"},
    # 三桶油 & 煤炭能源
    {"symbol": "sh601857", "sector": "石油能源", "tag": "四大风向标锚"},
    {"symbol": "sh600028", "sector": "石油能源", "tag": "高息石化央企"},
    {"symbol": "sh600938", "sector": "石油能源", "tag": "海上油气龙头"},
    {"symbol": "sh601088", "sector": "煤炭能源", "tag": "高股息煤炭龙头"},
    {"symbol": "sh601225", "sector": "煤炭能源", "tag": "高息煤炭蓝筹"},
    {"symbol": "sh600188", "sector": "煤炭能源", "tag": "煤炭央国企"},
    # 三大运营商
    {"symbol": "sh600941", "sector": "电信运营", "tag": "高息数字央企"},
    {"symbol": "sh601728", "sector": "电信运营", "tag": "电信云网央企"},
    {"symbol": "sh600050", "sector": "电信运营", "tag": "运营商龙头"},
    # 公用事业 / 水电核电 / 交运
    {"symbol": "sh600900", "sector": "公用事业", "tag": "水电永续红利"},
    {"symbol": "sh600886", "sector": "公用事业", "tag": "清洁能源央企"},
    {"symbol": "sh601985", "sector": "公用事业", "tag": "核电央企龙头"},
    {"symbol": "sh600011", "sector": "公用事业", "tag": "火电绿电龙头"},
    {"symbol": "sh601816", "sector": "交运基建", "tag": "京沪高铁核心"},
    {"symbol": "sh601006", "sector": "交运基建", "tag": "高息铁路龙头"},
    {"symbol": "sh601668", "sector": "交运基建", "tag": "基建央企破净"},
    # 消费 & 医药核心资产
    {"symbol": "sh600519", "sector": "消费龙头", "tag": "白酒核心资产"},
    {"symbol": "sz000858", "sector": "消费龙头", "tag": "浓香白酒龙头"},
    {"symbol": "sz000333", "sector": "家电制造", "tag": "白电全球龙头"},
    {"symbol": "sz000651", "sector": "家电制造", "tag": "高息白电蓝筹"},
    {"symbol": "sh600887", "sector": "消费龙头", "tag": "乳业龙头"},
    {"symbol": "sh600276", "sector": "医药龙头", "tag": "创新药龙头"},
    # 高端制造 & 科技核心
    {"symbol": "sz002594", "sector": "高端制造", "tag": "新能源车龙头"},
    {"symbol": "sz300750", "sector": "高端制造", "tag": "动力电池龙头"},
    {"symbol": "sh601899", "sector": "有色资源", "tag": "全球矿业龙头"},
    {"symbol": "sh600309", "sector": "化工龙头", "tag": "全球MDI龙头"},
]

# ─── 内置：18 只散户六步骤精选 ETF 池 ─────────────────────────────────────────────
ETF_POOL: List[Dict[str, Any]] = [
    # 第1步：货币防御
    {"symbol": "sh511880", "step": 1, "group": "货币防御（第1步）", "index_sym": None, "role": "场内现金蓄水池，随时准备低位播种"},
    # 第2步：债券配置
    {"symbol": "sh511260", "step": 2, "group": "债券底仓（第2步）", "index_sym": None, "role": "十年国债防御底仓，警惕重债轻股错配"},
    {"symbol": "sh511010", "step": 2, "group": "债券底仓（第2步）", "index_sym": None, "role": "5年期国债ETF，稳健利率工具"},
    # 第4步：A股核心宽基（耐心资本主战场）
    {"symbol": "sh510300", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000300", "role": "汇金耐心资本核心增持标的"},
    {"symbol": "sh510310", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000300", "role": "低费率沪深300宽基配置"},
    {"symbol": "sh510050", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000016", "role": "A股最核心大蓝筹前50强"},
    {"symbol": "sz159591", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000300", "role": "中证A50行业龙头精选"},
    {"symbol": "sh510500", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000905", "role": "中证500中盘均衡宽基"},
    {"symbol": "sh563360", "step": 4, "group": "A股核心宽基（第4步）", "index_sym": "sh000300", "role": "中证A500新一代核心宽基"},
    # 第4步：高股息与红利（「高息牛」先锋）
    {"symbol": "sh510880", "step": 4, "group": "红利高息（第4步）", "index_sym": "sh000922", "role": "上证红利老牌高息核心"},
    {"symbol": "sh512890", "step": 4, "group": "红利高息（第4步）", "index_sym": "sh000922", "role": "红利低波攻守兼备代表"},
    {"symbol": "sh515180", "step": 4, "group": "红利高息（第4步）", "index_sym": "sh000922", "role": "中证红利全市场高息指数"},
    {"symbol": "sh561580", "step": 4, "group": "红利高息（第4步）", "index_sym": "sh000922", "role": "央企红利低估高息主力"},
    {"symbol": "sh512800", "step": 4, "group": "红利高息（第4步）", "index_sym": "sh000016", "role": "国有银行破净高息板块"},
    # 第4步：港股核心资产（先救港股/AH溢价洼地）
    {"symbol": "sz159920", "step": 4, "group": "港股洼地（第4步）", "index_sym": "hkHSI", "role": "恒生指数核心低估资产"},
    {"symbol": "sh510900", "step": 4, "group": "港股洼地（第4步）", "index_sym": "hkHSCEI", "role": "恒生中国企业指数"},
    {"symbol": "sh513690", "step": 4, "group": "港股洼地（第4步）", "index_sym": "hkHSI", "role": "港股红利高股息洼地"},
    {"symbol": "sh513180", "step": 4, "group": "港股洼地（第4步）", "index_sym": "hkHSTECH", "role": "恒生科技龙头（弹性较高）"},
]


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def analyze_market_regime() -> Dict[str, Any]:
    """综合实时点位、估值、股债差、年线与四大风向标，计算大霄大势温度计。"""
    settings = load_settings()
    repo_rate = float(settings.get("repo_loan_rate", 2.25))

    syms = [
        "sh000001", "sz399001", "sz399006", "sh000300", "sh000016", "sh000922",
        "hkHSI", "hkHSCEI", "hkHSTECH", "usDJI", "usIXIC", "usINX",
        "sh601857", "sh510300", "sh510050", "sh510880", "sh512890", "sh510500",
    ]
    quotes = fetch_tencent_quotes(syms, ttl=25.0)
    bond = fetch_china_10y_yield()
    fx = fetch_fx_rates()
    ssec_kline = fetch_kline("sh000001", count=260, ttl=300.0)
    etf300_kline = fetch_kline("sh510300", count=60, ttl=300.0)
    etf50_kline = fetch_kline("sh510050", count=60, ttl=300.0)
    etf500_kline = fetch_kline("sh510500", count=60, ttl=300.0)
    news = fetch_live_news(limit=10)

    ssec = quotes.get("sh000001") or {}
    hs300 = quotes.get("sh000300") or {}
    sz50 = quotes.get("sh000016") or {}
    div_idx = quotes.get("sh000922") or {}
    petro = quotes.get("sh601857") or {}
    hsi = quotes.get("hkHSI") or {}

    ssec_price = float(ssec.get("price") or 3000.0)
    pe_ssec = ssec.get("pe_ttm")
    pe_hs300 = hs300.get("pe_ttm") or 13.0
    pe_sz50 = sz50.get("pe_ttm")
    pe_div = div_idx.get("pe_ttm")
    bond_10y = float(bond.get("yield_10y") or 1.60)

    # 股债差 ERP = 股票盈利收益率(100/PE_HS300) - 10Y国债收益率
    earnings_yield = round(100.0 / pe_hs300, 2) if pe_hs300 and pe_hs300 > 0 else 7.5
    erp = round(earnings_yield - bond_10y, 2)

    # ── 计算大势温度（0=极致冰点需要勇气，50=合理均衡，100=狂热泡沫需要淡泊） ──
    # 1. 上证点位分（权重30%）
    if ssec_price <= 2700:
        pt_score = 18.0
    elif ssec_price <= 3000:
        pt_score = 18.0 + (ssec_price - 2700) / 300.0 * 16.0
    elif ssec_price <= 3500:
        pt_score = 34.0 + (ssec_price - 3000) / 500.0 * 18.0
    elif ssec_price <= 4000:
        pt_score = 52.0 + (ssec_price - 3500) / 500.0 * 18.0
    elif ssec_price <= 4800:
        pt_score = 70.0 + (ssec_price - 4000) / 800.0 * 18.0
    else:
        pt_score = _clamp(88.0 + (ssec_price - 4800) / 1300.0 * 12.0)

    # 2. 沪深300 PE 估值分（权重30%）
    pe_score = _clamp((pe_hs300 - 9.0) / 16.0 * 100.0)

    # 3. 股债差反转分（ERP越高越低估、温度越低）（权重25%）
    erp_score = _clamp(100.0 - (erp - 2.0) / 5.5 * 100.0)

    # 4. 上证52周位置与年线偏离（权重15%）
    pos_52w = ssec_kline.get("pos_52w")
    tech_score = float(pos_52w) if pos_52w is not None else 50.0

    temp = round(pt_score * 0.30 + pe_score * 0.30 + erp_score * 0.25 + tech_score * 0.15, 1)

    if temp < 28:
        regime_label = "冰点播种区"
        regime_color = "success"
        action_stance = "需要勇气：分批拥抱最低估核心蓝筹与宽基ETF"
        pos_range = "70% - 85%（限余钱）"
        book_quote = "“2635点、2689点等历史低位附近皆是非常需要投资者勇气的地方，底部播下好种子。”"
    elif temp < 45:
        regime_label = "低估舒适区"
        regime_color = "success"
        action_stance = "积极配置：余钱定投沪深300/红利ETF与高息蓝筹"
        pos_range = "60% - 75%（限余钱）"
        book_quote = "“3000点不需要勇气，3000点需要的是坚持；优质核心资产重心上移。”"
    elif temp < 62:
        regime_label = "合理均衡区"
        regime_color = "warning"
        action_stance = "稳健持有少交易：抓大放小，严选低PE高股息，不追题材"
        pos_range = "45% - 60%（限余钱）"
        book_quote = "“交易的最高境界是少交易。在合理区间更应精选好股，远离高估小新差。”"
    elif temp < 78:
        regime_label = "偏热警惕区"
        regime_color = "danger"
        action_stance = "逐步摘熟苹果：逢高分批兑现高估值标的，保留高股息底仓"
        pos_range = "25% - 45%（留足现金）"
        book_quote = "“在市场呈现高估值高风险态势下，苹果成熟期较长，可慢慢分批摘熟苹果。”"
    else:
        regime_label = "狂热泡沫区"
        regime_color = "danger"
        action_stance = "摘荔枝避险：果断收缩仓位，保持淡泊，绝不加杠杆追高"
        pos_range = "0% - 25%（货币/国债防御）"
        book_quote = "“6124点需淡泊！荔枝熟了必须马上要摘，否则就烂在树上了。”"

    # 四大风向标实时监测
    etf_vr_list = [
        ("沪深300ETF", etf300_kline.get("vol_ratio_1_20")),
        ("上证50ETF", etf50_kline.get("vol_ratio_1_20")),
        ("中证500ETF", etf500_kline.get("vol_ratio_1_20")),
    ]
    valid_vrs = [v for _, v in etf_vr_list if v is not None]
    max_etf_vr = max(valid_vrs) if valid_vrs else 1.0
    if max_etf_vr >= 1.5:
        etf_flow_status = "显著放量"
        etf_flow_desc = f"核心宽基ETF单日量比最高达 {max_etf_vr:.2f} 倍，疑似大资金/耐心资本介入"
    elif max_etf_vr >= 1.15:
        etf_flow_status = "温和放大"
        etf_flow_desc = f"宽基ETF量比 {max_etf_vr:.2f} 倍，资金交投活跃度提升"
    else:
        etf_flow_status = "常态运行"
        etf_flow_desc = f"核心宽基ETF量比 {max_etf_vr:.2f} 倍，暂未出现极端救市放量"

    petro_pe = petro.get("pe_ttm")
    petro_dv = petro.get("dividend_yield")
    petro_status = (
        "低估稳健" if (petro_pe and petro_pe <= 13 and (petro_dv or 0) >= 3.5)
        else ("合理偏暖" if (petro_pe and petro_pe <= 18) else "偏高警惕")
    )

    policy_hits = [n for n in news if any(k in (n["title"] + n["summary"]) for k in ["汇金", "社保", "回购", "增持", "分红", "央行", "降息", "国九条", "财政", "证监会", "ETF"])]

    windvanes = [
        {
            "name": "风向标① 上市公司增持回购",
            "status": f"政策快讯命中 {len(policy_hits)} 条" if policy_hits else "常规跟踪",
            "level": "positive" if policy_hits else "neutral",
            "detail": f"回购增持再贷款成本参考 {repo_rate:.2f}%，关注高股息且有回购增持套利空间的蓝筹。",
        },
        {
            "name": "风向标② 中国石油（601857）",
            "status": f"{petro_status}（¥{petro.get('price', '--')}）",
            "level": "positive" if petro_status == "低估稳健" else ("neutral" if petro_status == "合理偏暖" else "warning"),
            "detail": f"PE={petro_pe or '--'}，PB={petro.get('pb') or '--'}，股息率={petro_dv or '--'}%（对比当年48.6元极端泡沫）。",
        },
        {
            "name": "风向标③ 中央汇金 / 宽基ETF放量",
            "status": etf_flow_status,
            "level": "positive" if max_etf_vr >= 1.5 else "neutral",
            "detail": etf_flow_desc + "。",
        },
        {
            "name": "风向标④ 股债差 & 跨市场联动",
            "status": f"ERP {erp:.2f}%（{'高性价比' if erp >= 5.5 else ('均衡' if erp >= 4.0 else '股贵债便宜')}）",
            "level": "positive" if erp >= 5.0 else ("neutral" if erp >= 3.8 else "warning"),
            "detail": f"沪深300盈利收益率 {earnings_yield:.2f}% vs 10Y国债 {bond_10y:.2f}%；恒生指数 {hsi.get('price', '--')}（{hsi.get('change_pct', 0):+.2f}%）。",
        },
    ]

    # 顶部指数卡组
    def _pack(sym: str) -> Optional[Dict[str, Any]]:
        q = quotes.get(sym)
        return q

    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "temperature": temp,
        "regime_label": regime_label,
        "regime_color": regime_color,
        "action_stance": action_stance,
        "position_range": pos_range,
        "book_quote": book_quote,
        "metrics": {
            "ssec_price": ssec_price,
            "ssec_change_pct": ssec.get("change_pct", 0),
            "ssec_pe": pe_ssec,
            "hs300_pe": pe_hs300,
            "sz50_pe": pe_sz50,
            "dividend_pe": pe_div,
            "bond_10y": bond_10y,
            "bond_date": bond.get("date", ""),
            "bond_live": bond.get("live", False),
            "earnings_yield": earnings_yield,
            "erp": erp,
            "repo_loan_rate": repo_rate,
            "ssec_ma250": ssec_kline.get("ma250"),
            "ssec_above_ma250": ssec_kline.get("above_ma250"),
            "ssec_pos_52w": ssec_kline.get("pos_52w"),
            "ssec_bias_ma250": ssec_kline.get("bias_ma250"),
        },
        "indices": {
            "a_share": [x for x in [_pack("sh000001"), _pack("sz399001"), _pack("sh000300"), _pack("sh000016"), _pack("sh000922"), _pack("sz399006")] if x],
            "hk_share": [x for x in [_pack("hkHSI"), _pack("hkHSCEI"), _pack("hkHSTECH")] if x],
            "us_share": [x for x in [_pack("usDJI"), _pack("usIXIC"), _pack("usINX")] if x],
        },
        "windvanes": windvanes,
        "fx_rates": fx,
        "news": news,
        "policy_news": policy_hits[:5],
        "historical_bottoms": CORE_FRAMEWORK["historical_bottoms"],
        "historical_tops": CORE_FRAMEWORK["historical_tops"],
    }


def score_stock(
    quote: Dict[str, Any],
    kline: Optional[Dict[str, Any]] = None,
    bond_10y: float = 1.60,
    dividends: Optional[List[Dict[str, Any]]] = None,
    *,
    is_core_pool: bool = False,
    repo_rate: float = 2.25,
) -> Dict[str, Any]:
    """李大霄六维选股评分（总分100）+ 黑五类排雷。"""
    name = quote.get("name", "")
    price = float(quote.get("price") or 0)
    pe = quote.get("pe_ttm")
    pb = quote.get("pb")
    dv = quote.get("dividend_yield")
    cap = quote.get("total_cap_yi") or quote.get("float_cap_yi") or 0.0
    turnover = quote.get("turnover") or 0.0
    pos_52w = (kline or {}).get("pos_52w")
    above_ma250 = (kline or {}).get("above_ma250")
    bias_ma250 = (kline or {}).get("bias_ma250")

    # ── 1. 估值安全边际 (25分) ──
    val_score = 0.0
    if pe is None or pe <= 0:
        val_score = 3.0  # 亏损无PE
    elif pe <= 8:
        val_score = 18.0
    elif pe <= 13:
        val_score = 15.0
    elif pe <= 20:
        val_score = 11.0
    elif pe <= 30:
        val_score = 7.0
    elif pe <= 45:
        val_score = 3.0
    else:
        val_score = 0.0

    if pb is not None and pb > 0:
        if pb < 1.0:
            val_score += 7.0  # 破净加满
        elif pb <= 1.8:
            val_score += 5.0
        elif pb <= 3.0:
            val_score += 3.0
        elif pb <= 5.0:
            val_score += 1.0
    val_score = min(25.0, val_score)

    # ── 2. 高股息与套利空间 (25分) ──
    div_score = 0.0
    spread_bond = None
    spread_repo = None
    if dv is not None and dv > 0:
        spread_bond = round(dv - bond_10y, 2)
        spread_repo = round(dv - repo_rate, 2)
        if dv >= 5.0:
            div_score = 20.0
        elif dv >= 3.8:
            div_score = 17.0
        elif dv >= 2.8:
            div_score = 13.0
        elif dv >= 1.8:
            div_score = 8.0
        else:
            div_score = 4.0
        # 股息率高于 10Y 国债和回购再贷款成本2.25% 额外加分
        if spread_bond >= 2.0:
            div_score += 3.0
        elif spread_bond >= 1.0:
            div_score += 1.5
        if spread_repo >= 0.8:
            div_score += 2.0
    div_score = min(25.0, div_score)

    # ── 3. 蓝筹龙头规模 (15分) ──
    if cap >= 2000:
        cap_score = 15.0 if is_core_pool else 13.5
    elif cap >= 800:
        cap_score = 12.0
    elif cap >= 300:
        cap_score = 9.0
    elif cap >= 120:
        cap_score = 5.0
    else:
        cap_score = 2.0
    if is_core_pool:
        cap_score = min(15.0, cap_score + 1.5)

    # ── 4. 黑五类排雷 (15分) ──
    red_flags: List[str] = []
    if "ST" in name.upper() or "退" in name:
        red_flags.append("ST/退市风险（高估差股）")
    if pe is not None and pe < 0:
        red_flags.append(f"当前亏损（PE={pe}，警惕铁公鸡/退市）")
    if pe is not None and pe > 60:
        red_flags.append(f"市盈率过高（PE={pe} > 60，警惕伪成长/题材泡沫）")
    if pb is not None and pb > 8:
        red_flags.append(f"市净率过高（PB={pb} > 8，安全边际薄弱）")
    if cap > 0 and cap < 60:
        red_flags.append(f"市值偏小（{cap:.0f}亿元，属小盘易炒作区间）")
    if turnover >= 12:
        red_flags.append(f"换手率偏高（{turnover:.1f}%，警惕短期情绪博弈/抬轿子）")
    if pos_52w is not None and pos_52w >= 92 and (pe or 0) > 30:
        red_flags.append("52周高位叠加高估值，警惕摘荔枝急跌")

    risk_score = max(0.0, 15.0 - len(red_flags) * 5.0)
    if len(red_flags) == 0 and pe and pe > 0 and cap >= 200:
        risk_score = 15.0

    # ── 5. 位置与年线纪律 (10分) ──
    pos_score = 5.0
    if pos_52w is not None:
        if pos_52w <= 30:
            pos_score = 10.0  # 低位好种子
        elif pos_52w <= 55:
            pos_score = 8.0
        elif pos_52w <= 75:
            pos_score = 5.5
        elif pos_52w <= 88:
            pos_score = 3.5
        else:
            pos_score = 2.0
    if bias_ma250 is not None and bias_ma250 > 28:
        pos_score = max(1.0, pos_score - 2.0)

    # ── 6. 持续分红与耐心资本契合度 (10分) ──
    div_cnt = len(dividends) if dividends is not None else (3 if (dv and dv >= 2.5) else 0)
    patience_score = 0.0
    if div_cnt >= 4:
        patience_score = 6.0
    elif div_cnt >= 2:
        patience_score = 4.0
    elif dv and dv >= 2.0:
        patience_score = 4.0
    if (dv or 0) >= 3.0 and cap >= 500 and not red_flags:
        patience_score += 4.0
    elif cap >= 300 and not red_flags:
        patience_score += 2.0
    patience_score = min(10.0, patience_score)

    total = round(val_score + div_score + cap_score + risk_score + pos_score + patience_score, 1)

    if any("ST" in f or "亏损" in f for f in red_flags) or total < 40:
        verdict = "远离（黑五类警示）"
        light = "red"
    elif len(red_flags) >= 2 or (pe and pe > 50):
        verdict = "谨慎回避"
        light = "red"
    elif total >= 78:
        verdict = "核心低估高息好股"
        light = "green"
    elif total >= 65:
        verdict = "优质蓝筹可分批关注"
        light = "green"
    elif total >= 52:
        verdict = "合理偏中性（逢低看）"
        light = "yellow"
    else:
        verdict = "性价比偏低"
        light = "yellow"

    return {
        "total_score": total,
        "verdict": verdict,
        "light": light,
        "dimensions": [
            {"name": "估值安全边际", "score": round(val_score, 1), "max": 25},
            {"name": "高股息与套利", "score": round(div_score, 1), "max": 25},
            {"name": "蓝筹龙头地位", "score": round(cap_score, 1), "max": 15},
            {"name": "黑五类排雷", "score": round(risk_score, 1), "max": 15},
            {"name": "位置与年线纪律", "score": round(pos_score, 1), "max": 10},
            {"name": "耐心资本契合", "score": round(patience_score, 1), "max": 10},
        ],
        "red_flags": red_flags,
        "spread_vs_bond": spread_bond,
        "spread_vs_repo": spread_repo,
        "is_broken_net": bool(pb is not None and 0 < pb < 1.0),
    }


def screen_bluechips(
    sector: str = "",
    min_div: float = 0.0,
    only_undervalued: bool = False,
    limit: int = 40,
) -> Dict[str, Any]:
    """批量抓取 40 只核心蓝筹实时行情并按李大霄评分排序。"""
    settings = load_settings()
    repo_rate = float(settings.get("repo_loan_rate", 2.25))
    bond = fetch_china_10y_yield()
    bond_10y = float(bond.get("yield_10y") or 1.60)
    quotes = fetch_tencent_quotes([x["symbol"] for x in BLUECHIP_POOL], ttl=30.0)

    items: List[Dict[str, Any]] = []
    sectors: List[str] = []
    for meta in BLUECHIP_POOL:
        sym = meta["symbol"]
        if meta["sector"] not in sectors:
            sectors.append(meta["sector"])
        q = quotes.get(sym)
        if not q or q["price"] <= 0:
            continue
        sc = score_stock(q, kline=None, bond_10y=bond_10y, dividends=None, is_core_pool=True, repo_rate=repo_rate)
        row = {
            **q,
            "sector": meta["sector"],
            "pool_tag": meta["tag"],
            "score": sc["total_score"],
            "verdict": sc["verdict"],
            "light": sc["light"],
            "is_broken_net": sc["is_broken_net"],
            "spread_vs_bond": sc["spread_vs_bond"],
            "spread_vs_repo": sc["spread_vs_repo"],
            "red_flags": sc["red_flags"],
            "dimensions": sc["dimensions"],
        }
        items.append(row)

    # 筛选
    if sector and sector != "全部":
        items = [x for x in items if x["sector"] == sector]
    if min_div > 0:
        items = [x for x in items if (x.get("dividend_yield") or 0) >= min_div]
    if only_undervalued:
        items = [x for x in items if (x.get("pe_ttm") or 999) <= 15 and ((x.get("pb") or 999) <= 1.5 or (x.get("dividend_yield") or 0) >= 3.5)]

    items.sort(key=lambda x: (x["score"], x.get("dividend_yield") or 0), reverse=True)
    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bond_10y": bond_10y,
        "repo_rate": repo_rate,
        "sectors": ["全部"] + sectors,
        "total_count": len(items),
        "items": items[:limit],
    }


def screen_etfs(group_filter: str = "") -> Dict[str, Any]:
    """按散户六步骤精选 18 只 ETF，附实时行情、对应指数估值、52周位置与量比信号。"""
    syms = [x["symbol"] for x in ETF_POOL]
    idx_syms = list({x["index_sym"] for x in ETF_POOL if x.get("index_sym")})
    quotes = fetch_tencent_quotes(syms + idx_syms, ttl=30.0)

    items: List[Dict[str, Any]] = []
    groups: List[str] = []
    for meta in ETF_POOL:
        grp = meta["group"]
        if grp not in groups:
            groups.append(grp)
        if group_filter and group_filter != "全部" and grp != group_filter:
            continue
        sym = meta["symbol"]
        q = quotes.get(sym)
        if not q or q["price"] <= 0:
            continue
        kl = fetch_kline(sym, count=260, ttl=600.0)
        idx_q = quotes.get(meta["index_sym"]) if meta.get("index_sym") else None
        idx_pe = idx_q.get("pe_ttm") if idx_q else None
        pos = kl.get("pos_52w")
        vr = kl.get("vol_ratio_1_20")
        above_ma = kl.get("above_ma250")

        # ETF 综合评级
        if meta["step"] in (1, 2):
            rating = "防御配置 / 蓄水池"
            light = "yellow"
            tip = "非权益进攻标的，用于第1-2步练手及大顶/震荡期的资金防御。"
        else:
            sc = 60.0
            if pos is not None:
                if pos <= 30:
                    sc += 22
                elif pos <= 55:
                    sc += 12
                elif pos >= 85:
                    sc -= 15
            if idx_pe is not None and idx_pe > 0:
                if idx_pe <= 11:
                    sc += 15
                elif idx_pe <= 15:
                    sc += 8
                elif idx_pe >= 25:
                    sc -= 12
            if vr and vr >= 1.5:
                sc += 6  # 大资金放量关注
            if sc >= 80:
                rating = "低估播种 / 积极定投"
                light = "green"
            elif sc >= 65:
                rating = "分批定投 / 稳健持有"
                light = "green"
            elif sc >= 50:
                rating = "合理持有 / 勿追高"
                light = "yellow"
            else:
                rating = "偏热观望 / 适度止盈"
                light = "red"

            tip_parts = []
            if pos is not None:
                tip_parts.append(f"52周分位 {pos:.0f}%")
            if above_ma is True:
                tip_parts.append("站上年线")
            elif above_ma is False:
                tip_parts.append("位于年线下方")
            if vr and vr >= 1.5:
                tip_parts.append(f"放量{vr:.2f}倍（关注耐心资本）")
            tip = "；".join(tip_parts) if tip_parts else "结合余钱分批配置"

        items.append(
            {
                **q,
                "step": meta["step"],
                "group": grp,
                "role": meta["role"],
                "index_name": idx_q.get("name") if idx_q else "",
                "index_pe": idx_pe,
                "pos_52w": pos,
                "ma20": kl.get("ma20"),
                "ma250": kl.get("ma250"),
                "above_ma250": above_ma,
                "bias_ma250": kl.get("bias_ma250"),
                "vol_ratio": vr,
                "ret_20d": kl.get("ret_20d"),
                "rating": rating,
                "light": light,
                "tip": tip,
            }
        )

    return {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "groups": ["全部"] + groups,
        "total_count": len(items),
        "items": items,
    }


def resolve_security(query: str) -> Optional[Dict[str, str]]:
    """把用户输入的代码/简称/关键词解析为唯一证券 symbol。"""
    q = (query or "").strip()
    if not q:
        return None
    # 直接是 6 位代码或带市场前缀
    low = q.lower()
    if low.startswith(("sh", "sz", "bj", "hk", "us")) and len(q) >= 5:
        return {"symbol": normalize_symbol(q), "code": q[2:], "name": q}
    if q.isdigit() and len(q) in (5, 6):
        return {"symbol": normalize_symbol(q), "code": q, "name": q}

    # 先查内置池高频名称，零网络延迟
    alias_map = {
        "上证指数": "sh000001", "大盘": "sh000001", "沪深300": "sh000300",
        "沪深300etf": "sh510300", "510300": "sh510300",
        "上证50etf": "sh510050", "红利etf": "sh510880", "红利低波etf": "sh512890",
        "银行etf": "sh512800", "央企红利etf": "sh561580", "恒生etf": "sz159920",
        "恒生科技etf": "sh513180", "中石油": "sh601857", "中国石油": "sh601857",
        "工商银行": "sh601398", "工行": "sh601398", "建设银行": "sh601939",
        "农业银行": "sh601288", "中国银行": "sh601988", "招商银行": "sh600036",
        "茅台": "sh600519", "贵州茅台": "sh600519", "五粮液": "sz000858",
        "中国平安": "sh601318", "长江电力": "sh600900", "中国神华": "sh601088",
        "中国移动": "sh600941", "美的": "sz000333", "美的集团": "sz000333",
        "格力": "sz000651", "比亚迪": "sz002594", "宁德时代": "sz300750",
    }
    if low in alias_map:
        s = alias_map[low]
        return {"symbol": s, "code": s[2:], "name": q}

    # 在线联想搜索
    hits = search_securities(q, count=5)
    if hits:
        return {"symbol": hits[0]["symbol"], "code": hits[0]["code"], "name": hits[0]["name"]}
    return None


def generate_trade_guidance(
    symbol_or_query: str,
    user_cost: Optional[float] = None,
    user_shares: Optional[float] = None,
    user_step: int = 4,
) -> Dict[str, Any]:
    """生成任意个股或 ETF 的李大霄式深度诊股与具体买入/卖出计划。"""
    resolved = resolve_security(symbol_or_query)
    if not resolved:
        return {"ok": False, "error": f"未找到与「{symbol_or_query}」匹配的股票或 ETF，请输入正确代码或名称。"}

    sym = resolved["symbol"]
    quotes = fetch_tencent_quotes([sym], ttl=15.0)
    quote = quotes.get(sym)
    if not quote or quote["price"] <= 0:
        return {"ok": False, "error": f"暂时无法获取 {sym} 的实时行情，请稍后重试。"}

    kl = fetch_kline(sym, count=260, ttl=180.0)
    bond = fetch_china_10y_yield()
    bond_10y = float(bond.get("yield_10y") or 1.60)
    settings = load_settings()
    repo_rate = float(settings.get("repo_loan_rate", 2.25))

    is_etf = quote.get("is_etf", False) or is_etf_symbol(sym, quote.get("name", ""))
    is_core = any(x["symbol"] == sym for x in BLUECHIP_POOL) or any(x["symbol"] == sym for x in ETF_POOL)
    dividends = [] if (is_etf or is_index_symbol(sym)) else fetch_stock_dividends(quote["code"], limit=6)

    price = float(quote["price"])
    digits = 3 if is_etf else 2

    # 评分
    if is_etf:
        pos = kl.get("pos_52w")
        vr = kl.get("vol_ratio_1_20")
        etf_sc = 65.0
        if pos is not None:
            if pos <= 30:
                etf_sc += 22
            elif pos <= 55:
                etf_sc += 12
            elif pos >= 85:
                etf_sc -= 18
        if vr and vr >= 1.5:
            etf_sc += 5
        if is_core:
            etf_sc += 5
        etf_sc = _clamp(etf_sc)
        if etf_sc >= 78:
            verdict, light = "低估优质ETF，宜分批播种", "green"
        elif etf_sc >= 62:
            verdict, light = "适合余钱定投/稳健持有", "green"
        elif etf_sc >= 48:
            verdict, light = "位置中性，耐心持有勿追高", "yellow"
        else:
            verdict, light = "高位偏热，适度摘熟苹果", "red"

        scoring = {
            "total_score": round(etf_sc, 1),
            "verdict": verdict,
            "light": light,
            "dimensions": [
                {"name": "52周估值位置", "score": round(max(4.0, 25.0 - (pos or 50) * 0.2), 1), "max": 25},
                {"name": "分散与工具属性", "score": 22.0 if is_core else 17.0, "max": 25},
                {"name": "流动性与耐心资本", "score": 13.0 if (vr or 1) >= 1.2 else 10.0, "max": 15},
                {"name": "排雷安全性", "score": 15.0, "max": 15},
                {"name": "年线趋势纪律", "score": 8.0 if kl.get("above_ma250") else 6.0, "max": 10},
                {"name": "六步法适配度", "score": 10.0 if user_step >= 4 else 6.0, "max": 10},
            ],
            "red_flags": [],
            "spread_vs_bond": None,
            "spread_vs_repo": None,
            "is_broken_net": False,
        }
    else:
        scoring = score_stock(quote, kl, bond_10y, dividends, is_core_pool=is_core, repo_rate=repo_rate)

    # ── 计算参考锚点：MA20 / MA60 / MA250 / 52周高低 ──
    ma20 = kl.get("ma20") or price
    ma60 = kl.get("ma60") or price
    ma250 = kl.get("ma250") or price
    high_52w = kl.get("high_52w") or (price * 1.15)
    low_52w = kl.get("low_52w") or (price * 0.85)
    pos_52w = kl.get("pos_52w")
    pe = quote.get("pe_ttm")
    dv = quote.get("dividend_yield")
    red_flags = scoring["red_flags"]

    # ── 金字塔 3 档买入计划（越跌越买、倒金字塔控制成本） ──
    anchor_b1 = min(price, max(ma20 * 0.99, price * 0.97))
    anchor_b2 = min(anchor_b1 * 0.94, max(ma250 * 0.99, low_52w * 1.05))
    if anchor_b2 >= anchor_b1:
        anchor_b2 = anchor_b1 * 0.93
    anchor_b3 = min(anchor_b2 * 0.92, max(low_52w * 0.98, price * 0.82))

    # ── 摘熟苹果 3 档卖出/止盈计划 ──
    base_s = max(price, high_52w * 0.92)
    sell_1 = round(max(price * 1.12, base_s * 1.05), digits)
    sell_2 = round(max(price * 1.25, sell_1 * 1.12), digits)
    sell_3 = round(max(price * 1.42, sell_2 * 1.15), digits)

    # 若用户提供了成本，结合盈亏率给出动态动作判断
    pnl_pct = None
    pnl_amount = None
    if user_cost and user_cost > 0:
        pnl_pct = round((price / user_cost - 1.0) * 100.0, 2)
        if user_shares and user_shares > 0:
            pnl_amount = round((price - user_cost) * user_shares, 2)

    # 核心买卖动作决策
    if not is_etf and (any("ST" in f or "亏损" in f for f in red_flags) or len(red_flags) >= 2):
        action_code = "AVOID"
        action_label = "远离 / 逢高换股"
        action_summary = "触发李大霄「黑五类」警示，不建议新建仓；若已持有且基本面恶化，遵循“第一时间认错”原则，逢反弹减仓退出，切勿死扛退市风险。"
        buy_allowed = False
    elif (pos_52w is not None and pos_52w >= 90) and ((pe and pe > 35) or (pnl_pct is not None and pnl_pct >= 35)):
        action_code = "SELL_LYCHEE"
        action_label = "摘荔枝 / 果断降仓"
        action_summary = "股价处于52周极高位且估值/涨幅明显透支，符合“摘荔枝”警示——熟了必须尽快摘，锁定大部分利润，严禁追高抬轿子。"
        buy_allowed = False
    elif (pnl_pct is not None and pnl_pct >= 28) or ((pos_52w is not None and pos_52w >= 82) and (kl.get("bias_ma250") or 0) >= 22):
        action_code = "SELL_APPLE"
        action_label = "摘熟苹果 / 分批止盈"
        action_summary = "标的已进入估值或技术偏热区间（或已取得丰厚盈利），建议像摘熟苹果一样分3档慢慢兑现，落袋为安留一点给别人。"
        buy_allowed = False
    elif scoring["total_score"] >= 72 and (pos_52w is None or pos_52w <= 62):
        action_code = "BUY_BATCH"
        action_label = "分批播种 / 金字塔建仓"
        action_summary = "符合李大霄「余钱+低估+核心好股/宽基」标准，当前位置具备较高安全边际，可按金字塔3档分批低吸，买入后少交易、长期陪伴成长。"
        buy_allowed = True
    elif scoring["total_score"] >= 60 and (pos_52w is None or pos_52w <= 75):
        action_code = "HOLD_OR_DCA"
        action_label = "持有少交易 / 逢低定投"
        action_summary = "基本面与安全边际良好，若已有底仓建议继续“坐轿子”少折腾；未上车者可在回踩均线或分批档位时小额余钱定投。"
        buy_allowed = True
    else:
        action_code = "WAIT"
        action_label = "耐心观望 / 等待低位"
        action_summary = "当前性价比或位置不够理想，切忌追涨杀跌；建议列入自选观察池，等待回调至买入参考区后再考虑。"
        buy_allowed = False

    # 散户六步骤适配提醒
    step_warning = ""
    if not is_etf and user_step < 6:
        step_warning = f"您当前处于「散户六步骤」第 {user_step} 步，李大霄建议先在货币→债基→混合→指数ETF→股基逐级毕业后，再重仓个股（蓝筹股为第6步），切勿跳级。"
    elif is_etf and user_step < 4:
        step_warning = f"您当前处于第 {user_step} 步，指数ETF属于第4步，建议从极小比例余钱定投开始适应波动。"

    buy_plan = [
        {"tier": "第1档（试探底仓）", "price": round(anchor_b1, digits), "weight": "20%", "condition": "回踩近期均线企稳，余钱小仓试水"},
        {"tier": "第2档（核心播种）", "price": round(anchor_b2, digits), "weight": "30%", "condition": "靠近重要均线/年线支撑，恐慌分批加仓"},
        {"tier": "第3档（逆势重击）", "price": round(anchor_b3, digits), "weight": "50%", "condition": "极端情绪悲观错杀至52周低位附近，需要勇气"},
    ]
    sell_plan = [
        {"tier": "第1档（摘熟苹果①）", "price": sell_1, "weight": "减仓 30%", "condition": "突破阶段前高或股息率明显下滑时先锁定部分利润"},
        {"tier": "第2档（摘熟苹果②）", "price": sell_2, "weight": "减仓 30%", "condition": "估值回归偏高、市场看多舆论一边倒时再兑现"},
        {"tier": "第3档（摘荔枝警报）", "price": sell_3, "weight": "减仓/清仓 40%", "condition": "短期急涨泡沫化、天量不涨时果断离场留余量给别人"},
    ]

    stop_rules = [
        "【逻辑证伪止损】若公司连续亏损、取消分红沦为“铁公鸡”、财务造假或被ST警示，无论盈亏第一时间认错离场。",
        "【大势泡沫离场】若上证指数逼近历史高估大顶（如5178/6124等高PE区）、全市场全民狂热谈股，逐步切换至货币/国债。",
        f"【风控红线】单票余钱仓位建议不超过总余钱的 {'25%' if is_etf else '15%'}，绝不使用融资融券与借贷资金。",
    ]

    # 结合原著检索相关依据
    query_kw = "ETF 宽基 耐心资本 定投" if is_etf else f"蓝筹 高股息 摘熟苹果 {quote.get('name', '')}"
    kb_refs = get_kb().search(query_kw, top_k=2)

    # 实时个股相关新闻
    news = search_web_news(quote.get("name", sym), limit=5)

    return {
        "ok": True,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "quote": quote,
        "kline": kl,
        "bond_10y": bond_10y,
        "dividends": dividends,
        "scoring": scoring,
        "action": {
            "code": action_code,
            "label": action_label,
            "summary": action_summary,
            "buy_allowed": buy_allowed,
        },
        "user_position": {
            "cost": user_cost,
            "shares": user_shares,
            "pnl_pct": pnl_pct,
            "pnl_amount": pnl_amount,
        },
        "step_warning": step_warning,
        "buy_plan": buy_plan,
        "sell_plan": sell_plan,
        "stop_rules": stop_rules,
        "book_refs": [{"chapter": r["chapter"], "text": r["text"][:220]} for r in kb_refs],
        "news": news,
    }
