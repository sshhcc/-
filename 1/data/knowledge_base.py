"""
知识库管理 - ChromaDB 知识库的增删改查与管理界面
支持学习资料存储、知识图谱构建
"""
import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

import pandas as pd
from loguru import logger

from config import DATA_DIR, VECTOR_DB_DIR
from core.rag_engine import rag_engine


class KnowledgeBase:
    """知识库管理器 - 提供知识库的运维管理功能"""

    def __init__(self):
        self.data_dir = DATA_DIR
        self.meta_file = self.data_dir / "kb_metadata.json"
        self.learning_materials_file = self.data_dir / "learning_materials.json"
        self._metadata = self._load_metadata()
        self._learning_materials = self._load_learning_materials()

    # ==================== 学习资料管理 ====================

    def store_learning_material(
        self,
        position: str,
        tech_name: str,
        resource_type: str,
        title: str,
        url: str = "",
        description: str = "",
    ) -> bool:
        """存储学习资料到知识库"""
        try:
            material_id = f"learn_{position}_{tech_name}_{resource_type}_{title}"[:120]
            content = f"岗位: {position}\n技术: {tech_name}\n类型: {resource_type}\n标题: {title}\n链接: {url}\n描述: {description}"

            doc = {
                "content": content,
                "metadata": {
                    "id": material_id,
                    "title": title,
                    "source_url": url,
                    "keywords": f"{position},{tech_name},{resource_type},学习资料",
                    "collected_at": datetime.now().isoformat(),
                    "source_type": "learning_resource",
                    "position": position,
                    "tech_name": tech_name,
                    "resource_type": resource_type,
                },
            }
            count = rag_engine.add_documents([doc])

            # 同时存储到本地JSON以便快速查询
            if position not in self._learning_materials:
                self._learning_materials[position] = []
            self._learning_materials[position].append({
                "tech_name": tech_name,
                "resource_type": resource_type,
                "title": title,
                "url": url,
                "description": description,
                "stored_at": datetime.now().isoformat(),
            })
            self._save_learning_materials()

            return count > 0
        except Exception as e:
            logger.error(f"存储学习资料失败: {e}")
            return False

    def get_learning_materials(self, position: str = None) -> Dict[str, Any]:
        """获取学习资料，可按岗位筛选"""
        if position:
            return {position: self._learning_materials.get(position, [])}
        return self._learning_materials

    def search_learning_materials(
        self, position: str = "", tech_name: str = "", resource_type: str = ""
    ) -> List[Dict[str, Any]]:
        """搜索学习资料"""
        results = []
        positions = [position] if position else self._learning_materials.keys()

        for pos in positions:
            for item in self._learning_materials.get(pos, []):
                if tech_name and tech_name not in item.get("tech_name", ""):
                    continue
                if resource_type and resource_type != item.get("resource_type", ""):
                    continue
                item_copy = dict(item)
                item_copy["position"] = pos
                results.append(item_copy)

        return results

    def build_knowledge_graph(self, position: str = None) -> Dict[str, Any]:
        """构建知识图谱数据"""
        nodes = []
        edges = []
        node_ids = set()

        # 目标岗位作为中心节点
        positions = [position] if position else list(self._learning_materials.keys())

        for pos in positions:
            pos_id = f"pos_{pos}"
            if pos_id not in node_ids:
                nodes.append({
                    "id": pos_id,
                    "label": pos,
                    "group": "position",
                    "level": 0,
                    "color": "#3b82f6",
                    "size": 30,
                })
                node_ids.add(pos_id)

            materials = self._learning_materials.get(pos, [])
            # 按技术分组
            tech_categories = {}
            for item in materials:
                tn = item.get("tech_name", "其他")
                if tn not in tech_categories:
                    tech_categories[tn] = {
                        "official": [], "project": [], "paper": [], "course": []
                    }
                rt = item.get("resource_type", "official")
                tech_categories[tn][rt].append(item)

            # 资源类型分类节点
            res_types = [
                ("official", "官方文档", "#22c55e"),
                ("project", "实战项目", "#f59e0b"),
                ("paper", "学术论文", "#ef4444"),
                ("course", "在线课程", "#8b5cf6"),
            ]

            # 创建技术节点和资源连接
            for tech_name, resources in tech_categories.items():
                tech_id = f"tech_{pos}_{tech_name}"
                if tech_id not in node_ids:
                    nodes.append({
                        "id": tech_id,
                        "label": tech_name,
                        "group": "technology",
                        "level": 1,
                        "color": "#a855f7",
                        "size": 22,
                    })
                    node_ids.add(tech_id)
                edges.append({"from": pos_id, "to": tech_id, "label": "需要掌握"})

                # 为每类资源创建子节点
                for rt_key, rt_label, rt_color in res_types:
                    res_list = resources.get(rt_key, [])
                    if not res_list:
                        continue

                    cat_id = f"cat_{pos}_{tech_name}_{rt_key}"
                    if cat_id not in node_ids:
                        nodes.append({
                            "id": cat_id,
                            "label": rt_label,
                            "group": "resource_type",
                            "level": 2,
                            "color": rt_color,
                            "size": 16,
                        })
                        node_ids.add(cat_id)
                    edges.append({"from": tech_id, "to": cat_id, "label": f"{len(res_list)}个资源"})

                    for res in res_list:
                        res_id = f"res_{pos}_{tech_name}_{rt_key}_{res['title']}"[:120]
                        if res_id not in node_ids:
                            nodes.append({
                                "id": res_id,
                                "label": res.get("title", "未命名")[:30],
                                "group": "resource",
                                "level": 3,
                                "color": "#94a3b8",
                                "size": 10,
                                "url": res.get("url", ""),
                                "description": res.get("description", "")[:100],
                            })
                            node_ids.add(res_id)
                        edges.append({"from": cat_id, "to": res_id, "label": ""})

        return {"nodes": nodes, "edges": edges}

    def get_knowledge_graph_html(self, position: str = None) -> str:
        """生成知识图谱HTML(使用pyvis)"""
        try:
            from pyvis.network import Network

            graph_data = self.build_knowledge_graph(position)
            net = Network(height="600px", width="100%", directed=True, notebook=False)

            for node in graph_data.get("nodes", []):
                color = node.get("color", "#94a3b8")
                size = node.get("size", 15)
                label = node.get("label", "")
                title_text = node.get("description", label)
                url = node.get("url", "")

                if url:
                    title_text += f"\n点击: {url}"

                net.add_node(
                    node["id"],
                    label=label,
                    color=color,
                    size=size,
                    title=title_text,
                )

            for edge in graph_data.get("edges", []):
                net.add_edge(
                    edge["from"],
                    edge["to"],
                    label=edge.get("label", ""),
                    arrows="to",
                )

            # 物理引擎配置
            net.set_options("""
            {
              "physics": {
                "barnesHut": {
                  "gravitationalConstant": -3000,
                  "centralGravity": 0.3,
                  "springLength": 150,
                  "springConstant": 0.04
                },
                "minVelocity": 0.75
              },
              "edges": {
                "smooth": { "type": "continuous" }
              },
              "interaction": {
                "hover": true,
                "tooltipDelay": 200
              }
            }
            """)

            return net.generate_html()
        except ImportError:
            return "<p style='color:#ef4444;text-align:center;padding:40px;'>请安装 pyvis: pip install pyvis</p>"

    # ==================== 原有知识库管理 ====================

    def get_all_sources(self, limit: int = 50) -> List[Dict[str, Any]]:
        """获取知识库中的所有来源"""
        try:
            if not rag_engine._vector_store:
                return []

            collection = rag_engine._vector_store._collection
            results = collection.get(limit=limit)

            sources = []
            for id_, metadata, doc in zip(
                results.get("ids", []),
                results.get("metadatas", []),
                results.get("documents", []),
            ):
                sources.append({
                    "id": id_,
                    "title": metadata.get("title", "无标题") if metadata else "无标题",
                    "url": metadata.get("source_url", "") if metadata else "",
                    "keywords": metadata.get("keywords", "") if metadata else "",
                    "collected_at": metadata.get("collected_at", "") if metadata else "",
                    "source_type": metadata.get("source_type", "") if metadata else "",
                    "content_preview": doc[:200] + "..." if doc and len(doc) > 200 else (doc or ""),
                })

            return sources
        except Exception as e:
            logger.error(f"获取知识库来源失败: {e}")
            return []

    def add_manual_entry(self, title: str, content: str, url: str = "", keywords: str = "") -> bool:
        """手动添加知识条目"""
        try:
            doc = {
                "content": f"标题: {title}\n关键词: {keywords}\n\n{content}",
                "metadata": {
                    "id": f"manual_{datetime.now().strftime('%Y%m%d%H%M%S')}",
                    "title": title,
                    "source_url": url,
                    "keywords": keywords,
                    "collected_at": datetime.now().isoformat(),
                    "source_type": "manual",
                },
            }
            count = rag_engine.add_documents([doc])
            if count > 0:
                self._metadata["manual_entries"] += 1
                self._metadata["last_updated"] = datetime.now().isoformat()
                self._save_metadata()
            return count > 0
        except Exception as e:
            logger.error(f"手动添加知识失败: {e}")
            return False

    def delete_entry(self, source_id: str) -> bool:
        """删除指定知识条目"""
        try:
            if not rag_engine._vector_store:
                return False
            collection = rag_engine._vector_store._collection
            collection.delete(ids=[source_id])
            return True
        except Exception as e:
            logger.error(f"删除知识条目失败: {e}")
            return False

    def search_knowledge(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """搜索知识库"""
        sources = rag_engine.retrieve(query, top_k=top_k)
        return [
            {
                "id": s.source_id,
                "title": s.title,
                "url": s.url,
                "relevance": s.relevance_score,
                "snippet": s.content_snippet,
                "collected_at": s.collected_at.isoformat() if s.collected_at else "",
            }
            for s in sources
        ]

    def export_knowledge(self, format: str = "json") -> str:
        """导出知识库数据"""
        sources = self.get_all_sources(limit=10000)
        if format == "csv":
            df = pd.DataFrame(sources)
            export_path = self.data_dir / f"kb_export_{datetime.now().strftime('%Y%m%d')}.csv"
            df.to_csv(export_path, index=False, encoding="utf-8-sig")
        else:
            export_path = self.data_dir / f"kb_export_{datetime.now().strftime('%Y%m%d')}.json"
            with open(export_path, "w", encoding="utf-8") as f:
                json.dump(sources, f, ensure_ascii=False, indent=2)
        return str(export_path)

    def get_stats(self) -> Dict[str, Any]:
        """获取知识库统计"""
        kb_stats = rag_engine.get_knowledge_stats()
        return {
            **kb_stats,
            "manual_entries": self._metadata.get("manual_entries", 0),
            "last_updated": self._metadata.get("last_updated", ""),
            "storage_path": str(VECTOR_DB_DIR),
        }

    def reset_knowledge_base(self):
        """重置知识库"""
        rag_engine.delete_collection()
        self._metadata = {"manual_entries": 0, "last_updated": ""}
        self._learning_materials = {}
        self._save_metadata()
        self._save_learning_materials()

    def _load_metadata(self) -> dict:
        if self.meta_file.exists():
            try:
                with open(self.meta_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"manual_entries": 0, "last_updated": ""}

    def _save_metadata(self):
        try:
            with open(self.meta_file, "w", encoding="utf-8") as f:
                json.dump(self._metadata, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存元数据失败: {e}")

    def _load_learning_materials(self) -> dict:
        if self.learning_materials_file.exists():
            try:
                with open(self.learning_materials_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _save_learning_materials(self):
        try:
            with open(self.learning_materials_file, "w", encoding="utf-8") as f:
                json.dump(self._learning_materials, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存学习资料失败: {e}")


knowledge_base = KnowledgeBase()
