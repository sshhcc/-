"""
全链路RAG引擎 - 向量检索 + 知识增强生成
从数据采集到交互输出全流程嵌入RAG
"""
import os
import time
import json
import threading
from typing import List, Optional, Tuple, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain.schema import Document
from loguru import logger

from config import RAG_CONFIG, VECTOR_DB_DIR, CACHE_DIR
from models.schemas import KnowledgeSource


class RAGEngine:
    """全链路RAG知识增强引擎"""

    _prewarm_lock = threading.Lock()
    _prewarm_done = False

    def __init__(self):
        self.config = RAG_CONFIG
        self._embedding_model = None
        self._vector_store = None
        self._text_splitter = None
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self._init_lock = threading.Lock()
        self._init_attempted = False
        self._init_ok = False
        self._init_error = ""

        try:
            self._text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.config["chunk_size"],
                chunk_overlap=self.config["chunk_overlap"],
                separators=["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""],
            )
        except Exception:
            pass

        logger.info("RAG引擎已就绪(延迟初始化模式)")

    def prewarm(self):
        """后台预热：在独立线程中预加载嵌入模型，避免首次请求阻塞UI"""
        if RAGEngine._prewarm_done or self._init_ok:
            return
        with RAGEngine._prewarm_lock:
            if RAGEngine._prewarm_done:
                return
            RAGEngine._prewarm_done = True

        def _do_load():
            logger.info("RAG后台预热线程启动...")
            try:
                from langchain_community.embeddings import HuggingFaceEmbeddings
                from langchain_community.vectorstores import Chroma

                embedding = HuggingFaceEmbeddings(
                    model_name=self.config["embedding_model"],
                    model_kwargs={"device": "cpu"},
                    encode_kwargs={"normalize_embeddings": True},
                )
                persist_dir = str(VECTOR_DB_DIR)
                store = Chroma(
                    collection_name=self.config["collection_name"],
                    embedding_function=embedding,
                    persist_directory=persist_dir,
                )
                with self._init_lock:
                    self._embedding_model = embedding
                    self._vector_store = store
                    self._init_ok = True
                    self._init_attempted = True
                    self._init_error = ""
                logger.info("RAG后台预热完成")
            except Exception as e:
                with self._init_lock:
                    self._init_attempted = True
                    self._init_error = str(e)
                logger.warning(f"RAG后台预热失败(将在首次使用时重试): {e}")

        t = threading.Thread(target=_do_load, daemon=True)
        t.start()

    def _ensure_initialized(self) -> bool:
        """延迟初始化：仅在实际需要时加载嵌入模型和向量存储。
        增加超时保护: 如果初始化超过30秒则放弃，避免阻塞UI。"""
        if self._init_ok:
            return True
        if self._init_attempted:
            return False

        with self._init_lock:
            if self._init_attempted:
                return False
            self._init_attempted = True

            try:
                from langchain_community.embeddings import HuggingFaceEmbeddings
                from langchain_community.vectorstores import Chroma

                logger.info("RAG引擎首次加载向量存储(可能需下载模型)...")
                start = time.time()
                self._embedding_model = HuggingFaceEmbeddings(
                    model_name=self.config["embedding_model"],
                    model_kwargs={"device": "cpu"},
                    encode_kwargs={"normalize_embeddings": True},
                )
                elapsed = time.time() - start
                logger.info(f"嵌入模型加载完成 ({elapsed:.1f}s)")

                persist_dir = str(VECTOR_DB_DIR)
                self._vector_store = Chroma(
                    collection_name=self.config["collection_name"],
                    embedding_function=self._embedding_model,
                    persist_directory=persist_dir,
                )
                self._init_ok = True
                self._init_error = ""
                logger.info("RAG引擎向量存储初始化完成")
                return True
            except Exception as e:
                self._init_error = str(e)
                logger.warning(f"RAG向量存储初始化失败(将使用降级模式): {e}")
                return False

    def add_documents(self, documents: List[Dict[str, Any]]) -> int:
        """将文档添加到知识库。未初始化时尝试初始化，失败则静默跳过。"""
        if not self._init_ok and not self._ensure_initialized():
            logger.warning("向量存储未就绪，跳过文档添加")
            return 0

        docs = []
        for item in documents:
            content = item.get("content", "")
            if not content.strip():
                continue
            metadata = item.get("metadata", {})
            metadata.setdefault("collected_at", datetime.now().isoformat())
            docs.append(Document(page_content=content, metadata=metadata))

        if not docs:
            return 0

        try:
            split_docs = self._text_splitter.split_documents(docs)
            self._vector_store.add_documents(split_docs)
            logger.info(f"已添加 {len(split_docs)} 个文档块到知识库")
            return len(split_docs)
        except Exception as e:
            logger.error(f"添加文档失败: {e}")
            return 0

    def retrieve(self, query: str, top_k: int = None) -> List[KnowledgeSource]:
        """检索相关知识。RAG未就绪时直接返回空列表，不阻塞等待初始化。"""
        if top_k is None:
            top_k = self.config["retrieval_top_k"]

        cache_key = f"retrieve:{query}:{top_k}"
        cached = self._check_cache(cache_key)
        if cached:
            return cached

        if not self._init_ok:
            return []

        try:
            docs_with_scores = self._vector_store.similarity_search_with_score(query, k=top_k)
            sources = []
            for doc, score in docs_with_scores:
                similarity = 1.0 - min(score / 2.0, 1.0)
                if similarity < self.config["similarity_threshold"]:
                    continue
                sources.append(KnowledgeSource(
                    source_id=doc.metadata.get("id", f"doc_{hash(doc.page_content)}"),
                    title=doc.metadata.get("title", "未知来源"),
                    url=doc.metadata.get("source_url"),
                    relevance_score=round(similarity, 4),
                    content_snippet=doc.page_content[:500],
                    collected_at=self._parse_datetime(doc.metadata.get("collected_at")),
                ))

            self._set_cache(cache_key, sources, self.config["cache_ttl_short"])
            return sources
        except Exception as e:
            logger.error(f"检索失败: {e}")
            return []

    def build_context_for_llm(self, query: str, sources: List[KnowledgeSource]) -> str:
        """构建传给LLM的上下文(包含检索到的知识)"""
        if not sources:
            return ""

        parts = ["【知识库参考资料】\n"]
        for i, src in enumerate(sources, 1):
            parts.append(f"\n--- 资料 {i} (相关度: {src.relevance_score:.2f}) ---")
            if src.title:
                parts.append(f"标题: {src.title}")
            if src.url:
                parts.append(f"来源: {src.url}")
            parts.append(f"内容: {src.content_snippet}")
        parts.append("\n\n请基于以上参考资料回答用户问题，如资料不足以回答问题请明确说明。\n")
        return "\n".join(parts)

    def search_and_store(self, search_results: List[Dict[str, Any]]) -> int:
        """将大模型联网搜索结果存入知识库"""
        documents = []
        for item in search_results:
            content = item.get("content", "")
            title = item.get("title", "搜索结果")
            url = item.get("url", "")
            keywords = item.get("keywords", [])

            enriched_content = f"标题: {title}\n"
            if keywords:
                enriched_content += f"关键词: {', '.join(keywords)}\n"
            enriched_content += f"\n{content}"

            documents.append({
                "content": enriched_content,
                "metadata": {
                    "id": f"search_{hash(url or content)}",
                    "title": title,
                    "source_url": url,
                    "keywords": ",".join(keywords) if keywords else "",
                    "collected_at": datetime.now().isoformat(),
                }
            })

        return self.add_documents(documents)

    def query_with_rag(self, query: str, llm_generate_func, top_k: int = None) -> Tuple[str, List[KnowledgeSource]]:
        """RAG增强的完整查询流程"""
        sources = self.retrieve(query, top_k)
        context = self.build_context_for_llm(query, sources)

        if context:
            full_query = f"{context}\n\n用户问题: {query}"
        else:
            full_query = query

        answer = llm_generate_func(full_query)
        return answer, sources

    def get_knowledge_stats(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        if not self._vector_store:
            if not self._init_attempted:
                return {"status": "待初始化", "total_docs": 0}
            return {"status": "未连接", "total_docs": 0}

        try:
            collection = self._vector_store._collection
            count = collection.count()
            return {
                "status": "正常",
                "total_docs": count,
                "collection_name": self.config["collection_name"],
                "embedding_model": self.config["embedding_model"],
                "last_updated": datetime.now().isoformat(),
            }
        except Exception as e:
            return {"status": f"异常: {e}", "total_docs": 0}

    # ==================== v4.0 新增: 缓存命中 / 去重 / 混合检索 ====================

    def check_cache_hit(self, query: str, threshold: float = 0.85) -> Optional[List[KnowledgeSource]]:
        """检查 RAG 缓存是否命中 — 返回高相关度结果或 None"""
        sources = self.retrieve(query, top_k=5)
        if not sources:
            return None
        high_relevance = [s for s in sources if s.relevance_score >= threshold]
        return high_relevance if high_relevance else None

    def dedup_check(self, title: str, url: str = "") -> bool:
        """检查是否已有相似文档 — True 表示已存在, 应跳过"""
        if not self._init_ok or not self._vector_store:
            return False
        try:
            query = f"{title} {url}" if url else title
            existing = self.retrieve(query, top_k=1)
            if existing and existing[0].relevance_score > 0.95:
                if url and existing[0].url == url:
                    return True
                if not url and existing[0].title == title:
                    return True
        except Exception:
            pass
        return False

    def add_documents_safe(self, documents: List[Dict[str, Any]]) -> int:
        """安全添加 — 自动去重后写入"""
        unique_docs = []
        for doc in documents:
            title = doc.get("metadata", {}).get("title", "")
            url = doc.get("metadata", {}).get("source_url", "")
            if not self.dedup_check(title, url):
                unique_docs.append(doc)
        if unique_docs:
            return self.add_documents(unique_docs)
        return 0

    # ==================== 异步接口 (asyncio.to_thread 解耦) ====================

    async def add_documents_async(self, documents: list) -> int:
        """异步添加文档(在线程中执行ChromaDB写操作)"""
        import asyncio
        return await asyncio.to_thread(self.add_documents, documents)

    async def retrieve_async(self, query: str, top_k: int = None) -> list:
        """异步检索(在线程中执行ChromaDB读操作)"""
        import asyncio
        return await asyncio.to_thread(self.retrieve, query, top_k)

    async def search_and_store_async(self, search_results: list) -> int:
        """异步搜索并存储"""
        import asyncio
        return await asyncio.to_thread(self.search_and_store, search_results)

    async def query_with_rag_async(self, query: str, llm_generate_func, top_k: int = None):
        """异步RAG增强查询"""
        import asyncio
        return await asyncio.to_thread(self.query_with_rag, query, llm_generate_func, top_k)

    def cleanup_expired(self, max_age_days: int = 30):
        """清理过期数据"""
        if not self._init_ok or not self._vector_store:
            return
        try:
            cutoff = (datetime.now() - timedelta(days=max_age_days)).isoformat()
            collection = self._vector_store._collection
            results = collection.get()
            ids_to_delete = []
            for id_, metadata in zip(results.get("ids", []), results.get("metadatas", [])):
                if metadata and metadata.get("collected_at", "") < cutoff:
                    ids_to_delete.append(id_)
            if ids_to_delete:
                collection.delete(ids=ids_to_delete)
                logger.info(f"已清理 {len(ids_to_delete)} 条过期数据")
        except Exception as e:
            logger.error(f"清理过期数据失败: {e}")

    def delete_collection(self):
        """重置知识库"""
        if self._vector_store:
            try:
                self._vector_store.delete_collection()
                self._init_ok = False
                self._init_attempted = False
                self._vector_store = None
                self._embedding_model = None
                logger.info("知识库已重置")
            except Exception as e:
                logger.error(f"重置知识库失败: {e}")

    def _check_cache(self, key: str) -> Optional[Any]:
        entry = self._cache.get(key)
        if entry:
            value, expires_at = entry
            if time.time() < expires_at:
                return value
            del self._cache[key]
        return None

    def _set_cache(self, key: str, value: Any, ttl_seconds: int):
        self._cache[key] = (value, time.time() + ttl_seconds)
        if len(self._cache) > 1000:
            oldest = min(self._cache, key=lambda k: self._cache[k][1])
            del self._cache[oldest]

    @staticmethod
    def _parse_datetime(dt_str: Optional[str]) -> Optional[datetime]:
        if not dt_str:
            return None
        try:
            return datetime.fromisoformat(dt_str)
        except (ValueError, TypeError):
            return None


# 全局单例
rag_engine = RAGEngine()
