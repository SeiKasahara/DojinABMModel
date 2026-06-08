import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class RecordMixin:
    """历史时序记录与周期性快照."""

    def _record_history(self, new_creators, new_consumers, quit_count,
                        records, n_returns: int = 0, n_collabs: int = 0,
                        n_broadcasts: int = 0, clearance_qty: float = 0.0):
        cfg = self.cfg
        h = self.history

        alive_cr = self._alive_creators
        active = self._active
        n_active = len(active)
        n_alive_cr = len(alive_cr)
        retired_consuming = sum(1 for a in self._ever_creators
                                if not a.creator_alive and a.active)
        retired_quit = sum(1 for a in self._ever_creators
                           if not a.creator_alive and not a.active)

        h["tick"].append(self.tick)
        h["active_agents"].append(n_active)
        h["alive_creators"].append(n_alive_cr)
        h["retired_consuming"].append(retired_consuming)
        h["retired_quit"].append(retired_quit)
        h["new_creators_tick"].append(new_creators)
        h["new_consumers_tick"].append(new_consumers)
        h["quit_agents_tick"].append(quit_count)
        h["total_agents"].append(len(self.agents))

        h["avg_passion"].append(
            float(np.mean([a.passion for a in alive_cr])) if alive_cr else 0.0)
        h["avg_reputation"].append(
            float(np.mean([a.reputation for a in alive_cr])) if alive_cr else 0.0)
        h["max_reputation"].append(
            max((a.reputation for a in alive_cr), default=0.0))
        h["avg_capital"].append(
            float(np.mean([a.capital_L for a in alive_cr])) if alive_cr else 0.0)
        h["avg_attention"].append(
            float(np.mean([a.attention for a in active])) if active else 0.0)
        h["avg_budget_left"].append(
            float(np.mean([a.budget_m for a in active])) if active else 0.0)
        h["n_active_relationships"].append(
            int(sum(1 for a in active for r in a.relationship.values()
                    if r > cfg["relationship_threshold"])))

        # 经济流量
        total_rev = sum(d["revenue"] for d in records.values())
        n_pA = sum(d["paid_A"] for d in records.values())
        n_pB = sum(d["paid_B"] for d in records.values())
        n_fA = sum(d["free_A"] for d in records.values())
        n_fB = sum(d["free_B"] for d in records.values())
        total_profit = sum(
            d["revenue"]
            - self.agents[cid].outputs_last_tick["paid_A"] * cfg["mc_paid_A"]
            - self.agents[cid].outputs_last_tick["paid_B"] * cfg["mc_paid_B"]
            for cid, d in records.items())
        h["total_revenue"].append(total_rev)
        h["total_profit"].append(total_profit)
        h["n_paid_A"].append(n_pA)
        h["n_paid_B"].append(n_pB)
        h["n_free_A"].append(n_fA)
        h["n_free_B"].append(n_fB)

        # ====== 不可能三角 ======
        # B: 商业繁荣 (利润, 缩放至单位)
        h["B_commercial"].append(total_profit)
        # G: 无料供给率 (每活跃创作者产出的免费作品数)
        free_supply = (n_fA + n_fB)
        h["G_free_supply"].append(
            free_supply / max(1, n_alive_cr))
        # E: 新人可进入性 — 窗口内出生的创作者达到正声誉阈值的比例
        window = cfg["newcomer_window"]
        threshold = cfg["newcomer_rep_threshold"]
        newcomers = [a for a in self._ever_creators
                     if (self.tick - a.birth_tick) <= window]
        if newcomers:
            success = sum(1 for a in newcomers if a.reputation >= threshold)
            h["E_newcomer_access"].append(success / len(newcomers))
        else:
            h["E_newcomer_access"].append(0.0)

        # 动机分布
        if alive_cr:
            qs = np.array([a.motivation_q for a in alive_cr])
            h["avg_q_A"].append(float(qs[:, 0].mean()))
            h["avg_q_B"].append(float(qs[:, 1].mean()))
            h["avg_q_D"].append(float(qs[:, 2].mean()))
            h["avg_q_E"].append(float(qs[:, 3].mean()))
        else:
            for k in ("avg_q_A", "avg_q_B", "avg_q_D", "avg_q_E"):
                h[k].append(0.0)

        h["n_relationship_breaks"].append(self._n_breaks_tick)
        h.setdefault("n_returns_tick", []).append(n_returns)
        # 全局怀疑度: y = 0 时常为 0; 仅当后续重启外部激励实验时有变化
        h.setdefault("skepticism_tick", []).append(self.skepticism())
        # 参展统计
        h.setdefault("n_creators_at_event_tick", []).append(
            sum(1 for a in self._alive_creators if a._at_event))
        h.setdefault("n_consumers_at_event_tick", []).append(
            sum(1 for a in self._active if not a.creator_alive
                and a._at_event))
        # 各 org 状态时序: org_<i>_<field>_tick
        for org in self.event_orgs:
            prefix = f"org_{org.id}"
            h.setdefault(f"{prefix}_active_tick", []).append(int(org.org_active))
            h.setdefault(f"{prefix}_passion_tick", []).append(org.org_passion)
            h.setdefault(f"{prefix}_capital_tick", []).append(org.org_capital)
            h.setdefault(f"{prefix}_p_ticket_tick", []).append(org.p_ticket)
            h.setdefault(f"{prefix}_p_booth_tick", []).append(org.p_booth_base)
            h.setdefault(f"{prefix}_reputation_tick", []).append(org.org_reputation)
        # 跨 org 聚合
        n_active = sum(1 for o in self.event_orgs if o.org_active)
        h.setdefault("n_active_orgs_tick", []).append(n_active)
        # 官方时序 (per IP)
        for off in self.officials:
            prefix = f"official_ip{off.ip_id}"
            h.setdefault(f"{prefix}_active_tick", []).append(int(off.official_active))
            h.setdefault(f"{prefix}_K_tick", []).append(off.official_K)
            h.setdefault(f"{prefix}_capital_tick", []).append(off.official_capital)
            h.setdefault(f"{prefix}_support_tick", []).append(off.support_level)
        h.setdefault("n_active_officials_tick", []).append(
            sum(1 for o in self.officials if o.official_active))
        in_debt = [a for a in self._ever_creators if a.capital_L < 0]
        h.setdefault("n_in_debt", []).append(len(in_debt))
        h.setdefault("avg_debt", []).append(
            float(np.mean([-a.capital_L for a in in_debt])) if in_debt else 0.0)

        # 长尾 / 活动 / 合作 / 广播
        total_inv = sum(sum(a.inventory_stock.values()) for a in alive_cr)
        h["total_inventory"].append(total_inv)
        h["event_state_per_tick"].append(self._current_event_state)
        h["n_collabs_tick"].append(n_collabs)
        h["n_collab_edges"].append(self.C_net.number_of_edges())
        h.setdefault("n_broadcasts_tick", []).append(n_broadcasts)
        # 记忆指标
        mem_thr = cfg["memory_threshold"]
        active_consumers = [a for a in self._active
                            if not a.creator_alive]
        if active_consumers:
            avg_known = float(np.mean([
                sum(1 for m in a.memory.values() if m > mem_thr)
                for a in active_consumers]))
        else:
            avg_known = 0.0
        h.setdefault("avg_known_creators", []).append(avg_known)
        # 报童清仓 + IP 分布
        h.setdefault("clearance_qty_tick", []).append(float(clearance_qty))
        h["cross_ip_revenue"].append(self._cross_ip_revenue_tick)
        h["intra_ip_revenue"].append(self._intra_ip_revenue_tick)
        # 创作者侧收入按 IP 分: 用上 tick 已成交的 per-creator 记录
        rev_by_ip: dict[int, float] = {}
        records = getattr(self, "_per_creator_consumed", {}) or {}
        for cid, agg in records.items():
            cr = self.agents[cid]
            rev_by_ip[cr.ip_id] = rev_by_ip.get(cr.ip_id, 0.0) + agg.get("revenue", 0.0)
        h.setdefault("revenue_by_ip_tick", []).append(rev_by_ip)
        h.setdefault("avg_print_qty", []).append(
            float(np.mean([cr.demand_ema.get("paid_A", 1.0)
                           * (1 + cfg["print_qty_base_margin"]
                              + cfg["print_qty_qA_coef"]
                              * cr.motivation_q[0])
                           for cr in alive_cr])) if alive_cr else 0.0)
        # IP 分布快照
        ip_dist = {}
        for a in self._active:
            ip_dist[a.ip_id] = ip_dist.get(a.ip_id, 0) + 1
        h.setdefault("ip_dist_per_tick", []).append(ip_dist)

    def _save_snapshot(self):
        tick = self.tick
        self.history["creator_snapshots"][tick] = [
            {
                "id": a.id,
                "ip_id": a.ip_id,
                "creator_alive": a.creator_alive,
                "passion": a.passion,
                "reputation": a.reputation,
                "capital_L": a.capital_L,
                "cum_sales_revenue": a.cum_sales_revenue,
                "cum_printing_cost": a.cum_printing_cost,
                "operating_margin": a.cum_sales_revenue - a.cum_printing_cost,
                "motivation_q": a.motivation_q.tolist(),
                "preference": a.preference.tolist(),
                "content": a.content_position.tolist(),
                "outputs": dict(a.outputs_last_tick),
                "inventory": dict(a.inventory_stock),
            }
            for a in self.agents if a.is_creator
        ]
        # 同时记录消费者侧的 ip / 活跃信息 (per-IP dashboard 用)
        self.history.setdefault("consumer_snapshots", {})[tick] = [
            {
                "id": a.id,
                "ip_id": a.ip_id,
                "active": a.active,
                "consumer_type": a.consumer_type,
            }
            for a in self.agents
            if not a.is_creator and not getattr(a, "is_event_org", False)
        ]
        # 偏好模式快照 (展示 IP 兴衰); dict-based, 仅记录活跃 IP
        self.history["pref_modes_snapshots"][tick] = {
            ip_id: coord.tolist() for ip_id, coord in self._pref_modes.items()
        }

        affiliations: dict[int, int] = {}
        threshold = self.cfg["relationship_threshold"]
        for agent in self.agents:
            if not agent.active:
                affiliations[agent.id] = -2
            elif agent.relationship:
                live = {cid: r for cid, r in agent.relationship.items()
                        if r > threshold}
                if live:
                    affiliations[agent.id] = max(live, key=live.get)
                else:
                    affiliations[agent.id] = -1
            else:
                affiliations[agent.id] = -1
        self.history["network_snapshots"][tick] = affiliations

        active_ids = [a.id for a in self.agents if a.active]
        self.history["degree_snapshots_M"][tick] = [
            self.M_net.degree(n) for n in active_ids if n in self.M_net]
        self.history["degree_snapshots_G"][tick] = [
            self.G_net.degree(n) for n in active_ids if n in self.G_net]

        # 偏好快照
        active_agents = [a for a in self.agents if a.active]
        alive_creators = [a for a in self.agents if a.creator_alive]
        consumer_prefs = (np.array([a.preference for a in active_agents])
                          if active_agents else np.empty((0, self.cfg["preference_dims"])))
        creator_contents = (np.array([a.content_position for a in alive_creators])
                            if alive_creators else np.empty((0, self.cfg["preference_dims"])))
        self.history["preference_snapshots"][tick] = {
            "consumer_mean": consumer_prefs.mean(axis=0).tolist() if len(consumer_prefs) else [],
            "consumer_std": consumer_prefs.std(axis=0).tolist() if len(consumer_prefs) else [],
            "consumer_prefs": consumer_prefs.tolist(),
            "creator_mean": creator_contents.mean(axis=0).tolist() if len(creator_contents) else [],
            "creator_contents": creator_contents.tolist(),
        }

