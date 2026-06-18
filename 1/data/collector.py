"""
数据采集器 - 定时任务驱动的大模型联网搜索数据采集
替代传统爬虫，合规高效
"""
import json
import threading
import time
from datetime import datetime
from typing import List, Dict, Any, Optional, Callable
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from loguru import logger

from config import SEARCH_CONFIG, DATA_DIR
from core.web_search import web_search_engine
from core.rag_engine import rag_engine


class DataCollector:
    """
    定时数据采集器
    使用 APScheduler 执行每日定时搜索任务
    """

    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self.is_running = False
        self._jobs = {}
        self._collection_history: List[Dict[str, Any]] = []
        self._load_history()

    def start_scheduled_tasks(self):
        """启动定时采集任务"""
        if self.is_running:
            logger.info("定时任务已在运行中")
            return

        daily_time = SEARCH_CONFIG.get("daily_search_time", "09:00")
        hour, minute = map(int, daily_time.split(":"))

        # 每日定时任务
        self.scheduler.add_job(
            self._daily_collection_job,
            trigger="cron",
            hour=hour,
            minute=minute,
            id="daily_collection",
            name="每日招聘数据采集",
            replace_existing=True,
        )

        # 每6小时数据验证任务
        self.scheduler.add_job(
            self._verification_job,
            trigger="interval",
            hours=6,
            id="data_verification",
            name="数据时效性验证",
            replace_existing=True,
        )

        self.scheduler.start()
        self.is_running = True
        logger.info(f"定时采集任务已启动 (每日 {daily_time})")

    def stop_scheduled_tasks(self):
        """停止定时采集"""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            self.is_running = False
            logger.info("定时采集任务已停止")

    def collect_now(self, keywords: List[str] = None, model_id: str = "deepseek") -> Dict[str, Any]:
        """
        立即执行一次数据采集
        返回采集结果统计
        """
        logger.info(f"手动触发数据采集: {keywords or SEARCH_CONFIG['search_keywords']}")

        # 大模型联网搜索
        search_results = web_search_engine.search_with_llm(
            keywords=keywords or SEARCH_CONFIG["search_keywords"],
            model_id=model_id,
            max_results=SEARCH_CONFIG.get("extract_top_n", 10),
        )

        if not search_results:
            logger.warning("搜索未返回结果")
            return {"status": "empty", "count": 0, "timestamp": datetime.now().isoformat()}

        # 存入RAG知识库
        stored_count = rag_engine.search_and_store(search_results)

        # 记录采集历史
        record = {
            "timestamp": datetime.now().isoformat(),
            "keywords": keywords or SEARCH_CONFIG["search_keywords"],
            "results_count": len(search_results),
            "stored_count": stored_count,
            "model_used": model_id,
        }
        self._collection_history.append(record)
        self._save_history()

        logger.info(f"数据采集完成: 搜索{len(search_results)}条, 入库{stored_count}条")
        return {
            "status": "success",
            "results_count": len(search_results),
            "stored_count": stored_count,
            "timestamp": record["timestamp"],
            "sample": search_results[:3],
        }

    def _daily_collection_job(self):
        """每日采集任务"""
        logger.info("=== 开始每日定时采集 ===")
        try:
            result = self.collect_now()
            logger.info(f"每日采集完成: {result}")
        except Exception as e:
            logger.error(f"每日采集失败: {e}")

    def _verification_job(self):
        """数据验证任务 - 清理过期数据"""
        logger.info("=== 开始数据时效性验证 ===")
        try:
            rag_engine.cleanup_expired(max_age_days=30)
            logger.info("数据验证完成")
        except Exception as e:
            logger.error(f"数据验证失败: {e}")

    def get_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """获取采集历史"""
        return self._collection_history[-limit:]

    def get_stats(self) -> Dict[str, Any]:
        """获取采集统计"""
        kb_stats = rag_engine.get_knowledge_stats()
        return {
            "total_collections": len(self._collection_history),
            "last_collection": self._collection_history[-1] if self._collection_history else None,
            "scheduler_running": self.is_running,
            "knowledge_base": kb_stats,
        }

    def _load_history(self):
        """从文件加载采集历史"""
        history_file = DATA_DIR / "collection_history.json"
        if history_file.exists():
            try:
                with open(history_file, "r", encoding="utf-8") as f:
                    self._collection_history = json.load(f)
            except Exception:
                self._collection_history = []

    def _save_history(self):
        """保存采集历史到文件"""
        history_file = DATA_DIR / "collection_history.json"
        try:
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(self._collection_history[-100:], f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存历史失败: {e}")


data_collector = DataCollector()
