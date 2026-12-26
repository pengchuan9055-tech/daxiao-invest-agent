# 大霄智投 · 价值投资实时智能体

基于《李大霄投资战略（第三版）》核心思想构建的本地智能体软件（**桌面窗口 + Web 浏览器双模式**），支持实时联网获取 A股 / 港股 / 美股行情、10年期国债收益率、股债差（ERP）、前复权日 K 线、上市公司分红与公告、7×24 财经快讯与关键词新闻，辅助选股、筛选 ETF 与制定分批买卖纪律。

> ⚠️ **重要免责声明与版权提示**
> - **非投资建议**：本软件仅为个人学习与数据分析工具，**不构成任何证券买卖建议或收益承诺**；市场有风险，投资需谨慎，盈亏自负。完整条款请阅读 **[DISCLAIMER.md](./DISCLAIMER.md)**。
> - **非官方关联 & 版权声明**：本项目与李大霄先生本人、英大证券及出版社无任何官方授权或背书关系；本仓库**不包含**受版权保护的原著电子书全文、扫描图片或任何个人密钥/持仓数据。
> - 请始终坚持：**余钱投资、理性投资、价值投资，远离杠杆与衍生品**。

---

## ✨ 七大核心功能模块

| 模块 | 说明 |
|---|---|
| **智囊对话（双引擎智能体）** | 内置零配置实时量化引擎开箱即用；也可接入 DeepSeek / 通义千问 / 智谱 / Kimi / OpenAI / Gemini / Ollama 本地模型，支持多步 Function Calling 工具调用，自动展示调用轨迹与知识库出处。 |
| **大势风向标** | SVG 半圆大势温度计、上证历史大底 / 3000地平线 / 大顶坐标轴、10Y国债股债差（ERP）、四大风向标监测（增持回购政策、中石油锚、宽基ETF放量比、股债差与港股联动）、跨市场汇率与实时快讯。 |
| **好股优选（40只核心蓝筹池）** | 六维量化评分（估值安全边际 25 + 高股息与套利空间 25 + 龙头地位 15 + 黑五类排雷 15 + 位置年线 10 + 耐心资本契合 10），支持按行业、股息率、低PE/破净筛选。 |
| **ETF 指南（散户六步骤）** | 按“货币 → 债基 → 混合 → **指数ETF** → 股基 → 蓝筹股”分组监控 18 只货币/债券/宽基/红利/央企/港股 ETF，实时显示对应指数 PE、52周分位与放量比。 |
| **诊股与买卖指导** | 支持全市场 A股 / ETF / 港股代码、简称与拼音联想搜索；原生 SVG 绘制前复权日 K 线 + MA20/MA60/MA250 年线图；输出黑五类排雷、**金字塔 3 档买入价位**、**摘熟苹果 3 档卖出价位**与认错止损条件。 |
| **持仓体检** | 维护余钱预算与散户六步骤自测档案（远离杠杆、家庭支持确认），录入持仓后实时核算浮盈亏、单票仓位预警与逐只体检建议。 |
| **知识库与模型设置** | 支持 BM25 中文检索、上传 `.txt / .md / .docx` 增量学习、一键联网抓取最新财经观点写入本地知识库，以及可视化配置与测试大模型 API。 |

---

## 🌐 实时联网数据源（零付费 Key）

- **行情 / K线 / 代码联想**：腾讯财经 `qt.gtimg.cn`、`web.ifzq.gtimg.cn`、`smartbox.gtimg.cn`
- **国债收益率 / 分红 / 公告**：东方财富 `datacenter-web.eastmoney.com`、`np-anotice-stock.eastmoney.com`
- **7×24 快讯 / 汇率**：新浪财经 `zhibo.sina.com.cn`、`hq.sinajs.cn`
- **关键词资讯检索**：360 资讯 `news.so.com`（自动兜底新浪快讯与上市公司公告）

内置弹性 HTTP 客户端（优先直连，失败自动回退系统代理）与线程安全 TTL 内存缓存。

---

## 🚀 快速启动

### 1. 获取源码与安装环境（Python 3.10+）

- **方式 A（推荐）**：前往 [GitHub Releases](https://github.com/pengchuan9055-tech/daxiao-invest-agent/releases/tag/v1.0.0) 下载 `daxiao-invest-agent-v1.0.0.zip` 并解压；
- **方式 B**：克隆仓库：
  ```bash
  git clone https://github.com/pengchuan9055-tech/daxiao-invest-agent.git
  cd daxiao-invest-agent
  ```

安装依赖：
```bash
pip install -r daxiao_agent/requirements.txt
```

### 2. 启动软件

- **Windows 一键启动**：双击 `启动大霄智投.bat`（默认打开独立桌面窗口）
- **浏览器模式**：
  ```bash
  python daxiao_agent/run_web.py
  # 或
  启动大霄智投.bat --web
  ```
- **桌面窗口模式**：
  ```bash
  python daxiao_agent/run_desktop.py
  ```

### 3. （可选）接入大模型 API

无需 API Key 即可直接使用内置零配置量化引擎。如需开启大模型多步推理与自由追问，启动后进入左侧 **「知识库与设置」**，选择预设服务商（DeepSeek / 通义千问 / 智谱 GLM / Kimi / OpenAI / Gemini / Ollama）填入 Key 保存即可。所有配置仅保存在本地 `daxiao_agent/data/settings.json`（已被 `.gitignore` 忽略）。

### 4. （可选）导入自己的学习资料

进入 **「知识库与设置」**，可上传你合法持有的 `.txt` / `.md` / `.docx` 笔记或研报，或点击 **「联网抓取并学习」** 持续扩展本地检索库；若本地根目录存在 `_extracted.txt` 或同名 `.docx`，首次启动也会自动建库索引。

---

## 📁 目录结构

```text
├── 启动大霄智投.bat               # Windows 一键启动脚本
├── DISCLAIMER.md                  # 完整免责声明与风险提示
├── README.md
├── .gitignore
└── daxiao_agent/
    ├── config.py                  # 全局配置与大模型预设
    ├── requirements.txt           # Python 依赖
    ├── run_desktop.py             # pywebview 桌面端启动器
    ├── run_web.py                 # Web 浏览器端启动器
    ├── server.py                  # Starlette REST API 服务
    ├── core/
    │   ├── http_client.py         # 弹性 HTTP 客户端与 TTL 缓存
    │   ├── knowledge.py           # 知识库解析、BM25 检索与增量学习
    │   ├── market_data.py         # 实时联网行情/K线/国债/新闻层
    │   ├── strategy.py            # 大势温度计、选股/ETF与买卖纪律引擎
    │   ├── portfolio.py           # 个人余钱档案与持仓体检
    │   └── agent.py               # 大模型 Function Calling + 内置双引擎
    └── static/
        ├── index.html             # 前端主界面
        ├── style.css              # 深色/浅色双主题金融终端样式
        └── app.js                 # 原生 JS 交互与 SVG K线/仪表盘
```
