# -*- coding: utf-8 -*-
"""大霄智投 —— 全局配置与持久化设置管理。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

APP_DIR = Path(__file__).resolve().parent
ROOT_DIR = APP_DIR.parent
DATA_DIR = APP_DIR / "data"
STATIC_DIR = APP_DIR / "static"
UPLOADS_DIR = DATA_DIR / "uploads"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

BOOK_TXT_PATH = ROOT_DIR / "_extracted.txt"
BOOK_DOCX_PATH = ROOT_DIR / "李大霄投资战略（第三版）_精校文字版.docx"

SETTINGS_FILE = DATA_DIR / "settings.json"
KNOWLEDGE_INDEX_FILE = DATA_DIR / "knowledge_index.json"
CUSTOM_DOCS_FILE = DATA_DIR / "custom_docs.json"
PORTFOLIO_FILE = DATA_DIR / "portfolio.json"
CHAT_HISTORY_FILE = DATA_DIR / "chat_history.json"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

LLM_PRESETS: Dict[str, Dict[str, str]] = {
    "deepseek": {
        "label": "DeepSeek（推荐，性价比高）",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "note": "前往 platform.deepseek.com 获取 API Key",
    },
    "qwen": {
        "label": "通义千问（阿里云 DashScope）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "note": "前往百炼控制台获取 API Key",
    },
    "zhipu": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-4-flash",
        "note": "前往 open.bigmodel.cn 获取 API Key（有免费额度）",
    },
    "kimi": {
        "label": "Kimi（Moonshot）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "note": "前往 platform.moonshot.cn 获取 API Key",
    },
    "openai": {
        "label": "OpenAI / 兼容中转",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "note": "填写 OpenAI 或兼容接口的 Base URL 与 Key",
    },
    "gemini": {
        "label": "Gemini（OpenAI 兼容端点）",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-2.5-flash",
        "note": "前往 Google AI Studio 获取 API Key",
    },
    "ollama": {
        "label": "Ollama 本地模型（无需 Key）",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "qwen2.5:7b",
        "note": "本机运行 Ollama 后可免费离线调用，Key 填 ollama",
    },
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "llm_enabled": False,
    "llm_provider": "deepseek",
    "llm_base_url": LLM_PRESETS["deepseek"]["base_url"],
    "llm_api_key": "",
    "llm_model": LLM_PRESETS["deepseek"]["model"],
    "llm_temperature": 0.4,
    "default_bond_10y": 1.60,
    "repo_loan_rate": 2.25,
    "refresh_seconds": 60,
    "disclaimer_ack": False,
}


def load_settings() -> Dict[str, Any]:
    data = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                data.update(saved)
        except Exception:
            pass
    # 环境变量兜底（不覆盖用户已保存的 Key）
    if not data.get("llm_api_key"):
        for env_key in ("DAXIAO_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "DASHSCOPE_API_KEY"):
            val = os.environ.get(env_key, "").strip()
            if val:
                data["llm_api_key"] = val
                if env_key == "DEEPSEEK_API_KEY":
                    data["llm_provider"] = "deepseek"
                    data["llm_base_url"] = LLM_PRESETS["deepseek"]["base_url"]
                    data["llm_model"] = LLM_PRESETS["deepseek"]["model"]
                elif env_key == "DASHSCOPE_API_KEY":
                    data["llm_provider"] = "qwen"
                    data["llm_base_url"] = LLM_PRESETS["qwen"]["base_url"]
                    data["llm_model"] = LLM_PRESETS["qwen"]["model"]
                break
    return data


def save_settings(updates: Dict[str, Any]) -> Dict[str, Any]:
    current = load_settings()
    for k, v in updates.items():
        if k not in DEFAULT_SETTINGS:
            continue
        if k == "llm_api_key" and isinstance(v, str) and v.startswith("****"):
            # 前端回传脱敏占位符时不覆盖原密钥
            continue
        current[k] = v
    SETTINGS_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def mask_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(settings)
    key = out.get("llm_api_key") or ""
    if len(key) > 8:
        out["llm_api_key_masked"] = f"****{key[-4:]}"
        out["has_api_key"] = True
    elif key:
        out["llm_api_key_masked"] = "****"
        out["has_api_key"] = True
    else:
        out["llm_api_key_masked"] = ""
        out["has_api_key"] = False
    out.pop("llm_api_key", None)
    return out


def is_llm_ready(settings: Dict[str, Any] | None = None) -> bool:
    s = settings if settings is not None else load_settings()
    if not s.get("llm_enabled"):
        return False
    base_url = (s.get("llm_base_url") or "").strip()
    model = (s.get("llm_model") or "").strip()
    key = (s.get("llm_api_key") or "").strip()
    if not base_url or not model:
        return False
    if s.get("llm_provider") == "ollama":
        return True
    return bool(key)
