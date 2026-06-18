"""
搜索编排器 v4.0 — Agent + RAG 管线驱动
- RAG 缓存先行: 命中直接返回, 未命中触发真实搜索
- Tavily AI搜索 (推荐) / DuckDuckGo 搜索 (免费备用)
- Jina Reader + trafilatura 双路正文提取
- LLM 负责总结而非伪造搜索
- 搜索结果自动入库 ChromaDB
"""
import json
import os
import time
import hashlib
import requests
from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass, field

from loguru import logger

from config import SEARCH_CONFIG

# 全局HTTP请求超时（秒）
_REQUESTS_TIMEOUT = 15


@dataclass
class SearchResult:
    """统一的搜索结果"""
    title: str
    url: str
    snippet: str = ""
    full_content: str = ""
    extract_method: str = "none"
    content_length: int = 0
    keywords: List[str] = field(default_factory=list)
    collected_at: str = ""
    data_type: str = "general_info"


class SearchOrchestrator:
    """
    搜索编排器 — 整合 RAG 缓存 + 真实搜索 + 内容提取 + AI 总结
    对外接口保持兼容, 内部走 Agent 管线
    """

    def __init__(self):
        self.config = SEARCH_CONFIG
        self._cache: Dict[str, tuple] = {}
        self._rag_cache_hits = 0
        self._search_count = 0

    # ==================== 主入口 (兼容旧接口) ====================

    def search_with_llm(
        self,
        keywords: List[str],
        model_id: str = "deepseek",
        max_results: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        搜索主入口 — 先查 RAG 缓存, 未命中触发真实搜索。
        接口签名保持不变, 所有旧调用点无需修改。
        """
        all_results = []
        for keyword in keywords[:5]:
            # Layer 0: RAG 缓存检查
            cached = self._check_rag_cache(keyword)
            if cached:
                all_results.extend(cached)
                self._rag_cache_hits += 1
                logger.debug(f"RAG缓存命中: '{keyword}' ({len(cached)}条)")
                continue

            # Layer 1+2: 真实搜索 + 内容提取
            self._search_count += 1
            results = self._real_search(keyword, max_results=max_results)

            # Layer 3: 入库 ChromaDB
            if results:
                self._store_to_rag(keyword, results)

            all_results.extend(results)

        # 去重
        seen_urls = set()
        unique = []
        for r in all_results:
            url = r.get("url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique.append(r)
            elif not url:
                unique.append(r)

        return unique[:max_results]

    # ==================== Layer 0: RAG 缓存 ====================

    def _check_rag_cache(self, query: str) -> Optional[List[Dict[str, Any]]]:
        """检查 ChromaDB 中是否有相关缓存"""
        try:
            from core.rag_engine import rag_engine
            sources = rag_engine.retrieve(query, top_k=5)
            if not sources:
                return None

            # 相似度阈值: >= 0.85 视为命中
            high_relevance = [s for s in sources if s.relevance_score >= 0.85]
            if high_relevance:
                return [
                    {
                        "title": s.title,
                        "url": s.url or "",
                        "content": s.content_snippet,
                        "keywords": [query],
                        "collected_at": s.collected_at.isoformat() if s.collected_at else "",
                        "from_cache": True,
                    }
                    for s in high_relevance
                ]
        except Exception as e:
            logger.debug(f"RAG缓存查询失败: {e}")
        return None

    # ==================== Layer 1+2: 真实搜索 + 内容提取 ====================

    def _real_search(self, keyword: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """真实网页搜索: 根据配置选择 Tavily 或 DDG → 内容提取 → 结构化"""
        engine = self.config.get("search_engine", "duckduckgo")

        if engine == "tavily" and self.config.get("tavily_api_key"):
            search_results = self._tavily_search(keyword, max_results)
        else:
            if engine == "tavily":
                logger.warning("Tavily API Key 未配置, 降级为 DuckDuckGo")
            search_results = self._ddg_search(keyword, max_results)

        if not search_results:
            logger.warning(f"搜索 '{keyword}' 无结果 (engine={engine})")
            return []

        # 为 Top 5 提取正文
        for i, sr in enumerate(search_results[:5]):
            url = sr.get("url", "")
            if not url:
                continue
            content_data = self._extract_content(url)
            if content_data.get("content"):
                sr["full_content"] = content_data["content"]
                sr["content_length"] = content_data.get("content_length", 0)
                sr["extract_method"] = content_data.get("extract_method", "none")

        for sr in search_results:
            sr["data_type"] = self._classify_data_type(
                sr.get("title", ""), sr.get("snippet", sr.get("content", ""))
            )
            sr["collected_at"] = datetime.now().isoformat()

        return search_results

    def _ddg_search(self, keyword: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """DuckDuckGo 真实搜索"""
        DDGS = None
        try:
            from ddgs import DDGS
        except ImportError:
            try:
                from duckduckgo_search import DDGS
            except ImportError:
                logger.error("ddgs/duckduckgo_search 未安装: pip install ddgs")
                return []

        if DDGS is None:
            return []

        try:
            with DDGS() as ddgs:
                raw = list(ddgs.text(
                    keywords=keyword,
                    region="cn-zh",
                    max_results=min(max_results, 20),
                ))
                results = []
                for r in raw:
                    url = r.get("href") or r.get("link", "")
                    results.append({
                        "title": r.get("title", ""),
                        "url": url,
                        "snippet": (r.get("body") or r.get("snippet") or r.get("description", ""))[:500],
                        "published": r.get("published", ""),
                    })
                logger.info(f"DDG 真实搜索 '{keyword[:40]}': {len(results)} 条")
                return results
        except Exception as e:
            logger.warning(f"DDG 搜索异常 '{keyword[:40]}': {e}")
            return []

    def _tavily_search(self, keyword: str, max_results: int = 10) -> List[Dict[str, Any]]:
        """Tavily AI 优化搜索 — 返回结构化结果+AI答案摘要"""
        try:
            from tavily import TavilyClient
        except ImportError:
            logger.error("tavily-python 未安装: pip install tavily-python")
            return []

        api_key = self.config.get("tavily_api_key", "")
        if not api_key:
            logger.error("TAVILY_API_KEY 未设置")
            return []

        try:
            client = TavilyClient(api_key=api_key)
            response = client.search(
                query=keyword,
                search_depth=self.config.get("tavily_search_depth", "advanced"),
                include_answer=self.config.get("tavily_include_answer", True),
                max_results=min(max_results, self.config.get("tavily_max_results", 10)),
            )

            results = []
            # Tavily 返回的 AI 摘要答案 (如果有)
            answer = response.get("answer", "")
            if answer:
                results.append({
                    "title": f"[AI摘要] {keyword[:60]}",
                    "url": "",
                    "snippet": answer[:500],
                    "published": "",
                    "source": "tavily_answer",
                })

            # Tavily 返回的结构化结果
            for r in response.get("results", []):
                results.append({
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "snippet": (r.get("content") or r.get("description", ""))[:500],
                    "published": r.get("published_date", ""),
                    "source": "tavily",
                    "score": r.get("score", 0),
                })

            logger.info(f"Tavily 搜索 '{keyword[:40]}': {len(results)} 条 (含 {'AI摘要' if answer else '结果'})")
            return results
        except Exception as e:
            logger.warning(f"Tavily 搜索异常 '{keyword[:40]}': {e}")
            return []

    def _extract_content(self, url: str) -> Dict[str, Any]:
        """双路正文提取: Jina Reader (主) → trafilatura (备)"""
        # 策略1: Jina Reader AI
        try:
            jina_url = f"https://r.jina.ai/{url}"
            resp = requests.get(
                jina_url,
                headers={"Accept": "text/markdown", "User-Agent": "CareerAgent/4.0"},
                timeout=10,
            )
            if resp.status_code == 200 and len(resp.text.strip()) > 100:
                text = resp.text.strip()
                lines = text.split("\n")
                title = ""
                if lines and lines[0].startswith("Title:"):
                    title = lines[0].replace("Title:", "").strip()
                    text = "\n".join(lines[1:])
                elif lines:
                    title = lines[0].strip("# ").strip()[:200]
                return {
                    "title": title,
                    "content": text[:5000],
                    "extract_method": "jina",
                    "content_length": len(text),
                }
        except Exception as e:
            logger.debug(f"Jina 提取失败: {e}")

        # 策略2: trafilatura
        try:
            import trafilatura
            resp = requests.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                timeout=10,
            )
            if resp.status_code == 200:
                content = trafilatura.extract(
                    resp.text,
                    include_links=False,
                    include_images=False,
                    include_tables=False,
                    output_format="markdown",
                )
                if content and len(content) > 50:
                    return {
                        "title": "",
                        "content": content[:5000],
                        "extract_method": "trafilatura",
                        "content_length": len(content),
                    }
        except ImportError:
            pass
        except Exception as e:
            logger.debug(f"trafilatura 提取失败: {e}")

        return {"title": "", "content": "", "extract_method": "none", "content_length": 0}

    # ==================== Layer 3: RAG 存储 ====================

    def _store_to_rag(self, query: str, results: List[Dict[str, Any]]):
        """搜索结果存入 ChromaDB"""
        try:
            from core.rag_engine import rag_engine
            from data.knowledge_base import knowledge_base

            query_hash = hashlib.md5(query.encode()).hexdigest()[:12]
            stored = 0
            for r in results[:10]:
                title = r.get("title", "")
                url = r.get("url", "")
                content = r.get("full_content") or r.get("snippet", "")

                if not content:
                    continue

                # 去重检查
                existing = rag_engine.retrieve(f"{title} {url}", top_k=1)
                if existing and existing[0].relevance_score > 0.95 and existing[0].url == url:
                    continue

                doc = {
                    "content": f"标题: {title}\n来源: {url}\n\n{content}",
                    "metadata": {
                        "id": f"search_{query_hash}_{stored}",
                        "title": title,
                        "source_url": url,
                        "keywords": f"{query},{r.get('data_type','')}",
                        "collected_at": datetime.now().isoformat(),
                        "source_type": "web_search",
                        "query_hash": query_hash,
                        "data_type": r.get("data_type", "general_info"),
                    },
                }
                rag_engine.add_documents([doc])
                stored += 1

            if stored > 0:
                logger.info(f"RAG入库: '{query}' → {stored} 条")
        except Exception as e:
            logger.warning(f"RAG存储失败: {e}")

    # ==================== 辅助方法 ====================

    def _classify_data_type(self, title: str, content: str) -> str:
        text = (title + " " + content).lower()
        if any(kw in text for kw in ["招聘", "岗位", "jd", "职位", "校招"]):
            return "job_posting"
        if any(kw in text for kw in ["薪资", "工资", "年薪", "待遇"]):
            return "salary_info"
        if any(kw in text for kw in ["面试", "面试题", "面经"]):
            return "interview_tips"
        if any(kw in text for kw in ["行业", "趋势", "报告", "发展"]):
            return "industry_report"
        if any(kw in text for kw in ["学习", "教程", "文档", "课程", "路线"]):
            return "learning_resource"
        return "general_info"

    # ==================== 定时搜索 (保留旧接口) ====================

    def schedule_search(self, keywords: List[str] = None, model_id: str = "deepseek") -> List[Dict[str, Any]]:
        keywords = keywords or self.config["search_keywords"]
        logger.info(f"定时搜索: {keywords}")
        return self.search_with_llm(keywords, model_id=model_id, max_results=20)

    def verify_data(self, data: Dict[str, Any], model_id: str = "deepseek") -> Dict[str, Any]:
        """验证数据时效性 — 通过重新搜索检查"""
        title = data.get("title", "")
        url = data.get("url", "")
        if url:
            fresh = self._extract_content(url)
            if fresh.get("content"):
                data["content"] = fresh["content"][:2000]
                data["verified_at"] = datetime.now().isoformat()
                data["status"] = "updated"
                return data
        data["status"] = "unverified"
        return data

    def get_stats(self) -> Dict[str, Any]:
        return {
            "search_count": self._search_count,
            "rag_cache_hits": self._rag_cache_hits,
            "rag_cache_hit_rate": (
                self._rag_cache_hits / max(self._search_count + self._rag_cache_hits, 1)
            ),
        }


# 全局单例
web_search_engine = SearchOrchestrator()
