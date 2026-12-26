# -*- coding: utf-8 -*-
"""《李大霄投资战略（第三版）》全文知识库、BM25 检索引擎与增量学习管理。"""
from __future__ import annotations

import json
import math
import re
import threading
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.etree import ElementTree as ET

from ..config import (
    BOOK_DOCX_PATH,
    BOOK_TXT_PATH,
    CUSTOM_DOCS_FILE,
    KNOWLEDGE_INDEX_FILE,
)

# ─── 内置：李大霄核心思想图谱（精炼自《李大霄投资战略（第三版）》） ─────────────────────
CORE_FRAMEWORK: Dict[str, Any] = {
    "title": "李大霄投资战略（第三版）核心思想图谱",
    "book_info": "经济日报出版社，2025年1月第3版（ISBN 978-7-5196-1387-7）",
    "motto": "做好人，买好股，得好报！余钱投资、理性投资、价值投资。",
    "three_principles": [
        {
            "name": "余钱投资",
            "desc": "只能使用扣除生活必需后的闲钱：一是30年至50年没有使用安排，二是能承受投资过程中出现的净值波动；绝不辞职炒股、绝不借钱、远离杠杆与衍生品。",
        },
        {
            "name": "理性投资",
            "desc": "克服贪婪与恐惧，警惕“舆论一边倒”，承受不被认同的孤独；牛市更危险，需要淡泊；底部需要勇气；交易的最高境界是少交易。",
        },
        {
            "name": "价值投资",
            "desc": "与优质上市公司共同创造财富（“坐轿子”而非“抬轿子”），在低估值时播下好种子，高估值时摘“熟苹果”；拥抱核心蓝筹龙头，远离高估五类。",
        },
    ],
    "six_steps": [
        {"step": 1, "name": "货币型基金", "risk": "极低", "desc": "流动性管理与现金蓄水池，切勿急钱入市。"},
        {"step": 2, "name": "债券型基金", "risk": "低", "desc": "学习利率与股债跷跷板，警惕极端重债轻股错配。"},
        {"step": 3, "name": "混合型基金", "risk": "中低", "desc": "适应权益资产净值波动，训练持有耐心。"},
        {"step": 4, "name": "指数型基金（ETF）", "risk": "中", "desc": "借道沪深300/上证50/A50/红利/恒生等宽基与高息ETF分散风险。"},
        {"step": 5, "name": "股票型基金", "risk": "中高", "desc": "进阶主动权益配置，学会辨别长期价值基金经理。"},
        {"step": 6, "name": "蓝筹股", "risk": "中-中高", "desc": "毕业后才可进入股票第一阶段，先选全球/全国最优质低估龙头。"},
    ],
    "fifteen_conditions": [
        "1. 是坚定的价值投资者（价值派与趋势派如少林武当，难以混用）",
        "2. 具备一定年龄与人生阅历（芒格观点：40岁以上更易懂价值投资）",
        "3. 有金融学识，了解各种门派",
        "4. 具备分辨是非黑白、识别好人与坏人的能力",
        "5. 做好充分心理准备与波动承受力",
        "6. 坚决远离杠杆，绝不融资炒股、不做衍生品",
        "7. 只用余钱投资，并征得家庭整体支持",
        "8. 具备独立思考能力，承受不被认同的孤独",
        "9. 保持耐心，熬得住折腾，学会“少交易”",
        "10. 克服贪念，在狂热时保持淡泊",
        "11. 在国家需要与市场极度悲观时保持勇气",
        "12. 持续学习，胸怀世界，跟踪跨市场信号",
        "13. 拥有正确的世界观，以国家利益为重",
        "14. 常怀感恩之心",
        "15. 做好人，买好股（只买创造财富、重视回报的好公司）",
    ],
    "four_windvanes": [
        {"name": "上市公司增持与回购", "signal": "产业资本大量增持回购往往预示低位；大股东高位密集减持则是顶部警示。"},
        {"name": "中国石油（601857）", "signal": "上市48.6元代表极致泡沫警示；1664点等低位增持稳定军心，观察其估值与股息锚。"},
        {"name": "中央汇金公司（耐心资本）", "signal": "“金融国资委”增持国有大行及宽基ETF放量，是底部与内在稳定性的强信号。"},
        {"name": "社保基金", "signal": "股市“超级风向标”，买的是低位区域而非时点；悄然退出时则警惕大顶。"},
    ],
    "historical_bottoms": [
        {"point": 325, "label": "1994年历史大底"},
        {"point": 998, "label": "2005年历史大底（股改启动）"},
        {"point": 1664, "label": "2008年历史大底（次贷危机）"},
        {"point": 1849, "label": "2013年历史大底"},
        {"point": 2440, "label": "2019年历史大底"},
        {"point": 2635, "label": "2024年2月大底"},
        {"point": 2689, "label": "2024年9月大底（924行情起点）"},
    ],
    "historical_tops": [
        {"point": 1558, "label": "1993年历史大顶"},
        {"point": 2245, "label": "2001年大顶（摘荔枝）"},
        {"point": 3731, "label": "2021年阶段大顶"},
        {"point": 5178, "label": "2015年杠杆大顶"},
        {"point": 6124, "label": "2007年地球顶（摘熟苹果）"},
    ],
    "black_five": [
        "高估的小盘股（缺乏护城河，筹码炒作）",
        "高估的新股/次新股（上市溢价高、解禁压力大）",
        "高估的差股（亏损、不分红“铁公鸡”、ST/退市风险）",
        "高估的题材股（讲故事、情绪博弈、收割散户）",
        "高估的伪成长股（高PE高PB透支未来、业绩证伪）",
    ],
    "sell_metaphors": [
        {"name": "摘熟苹果", "desc": "估值明显偏高、牛市逐步形成泡沫时，成熟期较长，可分批慢慢收获锁定盈利。"},
        {"name": "摘荔枝", "desc": "极致泡沫或短期暴涨透支时，荔枝熟了必须马上摘，否则很快烂在树上（果断降仓防急跌）。"},
        {"name": "第一时间认错", "desc": "若买入后发现基本面逻辑彻底证伪或选错差股，必须铁纪认错止损，不死扛退市股。"},
    ],
}

_STOP_BIGRAMS = {
    "我们", "你们", "他们", "这个", "那个", "什么", "怎么", "可以", "不是", "就是",
    "因为", "所以", "但是", "如果", "没有", "已经", "时候", "一个", "一些", "这种",
    "那样", "还是", "进行", "成为", "自己", "大家", "非常", "比较", "其实", "可能",
    "应该", "需要", "很多", "重要", "情况", "问题", "方面", "这样", "对于", "以及",
    "不过", "虽然", "而且", "并且", "然后", "或者", "只是", "认为", "觉得", "说明",
    "投资", "市场", "股票", "股市", "李大", "大霄", "战略", "第三", "三版", "部分",
}

_DOMAIN_KEYWORDS = [
    "余钱投资", "理性投资", "价值投资", "黑五类", "高估五类", "蓝筹股", "核心资产",
    "高股息", "高息牛", "股息率", "股债差", "重债轻股", "耐心资本", "红利指数",
    "上证50", "沪深300", "A50", "ETF", "宽基", "社保基金", "汇金公司", "中石油",
    "恒生指数", "港股", "H股", "B股", "3000点", "地平线", "婴儿底", "地球顶",
    "摘熟苹果", "摘荔枝", "熟苹果", "少交易", "杠杆", "融冰之旅", "回购", "增持",
    "分红", "铁公鸡", "退市", "量化", "程序化", "国九条", "破净", "市盈率", "市净率",
    "PE", "PB", "风向标", "坐轿子", "抬轿子", "追涨杀跌", "舆论一边倒", "孤独",
    "货币型基金", "债券型基金", "混合型基金", "指数型基金", "股票型基金", "墨菲定律",
    "汇率", "人民币", "港币", "美联储", "降息", "CPI", "PMI", "外资", "空翻多",
    "互换便利", "再贷款", "套利", "认错", "勇气", "淡泊", "坚持", "牛市", "熊市",
    "1664", "2440", "2635", "2689", "6124", "5178", "998", "1849", "2245", "3731",
    "巴菲特", "芒格", "李嘉诚", "估值", "基本面", "安全边际", "长期资金", "慢牛",
]

_KNOWN_SECTIONS = [
    "自序（第三版）", "导读（第三版）", "序（第二版）", "后记",
    "投资品种的选择与风险偏好", "做投资决策首先要“不差钱”", "要投资不要投机",
    "“坐轿子”还是“抬轿子”", "财富是如何转移的？", "交易的最高境界：少交易",
    "市场的博弈：比体力，比智力", "股市赚钱的概率：你必须考全班前5名",
    "股票市场的生命周期", "我心中的巴菲特：价值投资的典范", "“超人”李嘉诚：稳健中求发展",
    "股市的四大风向标", "把眼光更多地放在其他市场", "政策动向需要引起高度关注",
    "估值水平偏高预示摘“熟苹果”", "碰到重大历史事件：要有提前量", "谈谈 B 股", "谈谈B股",
    "讲与听", "3000点需要坚持", "警惕“舆论一边倒”", "要承受住不被认同的孤独",
    "在股市里投资要经得住折腾", "股票市场的墨菲定律", "追涨杀跌", "淡泊和勇气",
    "乐观者才能在股市中胜出", "坚持是一件非常艰难的事情", "把钱交给对社会有正面作用的公司",
    "谈谈投资方法与社会效率", "怎样正确选择和理解股票评论", "赌经济还是赌政策？",
    "关于我——风格和追求", "天很冷，但不会永远", "牛市和熊市的回忆",
    "在股票低迷时家庭支持尤为重要", "恐惧踏空还是恐惧套牢？", "一家之言", "抓大放小",
    "股市低迷时不要失去信心", "用血汗钱别做股指期货",
    "A股长期估值顶部已经形成", "A股市场稳定的基础", "A 股逐渐步入长期投资起点",
    "五大理由促1849点成为历史重要底部", "五大逻辑支撑“地球顶”的判断",
    "“婴儿底”已经成立五理由", "2440点有望成中国股市第五个历史大底",
    "万亿巨量22天却不涨风险凸显", "美股百年第四个历史高位或已出现",
    "新股破发预示市场转弱", "价值投资者要异常珍惜3000点之下的美好时光",
    "中国最优质核心资产率先进入牛市十大原因", "中国股市最优质核心资产重心上移",
    "中国股市大蓝等级重心上行是有基础的", "加强对散户的投资者教育", "稳定市场刻不容缓",
    "股债配置比例纠偏或已开始", "中国股市长远健康发展的九个建议", "A 股迎来好兆头",
    "最小散户的声音值得高度重视！", "恶意做空者要小心了", "中国股市罕见7连阳",
    "九个重要变化预示中国股市将步入全新发展阶段", "以“投资者为本”，中国股市才有希望",
    "继续保持一二级市场平衡", "中国股市优质资产融冰之旅或启程",
    "收复3000点，价值回归刚刚开始", "谈谈“火场论”", "供求关系出现逆转",
    "重视回报投资者是重大进步！", "中国股市首提增强资本市场内在稳定性",
    "对“铁公鸡”进行制约是重大进步！", "我国股债差已经到达高位区",
    "货基涨停预示债市或已出现泡沫", "从债基限购谈起", "利好组合拳起化学反应",
    "外资又抄走中国股市大底", "再谈外资空翻多", "市场大跌是强势调整并非暴跌开始",
    "长期资金入市才是大道", "八大利好支撑市场稳定", "在美推介A股是利好",
    "新“国九条”出台是重大利好", "一季度宏观数据超预期", "采取先救港股策略非常正确！",
    "港股迈入牛市鼓舞A 股", "中国股市突破年线", "中概股或打响“大国牛”第一颗信号弹",
    "A股“五一”节后或分化", "五大原因促使中国股市创年内新高", "耐心资本来了！",
    "中国股市大步流星迈进技术性牛市", "极端重债轻股现象有望逆转",
    "4月 CPI超预期改善", "4月CPI超预期改善", "中国首轮“高息牛”或已到来",
    "A 股顶住 IPO 压力表现得异常顽强", "全球主要股指中其实A股最真实",
    "“地平线”保卫战再度打响", "规范程序化交易要加大实施力度",
    "在“地平线”重新起飞或不再是奢望", "再谈保护投资者利益",
    "资金流入ETF曙光或出现", "中国核心资产牛市或已到来",
]


def _read_docx_text(path: Path) -> str:
    """用标准库解析 docx 文本，无需额外依赖 python-docx。"""
    paragraphs: List[str] = []
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


def _clean_line(line: str) -> str:
    s = line.replace("<w:t>", "").replace("</w:t>", "").strip()
    if not s:
        return ""
    # 过滤孤立页码、OCR噪音页眉
    if re.fullmatch(r"\d{1,4}", s):
        return ""
    if s in {"李大霄投资战略（第三版）", "第一部分", "第二部分", "第三部分", "第四部分", "第五部分"}:
        return ""
    if re.fullmatch(r"第[一二三四五]部分\s*[\u4e00-\u9fa5，、！？——]{1,18}", s):
        return ""
    return s


def _extract_tokens(text: str) -> List[str]:
    """中文 bigram + 英文/数字词 + 领域关键词加权切分。"""
    tokens: List[str] = []
    lower = text.lower()
    # 领域词双倍权重
    for kw in _DOMAIN_KEYWORDS:
        kw_l = kw.lower()
        if kw_l in lower:
            tokens.append(f"__kw_{kw_l}")
            tokens.append(f"__kw_{kw_l}")
    # 英文/数字词
    for m in re.findall(r"[a-z0-9]{2,}", lower):
        tokens.append(m)
    # 中文连续段 -> 2-gram
    for seg in re.findall(r"[\u4e00-\u9fa5]+", text):
        if len(seg) == 1:
            tokens.append(seg)
        else:
            for i in range(len(seg) - 1):
                bg = seg[i : i + 2]
                if bg not in _STOP_BIGRAMS:
                    tokens.append(bg)
    return tokens


def _parse_book_chunks(raw_text: str, source_name: str = "《李大霄投资战略（第三版）》") -> List[Dict[str, Any]]:
    lines = raw_text.splitlines()
    # 跳过封面与目录（从“自序（第三版）”或正文开始）
    start_idx = 0
    for i, line in enumerate(lines):
        if "自序（第三版）" in line:
            start_idx = i
            break

    section_set = {re.sub(r"\s+", "", s): s for s in _KNOWN_SECTIONS}
    current_chapter = "自序（第三版）"
    current_part = "序言与导读"
    buf: List[str] = []
    chunks: List[Dict[str, Any]] = []
    in_toc = False

    def flush() -> None:
        text = "\n".join(buf).strip()
        buf.clear()
        if len(text) < 40:
            return
        # 按 600 字左右滑动切块，保证检索粒度清晰且上下文连贯
        target = 620
        overlap = 80
        if len(text) <= target + 120:
            chunks.append(
                {
                    "id": f"book-{len(chunks) + 1}",
                    "source": source_name,
                    "part": current_part,
                    "chapter": current_chapter,
                    "text": text,
                    "kind": "book",
                }
            )
            return
        pos = 0
        while pos < len(text):
            end = min(len(text), pos + target)
            if end < len(text):
                # 优先在句号/换行处断开
                cut = max(text.rfind("。", pos, end), text.rfind("\n", pos, end))
                if cut > pos + 200:
                    end = cut + 1
            piece = text[pos:end].strip()
            if len(piece) >= 60:
                chunks.append(
                    {
                        "id": f"book-{len(chunks) + 1}",
                        "source": source_name,
                        "part": current_part,
                        "chapter": current_chapter,
                        "text": piece,
                        "kind": "book",
                    }
                )
            if end >= len(text):
                break
            pos = max(pos + 1, end - overlap)

    for raw in lines[start_idx:]:
        if raw.strip() == "目录" or raw.strip() == "CONTENTS":
            flush()
            in_toc = True
            continue
        if in_toc:
            if "投资品种的选择与风险偏好" in raw and "/" not in raw and "<w:t>" not in raw:
                in_toc = False
                current_part = "第一部分 有的人冲动，有的人沉稳"
                current_chapter = "投资品种的选择与风险偏好"
                continue
            continue

        # 识别五大部分
        s_raw = raw.strip()
        if s_raw in {"第一部分", "第二部分", "第三部分", "第四部分", "第五部分"}:
            flush()
            part_map = {
                "第一部分": "第一部分 有的人冲动，有的人沉稳",
                "第二部分": "第二部分 判断大势的风向标",
                "第三部分": "第三部分 有时需淡泊，有时需勇气",
                "第四部分": "第四部分 股市杂谈",
                "第五部分": "第五部分 我眼中的大势（2007—2024）",
            }
            current_part = part_map[s_raw]
            continue

        if "[ Gener al I nf or nat i on]" in raw:
            break

        cleaned = _clean_line(raw)
        if not cleaned:
            continue

        compact = re.sub(r"\s+", "", cleaned)
        if len(cleaned) <= 28 and compact in section_set:
            flush()
            current_chapter = section_set[compact].replace(" ", "")
            continue
        # 避免把页眉当作正文（如 "第五部分我眼中的大势（2007—2024）"）
        if compact.startswith(("第一部分", "第二部分", "第三部分", "第四部分", "第五部分")) and len(compact) <= 26:
            continue
        buf.append(cleaned)

    flush()
    return chunks


class KnowledgeBase:
    """支持持久化、快速 BM25 检索与动态增量学习的知识库。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.chunks: List[Dict[str, Any]] = []
        self._doc_freqs: List[Counter] = []
        self._doc_lens: List[int] = []
        self._idf: Dict[str, float] = {}
        self._avgdl: float = 1.0
        self._load_or_build()

    def _load_or_build(self) -> None:
        loaded_book = False
        if KNOWLEDGE_INDEX_FILE.exists():
            try:
                data = json.loads(KNOWLEDGE_INDEX_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("chunks"), list) and len(data["chunks"]) > 50:
                    self.chunks = data["chunks"]
                    loaded_book = True
            except Exception:
                loaded_book = False

        if not loaded_book:
            raw = ""
            if BOOK_TXT_PATH.exists():
                raw = BOOK_TXT_PATH.read_text(encoding="utf-8", errors="ignore")
            elif BOOK_DOCX_PATH.exists():
                raw = _read_docx_text(BOOK_DOCX_PATH)
            self.chunks = _parse_book_chunks(raw) if raw else []
            self._merge_custom_docs_into_chunks()
            self._save_index()

        self._rebuild_bm25()

    def _load_custom_docs(self) -> List[Dict[str, Any]]:
        if not CUSTOM_DOCS_FILE.exists():
            return []
        try:
            items = json.loads(CUSTOM_DOCS_FILE.read_text(encoding="utf-8"))
            return items if isinstance(items, list) else []
        except Exception:
            return []

    def _save_custom_docs(self, docs: List[Dict[str, Any]]) -> None:
        CUSTOM_DOCS_FILE.write_text(json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8")

    def _merge_custom_docs_into_chunks(self) -> None:
        existing_ids = {c.get("id") for c in self.chunks}
        for doc in self._load_custom_docs():
            if doc.get("id") not in existing_ids:
                self.chunks.append(doc)

    def _save_index(self) -> None:
        payload = {
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "chunk_count": len(self.chunks),
            "chunks": self.chunks,
        }
        KNOWLEDGE_INDEX_FILE.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def _rebuild_bm25(self) -> None:
        doc_freqs: List[Counter] = []
        doc_lens: List[int] = []
        df: Counter = Counter()

        for ch in self.chunks:
            combined = f"{ch.get('chapter', '')} {ch.get('chapter', '')} {ch.get('text', '')}"
            toks = _extract_tokens(combined)
            tf = Counter(toks)
            doc_freqs.append(tf)
            doc_lens.append(len(toks))
            for tok in tf.keys():
                df[tok] += 1

        n = len(self.chunks) or 1
        avgdl = (sum(doc_lens) / n) if doc_lens else 1.0
        idf: Dict[str, float] = {}
        for tok, freq in df.items():
            idf[tok] = math.log(1.0 + (n - freq + 0.5) / (freq + 0.5))

        self._doc_freqs = doc_freqs
        self._doc_lens = doc_lens
        self._idf = idf
        self._avgdl = max(1.0, avgdl)

    def search(self, query: str, top_k: int = 5, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        """BM25 检索最相关的原著/扩展资料段落。"""
        q = (query or "").strip()
        if not q or not self.chunks:
            return []
        q_tokens = _extract_tokens(q)
        if not q_tokens:
            return []
        q_set = Counter(q_tokens)
        k1, b = 1.5, 0.75
        scores: List[tuple[float, int]] = []

        with self._lock:
            for idx, ch in enumerate(self.chunks):
                if kind and ch.get("kind") != kind:
                    continue
                tf = self._doc_freqs[idx]
                dl = self._doc_lens[idx]
                score = 0.0
                for tok, q_cnt in q_set.items():
                    f = tf.get(tok, 0)
                    if f == 0:
                        continue
                    idf = self._idf.get(tok, 0.0)
                    denom = f + k1 * (1.0 - b + b * dl / self._avgdl)
                    score += idf * (f * (k1 + 1.0) / denom) * (1.0 + 0.15 * min(q_cnt - 1, 2))
                # 章节标题精准命中加分
                chap = ch.get("chapter", "")
                if q in chap:
                    score += 4.0
                if score > 0:
                    scores.append((score, idx))

        scores.sort(key=lambda x: x[0], reverse=True)
        results: List[Dict[str, Any]] = []
        for score, idx in scores[:top_k]:
            ch = self.chunks[idx]
            results.append(
                {
                    "id": ch.get("id"),
                    "source": ch.get("source", ""),
                    "part": ch.get("part", ""),
                    "chapter": ch.get("chapter", ""),
                    "text": ch.get("text", ""),
                    "kind": ch.get("kind", "book"),
                    "date": ch.get("date", ""),
                    "url": ch.get("url", ""),
                    "score": round(score, 2),
                }
            )
        return results

    def add_document(
        self,
        title: str,
        content: str,
        *,
        source: str = "用户导入资料",
        kind: str = "custom",
        url: str = "",
        date: str = "",
    ) -> int:
        """增量添加文档并实时重建检索索引，返回新增段落数。"""
        text = (content or "").strip()
        if len(text) < 20:
            return 0
        custom_docs = self._load_custom_docs()
        now_str = date or datetime.now().strftime("%Y-%m-%d %H:%M")
        # 去重（相同标题+前80字）
        sig = f"{title[:30]}::{text[:80]}"
        existing_sigs = {f"{d.get('chapter', '')[:30]}::{d.get('text', '')[:80]}" for d in custom_docs}
        if sig in existing_sigs:
            return 0

        pieces: List[str] = []
        target = 620
        if len(text) <= target + 120:
            pieces.append(text)
        else:
            pos = 0
            while pos < len(text):
                end = min(len(text), pos + target)
                if end < len(text):
                    cut = max(text.rfind("。", pos, end), text.rfind("\n", pos, end))
                    if cut > pos + 200:
                        end = cut + 1
                piece = text[pos:end].strip()
                if len(piece) >= 25:
                    pieces.append(piece)
                if end >= len(text):
                    break
                pos = max(pos + 1, end - 60)

        new_entries: List[Dict[str, Any]] = []
        stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        for i, p in enumerate(pieces, 1):
            new_entries.append(
                {
                    "id": f"{kind}-{stamp}-{i}",
                    "source": source,
                    "part": "实时学习 / 扩展资料" if kind == "web" else "用户导入资料",
                    "chapter": title.strip() or source,
                    "text": p,
                    "kind": kind,
                    "date": now_str,
                    "url": url,
                }
            )

        with self._lock:
            custom_docs.extend(new_entries)
            self._save_custom_docs(custom_docs)
            self.chunks.extend(new_entries)
            self._save_index()
            self._rebuild_bm25()
        return len(new_entries)

    def import_file(self, filename: str, raw_bytes: bytes) -> Dict[str, Any]:
        """导入用户上传的 .txt / .md / .docx 文件。"""
        ext = Path(filename).suffix.lower()
        title = Path(filename).stem
        text = ""
        if ext in {".txt", ".md"}:
            for enc in ("utf-8", "gb18030", "gbk"):
                try:
                    text = raw_bytes.decode(enc)
                    break
                except Exception:
                    continue
        elif ext == ".docx":
            from io import BytesIO

            paragraphs: List[str] = []
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            with zipfile.ZipFile(BytesIO(raw_bytes), "r") as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            for p in root.findall(".//w:p", ns):
                ts = [t.text for t in p.findall(".//w:t", ns) if t.text]
                line = "".join(ts).strip()
                if line:
                    paragraphs.append(line)
            text = "\n".join(paragraphs)
        else:
            return {"ok": False, "error": "仅支持 .txt、.md、.docx 格式文件"}

        if not text.strip():
            return {"ok": False, "error": "文件内容为空或无法解析"}

        added = self.add_document(title=title, content=text, source=f"上传资料：{filename}", kind="custom")
        return {"ok": True, "filename": filename, "added_chunks": added, "total_chunks": len(self.chunks)}

    def stats(self) -> Dict[str, Any]:
        by_kind = Counter(c.get("kind", "book") for c in self.chunks)
        chapters = list(dict.fromkeys(c.get("chapter", "") for c in self.chunks if c.get("kind") == "book"))
        recent_custom = [
            {
                "id": c.get("id"),
                "chapter": c.get("chapter"),
                "source": c.get("source"),
                "kind": c.get("kind"),
                "date": c.get("date", ""),
                "url": c.get("url", ""),
                "preview": (c.get("text", "")[:120] + "...") if len(c.get("text", "")) > 120 else c.get("text", ""),
            }
            for c in reversed(self.chunks)
            if c.get("kind") != "book"
        ][:20]
        return {
            "total_chunks": len(self.chunks),
            "book_chunks": by_kind.get("book", 0),
            "web_chunks": by_kind.get("web", 0),
            "custom_chunks": by_kind.get("custom", 0),
            "chapter_count": len(chapters),
            "chapters": chapters,
            "framework": CORE_FRAMEWORK,
            "recent_learned": recent_custom,
        }


# 全局单例
_KB_INSTANCE: Optional[KnowledgeBase] = None
_KB_LOCK = threading.Lock()


def get_kb() -> KnowledgeBase:
    global _KB_INSTANCE
    with _KB_LOCK:
        if _KB_INSTANCE is None:
            _KB_INSTANCE = KnowledgeBase()
        return _KB_INSTANCE
