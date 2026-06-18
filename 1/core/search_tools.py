"""
真实联网搜索工具 — 注册到 LangGraph Agent
- tavily_web_search: Tavily AI搜索 (推荐, 免费1000次/月)
- ddg_web_search: DuckDuckGo 搜索 (免费备用)
- fetch_page_content: Jina Reader + trafilatura 正文提取
- search_and_extract: 搜索+提取一体化
"""
import json
import os
import re
import time
from typing import List, Dict, Any, Optional
from datetime import datetime

import requests
from loguru import logger

try:
    from langchain_core.tools import tool
except ImportError:
    def tool(func):
        return func


# ==================== Tool 0: Tavily AI 搜索 (推荐) ====================

@tool
def tavily_web_search(query: str, max_results: int = 10, search_depth: str = "advanced") -> str:
    """Tavily AI 优化联网搜索 — 专为AI Agent设计。
    返回结构化结果 + AI生成的答案摘要，质量优于传统搜索引擎。

    参数:
    - query: 搜索关键词
    - max_results: 返回结果数 (默认10)
    - search_depth: basic(快速) / advanced(深入, 推荐)
    返回: JSON格式搜索结果 [{title, url, snippet, score, source}], 首条为AI摘要
    """
    api_key = os.getenv("TAVILY_API_KEY", "")
    if not api_key:
        logger.warning("TAVILY_API_KEY 未设置, 降级为 DuckDuckGo")
        return ddg_web_search.invoke({"query": query, "max_results": max_results})

    try:
        from tavily import TavilyClient
    except ImportError:
        logger.warning("tavily-python 未安装, 降级为 DuckDuckGo")
        return ddg_web_search.invoke({"query": query, "max_results": max_results})

    try:
        client = TavilyClient(api_key=api_key)
        response = client.search(
            query=query,
            search_depth=search_depth,
            include_answer=True,
            max_results=min(max_results, 10),
        )

        results = []
        answer = response.get("answer", "")
        if answer:
            results.append({
                "title": f"[AI摘要] {query[:60]}",
                "url": "",
                "snippet": answer[:500],
                "published": "",
                "source": "tavily_answer",
                "score": 1.0,
            })

        for r in response.get("results", []):
            results.append({
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": (r.get("content") or r.get("description", ""))[:500],
                "published": r.get("published_date", ""),
                "source": "tavily",
                "score": r.get("score", 0),
            })

        logger.info(f"Tavily 搜索 '{query[:40]}': {len(results)} 条")
        return json.dumps(results, ensure_ascii=False)

    except Exception as e:
        logger.warning(f"Tavily 搜索异常 '{query[:40]}': {e}, 降级为 DuckDuckGo")
        return ddg_web_search.invoke({"query": query, "max_results": max_results})


# ==================== Tool 1: DuckDuckGo 真实搜索 ====================

@tool
def ddg_web_search(query: str, max_results: int = 10, region: str = "cn-zh") -> str:
    """真正的联网搜索，使用 DuckDuckGo 搜索引擎。
    免费，无需 API Key，支持中文搜索。

    参数:
    - query: 搜索关键词
    - max_results: 返回结果数 (默认10)
    - region: 搜索区域 (cn-zh=中文, wt-wt=全球, us-en=英文)
    返回: JSON格式搜索结果 [{title, url, snippet, published}]
    """
    results = []
    ddgs_module = None

    # 尝试导入 DDGS (包名可能是 ddgs 或 duckduckgo_search)
    try:
        from ddgs import DDGS
        ddgs_module = "ddgs"
    except ImportError:
        try:
            from duckduckgo_search import DDGS
            ddgs_module = "duckduckgo_search"
        except ImportError:
            return json.dumps([{
                "title": "duckduckgo_search / ddgs 未安装",
                "url": "",
                "snippet": "请运行: pip install ddgs",
                "published": "",
            }], ensure_ascii=False)

    try:
        with DDGS() as ddgs:
            # 尝试不同 region 参数
            for try_region in [region, "wt-wt"]:
                try:
                    search_results = list(ddgs.text(
                        keywords=query,
                        region=try_region,
                        max_results=min(max_results, 20),
                        timelimit="y" if "2025" in query or "2026" in query else None,
                    ))
                    if search_results and not any(
                        "bing.com" in (r.get("href", "") or r.get("link", ""))
                        for r in search_results
                    ):
                        break
                except Exception:
                    # 某些版本用 'q' 参数名
                    try:
                        search_results = list(ddgs.text(
                            query,
                            region=try_region,
                            max_results=min(max_results, 20),
                        ))
                        if search_results:
                            break
                    except Exception:
                        continue

            for r in search_results:
                url = r.get("href") or r.get("link", "")
                results.append({
                    "title": r.get("title", ""),
                    "url": url,
                    "snippet": (r.get("body") or r.get("snippet") or r.get("description", ""))[:500],
                    "published": r.get("published", ""),
                })

        if results:
            logger.info(f"DDG 搜索 '{query[:40]}': 返回 {len(results)} 条 (via {ddgs_module})")
            return json.dumps(results, ensure_ascii=False)

        # 没有有效结果, 返回空
        logger.warning(f"DDG 搜索 '{query[:40]}' 无有效结果")
        return json.dumps([], ensure_ascii=False)

    except Exception as e:
        logger.warning(f"DDG 搜索异常 '{query[:40]}': {e}")
        return json.dumps([{
            "title": f"搜索暂时不可用",
            "url": "",
            "snippet": f"DDG 搜索异常, 请稍后重试。错误: {str(e)[:200]}",
            "published": "",
        }], ensure_ascii=False)


# ==================== Tool 2: 网页正文提取 ====================

@tool
def fetch_page_content(url: str, extract_mode: str = "auto") -> str:
    """提取网页正文内容。
    主策略: Jina Reader AI (r.jina.ai) — 返回干净 Markdown
    备选策略: trafilatura 本地提取 — HTML→纯文本

    参数:
    - url: 目标网页 URL
    - extract_mode: 'auto'(自动选择), 'jina'(强制Jina), 'local'(强制本地)
    返回: JSON {title, content, url, extract_method}
    """
    if not url or not url.startswith("http"):
        return json.dumps({"title": "", "content": "", "url": url, "error": "无效URL"}, ensure_ascii=False)

    content = ""
    title = ""
    method = "none"

    # 策略1: Jina Reader (在线 AI 提取)
    if extract_mode in ("auto", "jina"):
        try:
            jina_url = f"https://r.jina.ai/{url}"
            headers = {
                "Accept": "text/markdown",
                "User-Agent": "Mozilla/5.0 (compatible; CareerAgent/3.0)",
            }
            resp = requests.get(jina_url, headers=headers, timeout=10)

            if resp.status_code == 200 and resp.text.strip():
                text = resp.text.strip()
                # 尝试提取标题 (Jina 通常第一行是标题)
                lines = text.split("\n")
                if lines and lines[0].startswith("Title:"):
                    title = lines[0].replace("Title:", "").strip()
                    text = "\n".join(lines[1:])
                elif lines:
                    title = lines[0].strip("# ").strip()[:200]

                content = text[:5000]  # 限制长度
                method = "jina"
                logger.debug(f"Jina 提取成功: {url[:60]}")
        except Exception as e:
            logger.debug(f"Jina 提取失败 '{url[:60]}': {e}")

    # 策略2: trafilatura 本地提取
    if not content and extract_mode in ("auto", "local"):
        try:
            import trafilatura

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            resp = requests.get(url, headers=headers, timeout=10)

            if resp.status_code == 200:
                extracted = trafilatura.extract(
                    resp.text,
                    include_links=False,
                    include_images=False,
                    include_tables=False,
                    output_format="markdown",
                )
                if extracted:
                    content = extracted[:5000]
                    # trafilatura 提取标题
                    t_title = trafilatura.extract(
                        resp.text,
                        output_format="markdown",
                        include_links=False,
                    )
                    if t_title:
                        first_line = t_title.strip().split("\n")[0]
                        title = first_line.strip("# ").strip()[:200]
                    method = "trafilatura"
                    logger.debug(f"trafilatura 提取成功: {url[:60]}")
        except ImportError:
            logger.debug("trafilatura 未安装")
        except Exception as e:
            logger.debug(f"trafilatura 提取失败 '{url[:60]}': {e}")

    # 策略3: 最基本的 requests + 简单清洗
    if not content:
        try:
            resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
            if resp.status_code == 200:
                # 简单去除 HTML 标签
                text = re.sub(r"<[^>]+>", " ", resp.text)
                text = re.sub(r"\s+", " ", text)
                content = text[:3000]
                method = "simple"
        except Exception:
            pass

    result = {
        "title": title[:200] if title else url.split("/")[-1][:100],
        "content": content,
        "url": url,
        "extract_method": method,
        "content_length": len(content),
    }

    return json.dumps(result, ensure_ascii=False)


# ==================== Tool 3: 搜索+提取一体化 ====================

@tool
def search_and_extract(query: str, max_urls: int = 5) -> str:
    """搜索+提取一体化工具:
    1. 用 DDG 搜索获取 URL 列表
    2. 并行提取 Top N 个网页的正文
    3. 返回结构化结果供 LLM 总结

    参数:
    - query: 搜索关键词
    - max_urls: 最多提取几个网页的正文 (默认5)
    返回: JSON [{title, url, snippet, full_content, extract_method}]
    """
    # 步骤1: 搜索
    search_result_json = ddg_web_search.invoke({"query": query, "max_results": max_urls})
    search_results = json.loads(search_result_json)

    if not search_results or (len(search_results) == 1 and search_results[0].get("url") == ""):
        return json.dumps(search_results, ensure_ascii=False)

    # 步骤2: 逐个提取正文
    enriched = []
    for i, sr in enumerate(search_results[:max_urls]):
        url = sr.get("url", "")
        if not url:
            enriched.append(sr)
            continue

        fetch_result_json = fetch_page_content.invoke({"url": url})
        fetch_result = json.loads(fetch_result_json)

        enriched.append({
            "title": fetch_result.get("title") or sr.get("title", ""),
            "url": url,
            "snippet": sr.get("snippet", ""),
            "full_content": fetch_result.get("content", ""),
            "extract_method": fetch_result.get("extract_method", "none"),
            "content_length": fetch_result.get("content_length", 0),
        })

    logger.info(f"search_and_extract '{query}': 搜索 {len(search_results)} 条, 提取 {len(enriched)} 条正文")
    return json.dumps(enriched, ensure_ascii=False)


# ==================== 工具集合导出 ====================

SEARCH_TOOLS = [tavily_web_search, ddg_web_search, fetch_page_content, search_and_extract]
