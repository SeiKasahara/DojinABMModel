import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class LifecyclePhasesMixin:
    """个体生命周期: 塌方 / 被动回响 / 外生收入 / 清仓 / 生活事件 / 进出."""

    def _collapse_check(self):
        """p_collapse 触发: 声誉削减 + 通过 u_A 通道扣减热情 (高 q_A 更敏感).
        铁拳后遗症期: 概率放大 (风声鹤唳).
        """
        cfg = self.cfg
        p = cfg["p_collapse"] * self._shock_collapse_mult
        if self._in_aftermath():
            p *= cfg.get("post_crackdown_collapse_amplifier", 1.0)
        n_died_collapse = 0
        for cr in list(self._alive_creators):
            if self.rng.random() >= p:
                continue
            old_rep = cr.reputation
            cr.reputation *= cfg["collapse_rep_retain"]
            qA = cr.motivation_q[0]
            scale = 0.25 + 0.75 * qA
            cr.passion = max(0.0,
                             cr.passion - cfg["collapse_passion_hit"] * scale)
            if cr.passion <= 0:
                cr.creator_alive = False
                n_died_collapse += 1

            # BFS 传染 (沿 M 网络)
            visited = {cr.id}
            frontier = {cr.id}
            n_affected = 0
            for depth in range(1, cfg["collapse_contagion_hops"] + 1):
                next_front = set()
                for nid in frontier:
                    if nid not in self.M_net:
                        continue
                    for nb in self.M_net.neighbors(nid):
                        if nb in visited:
                            continue
                        visited.add(nb)
                        nb_agent = self.agents[nb]
                        if nb_agent.creator_alive:
                            decay = 1.0 / depth
                            nb_qA = nb_agent.motivation_q[0]
                            nb_scale = 0.25 + 0.75 * nb_qA
                            nb_agent.passion = max(
                                0.0, nb_agent.passion
                                - cfg["collapse_contagion_passion"] * decay * nb_scale)
                            nb_agent.reputation *= (
                                1 - (1 - cfg["collapse_contagion_rep_factor"]) * decay)
                            if nb_agent.passion <= 0:
                                nb_agent.creator_alive = False
                                n_died_collapse += 1
                            n_affected += 1
                        next_front.add(nb)
                frontier = next_front

            self.history["crisis_events"].append({
                "tick": self.tick + 1,
                "creator_id": cr.id,
                "old_rep": old_rep,
                "new_rep": cr.reputation,
                "n_affected": n_affected,
            })
        self._n_exit_collapse_this_tick = n_died_collapse

    def _passive_recovery_phase(self) -> int:
        """退创创作者: 老作品被动回响 → 慢回升; 超过阈值则回坑."""
        cfg = self.cfg
        n_returns = 0
        for a in self._ever_creators:
            if not a.creator_alive and a.active:
                if a.passive_recovery(cfg):
                    n_returns += 1
        return n_returns

    def _exogenous_income_phase(self):
        """每 tick 给活着的创作者外生补贴 (打工/家人/灵感等).
        按 income_tier 异质: 学生少, 在职中, 高薪多. 不抹平本质亏损 (debt_signal
        改用 operating_margin), 只反映"创作者也有日常收入维持基本盘"的现实.
        """
        cfg = self.cfg
        p = cfg["exogenous_income_prob"]
        lo = cfg["exogenous_income_min"]
        hi = cfg["exogenous_income_max"]
        for a in self._ever_creators:
            if not a.active:
                continue
            if self.rng.random() < p:
                factor = (getattr(a, "income_factor", 1.0)
                          * self._shock_exogenous_mult)
                a.capital_L += self.rng.uniform(lo, hi) * factor

    def _inventory_clearance_phase(self) -> tuple[float, float]:
        """库存批次老化 + 超期清仓 (报童的滞销代价).
        清仓量经 u_A 通道扣热情 (高 q_A 创作者更痛).
        同时给 creator 报童 margin_ema 反馈:
          - 清仓发生 → margin↓ (止损)
          - 库存接近 0 + demand_ema 高 → 缺货信号 → margin↑
        Returns: (total_cleared_qty, total_passion_loss)
        """
        cfg = self.cfg
        total_cleared = 0.0
        total_loss = 0.0
        for a in self._ever_creators:
            cleared, hit = a.age_and_clear_inventory(cfg)
            total_cleared += cleared
            if hit > 0 and a.creator_alive:
                a.passion = max(0.0, a.passion - hit)
                total_loss += hit
                if a.passion <= 0:
                    a.creator_alive = False
            # 报童 margin + 价格 反馈 (仅活着 creator)
            if a.creator_alive:
                paid_inv = (a.inventory_stock.get("paid_A", 0.0)
                            + a.inventory_stock.get("paid_B", 0.0))
                paid_demand = (a.demand_ema.get("paid_A", 0.0)
                               + a.demand_ema.get("paid_B", 0.0))
                stockout_sig = (paid_inv < 0.5 and paid_demand > 1.0)
                clearance_sig = cleared > 0
                # margin 每 tick 微调 (产能决策本就周更)
                a.update_print_margin(cfg, stockout_sig, clearance_sig)
                # 价格信号入 6 个月评审窗口
                a.accumulate_signals(stockout_sig, clearance_sig)
                a.maybe_review_pricing(cfg, self.tick, self.rng)
        return total_cleared, total_loss

    def _life_event_phase(self):
        """生活事件随机退坑 (毕业/工作/搬家等), 外生退坑."""
        cfg = self.cfg
        p = cfg.get("life_event_quit_prob", 0.0)
        self._n_exit_life_this_tick = 0
        if p <= 0:
            return
        for a in self._active:
            if self.rng.random() < p:
                a.active = False
                if a.is_creator:
                    a.creator_alive = False
                self._n_exit_life_this_tick += 1

    def _decay_inventory_and_collab(self):
        """库存轻微长期衰减 (老作品光环褪色) + 合作边权衰减.
        主要的清理由 _inventory_clearance_phase 完成 (报童式 hard cutoff).
        """
        cfg = self.cfg
        decay = cfg["inventory_decay"]
        if decay < 1.0:
            for a in self._ever_creators:
                for k in ASSET_TYPES:
                    a.inventory_stock[k] *= decay
                    for b in a.inventory_batches[k]:
                        b["qty"] *= decay
                    a.inventory_batches[k] = [
                        b for b in a.inventory_batches[k] if b["qty"] > 0.01]

        if cfg.get("collab_enabled", False):
            edge_decay = cfg["collab_edge_decay"]
            min_w = cfg["collab_min_weight"]
            to_remove = []
            for u, v, d in self.C_net.edges(data=True):
                d["weight"] = d.get("weight", 1.0) * edge_decay
                if d["weight"] < min_w:
                    to_remove.append((u, v))
            self.C_net.remove_edges_from(to_remove)

    def _exit_entry_phase(self):
        cfg = self.cfg
        active_before = sum(1 for a in self._scan if a.active)

        # 消费者 → 创作者 转化
        new_creators = 0
        for a in self._active:
            if a.is_creator:
                continue
            if getattr(a, "is_event_org", False) or getattr(a, "is_official", False):
                continue
            if a.attention < cfg["creator_conversion_min_attention"]:
                continue
            p = (cfg["creator_conversion_prob_per_tick"]
                 + cfg["creator_conversion_age_factor"] * a.age)
            if self.rng.random() < p:
                a._ip_modes_ref = self._pref_modes
                a.become_creator(
                    passion=self.rng.uniform(
                        cfg["new_creator_passion_min"],
                        cfg["new_creator_passion_max"]),
                    capital=self.rng.uniform(
                        cfg["new_creator_capital_min"],
                        cfg["new_creator_capital_max"]),
                    motivation_q=sample_motivation_q(self.rng, cfg),
                    birth_tick=self.tick + 1,
                )
                if a.id not in self.C_net:
                    self.C_net.add_node(a.id)
                new_creators += 1

        # 新消费者进入 (第一性 per-IP Bass):
        # rate_i = (α + β·N_i) × (K_i / K_base)^γ × max(0, 1 - N_i/M_i)
        # K 主导新人吸引 (作品热度); N_i/M_i 自然饱和 (不能超 niche)
        # "作品不可能常青" 由 K_i 自然衰减体现 (K↓ → rate↓ 即使 N_i<<M_i)
        alpha = cfg.get("bass_innovation", 0.05) * self._shock_alpha_mult
        beta = cfg.get("bass_imitation_per_active", 0.0015) * self._shock_alpha_mult
        K_base = cfg.get("bass_K_baseline", 50.0)
        K_gamma = cfg.get("ip_K_gamma", 1.0)
        M_floor = cfg.get("ip_M_floor", 50.0)
        M_amp = cfg.get("ip_M_amp", 300.0)
        aftermath_mult = (cfg.get("post_crackdown_entry_factor", 1.0)
                          if self._in_aftermath() else 1.0)

        N_by_ip: dict[int, int] = {}
        for a in self._active:
            if not (getattr(a, "is_event_org", False)
                    or getattr(a, "is_official", False)):
                N_by_ip[a.ip_id] = N_by_ip.get(a.ip_id, 0) + 1
        # 取每 IP 的最大 K (多官方 → 取主导者)
        K_by_ip: dict[int, float] = {}
        for off in self.officials:
            if off.ip_id in self._pref_modes:
                K_by_ip[off.ip_id] = max(K_by_ip.get(off.ip_id, 0.0),
                                          off.official_K)

        new_consumers = 0
        for ip_id in self._pref_modes:
            N_i = N_by_ip.get(ip_id, 0)
            K_i = K_by_ip.get(ip_id, 0.0)
            niche = self._ip_niche.get(ip_id, 1.0)
            M_i = M_floor + M_amp * niche
            saturation_i = max(0.0, 1.0 - N_i / max(M_i, 1.0))
            K_factor = (max(K_i, 0.0) / K_base) ** K_gamma
            rate_i = ((alpha + beta * N_i) * K_factor
                      * saturation_i * aftermath_mult)
            if rate_i <= 0:
                continue
            n_new_ip = self.rng.poisson(rate_i)
            if n_new_ip > 0:
                new_consumers += self._add_consumers_to_ip(n_new_ip, ip_id)

        # 兼容旧 baseline 注入 (创新者率)
        if cfg.get("lambda_entry_consumer", 0) > 0:
            extra = self.rng.poisson(cfg["lambda_entry_consumer"] * aftermath_mult * 0.3)
            new_consumers += self._add_consumers(extra)

        active_after = sum(1 for a in self._scan if a.active)
        # 流出数 = 衰减前活跃 - 衰减后活跃 (不含新增)
        quit_count = max(0, active_before - (active_after - new_consumers))
        return new_creators, new_consumers, quit_count

    def _add_consumers_to_ip(self, n: int, target_ip: int) -> int:
        """跟 _add_consumers 一样, 但强制 ip_id = target_ip (Bass per-IP 入坑)."""
        if n <= 0:
            return 0
        cfg = self.cfg
        dims = cfg["preference_dims"]
        center = self._pref_modes[target_ip]
        alive_cr = self._alive_creators
        active_pool = [a.id for a in self._active]
        for _ in range(n):
            new_id = len(self.agents)
            pref = center + self.rng.normal(
                0, cfg["preference_mode_std"], size=dims)
            pref = np.clip(pref, 0.0, 1.0)
            agent = Agent(
                aid=new_id, preference=pref,
                attention=self.rng.uniform(
                    cfg["new_consumer_attention_min"],
                    cfg["new_consumer_attention_max"]),
                cfg=cfg, rng=self.rng, birth_tick=self.tick + 1,
                ip_id=target_ip,
            )
            self.agents.append(agent)
            self._scan.append(agent)
            self.M_net.add_node(new_id)
            self.G_net.add_node(new_id)
            if alive_cr:
                degs = np.array(
                    [self.M_net.degree(a.id) + 1 + a.reputation
                     for a in alive_cr], dtype=float)
                probs = degs / degs.sum()
                k_M = min(cfg["new_consumer_M_edges"], len(alive_cr))
                targets = self.rng.choice(
                    [a.id for a in alive_cr], size=k_M,
                    replace=False, p=probs)
                for t in targets:
                    self.M_net.add_edge(new_id, int(t))
                    agent.relationship[int(t)] = cfg["relationship_init_on_discover"]
                    agent.memory[int(t)] = cfg["memory_initial"] * 0.8
            if active_pool:
                n_rand = max(1, int(self.rng.binomial(
                    cfg["new_consumer_G_edges"], cfg["G_s_rand"])))
                rand_t = self.rng.choice(
                    active_pool, size=min(n_rand, len(active_pool)), replace=False)
                for t in rand_t:
                    self.G_net.add_edge(new_id, int(t))
            active_pool.append(new_id)
        return n

    def _add_consumers(self, n: int) -> int:
        if n <= 0:
            return 0
        cfg = self.cfg
        # 创作者按声誉加权 (优先连接)
        alive_cr = self._alive_creators
        active_others = [a for a in self._active if not a.creator_alive]
        active_pool = [a.id for a in self._active]

        for _ in range(n):
            new_id = len(self.agents)
            pref, ip = self._sample_preference()
            agent = Agent(
                aid=new_id,
                preference=pref,
                attention=self.rng.uniform(
                    cfg["new_consumer_attention_min"],
                    cfg["new_consumer_attention_max"]),
                cfg=cfg, rng=self.rng, birth_tick=self.tick + 1, ip_id=ip,
            )
            self.agents.append(agent)
            self._scan.append(agent)
            self.M_net.add_node(new_id)
            self.G_net.add_node(new_id)

            # ---- M 网络: BA 优先连接 (按度+声誉) ----
            if alive_cr:
                degs = np.array(
                    [self.M_net.degree(a.id) + 1 + a.reputation
                     for a in alive_cr], dtype=float)
                probs = degs / degs.sum()
                k_M = min(cfg["new_consumer_M_edges"], len(alive_cr))
                targets = self.rng.choice(
                    [a.id for a in alive_cr],
                    size=k_M, replace=False, p=probs)
                for t in targets:
                    self.M_net.add_edge(new_id, int(t))
                    agent.relationship[int(t)] = cfg["relationship_init_on_discover"]
                    # 入网即建立初始记忆 (关注 = 知道)
                    agent.memory[int(t)] = cfg["memory_initial"] * 0.8
                # 三元闭包
                if self.rng.random() < cfg["p_tri_market"]:
                    for t in targets:
                        nbs = list(self.M_net.neighbors(int(t)))
                        if nbs:
                            extra = int(self.rng.choice(nbs))
                            if extra != new_id:
                                self.M_net.add_edge(new_id, extra)
                                break

            # ---- G 网络: Jackson-Rogers (随机 + 朋友圈) ----
            if active_others or alive_cr:
                pool = active_pool
                if pool:
                    # 随机遇见
                    n_rand = max(1, int(self.rng.binomial(
                        cfg["new_consumer_G_edges"], cfg["G_s_rand"])))
                    rand_t = self.rng.choice(pool, size=min(n_rand, len(pool)),
                                             replace=False)
                    for t in rand_t:
                        self.G_net.add_edge(new_id, int(t))
                        # 互惠
                        if self.rng.random() < cfg["p_reciprocity"]:
                            self.G_net.add_edge(int(t), new_id)
                    # 朋友圈搜索
                    friends = list(self.G_net.neighbors(new_id))
                    n_friend = cfg["new_consumer_G_edges"] - len(rand_t)
                    if friends and n_friend > 0:
                        fof_pool = set()
                        for f in friends:
                            fof_pool |= set(self.G_net.neighbors(f))
                        fof_pool -= {new_id} | set(friends)
                        if fof_pool:
                            fof_list = list(fof_pool)
                            picks = self.rng.choice(
                                fof_list,
                                size=min(n_friend, len(fof_list)),
                                replace=False)
                            for t in picks:
                                self.G_net.add_edge(new_id, int(t))
            active_pool.append(new_id)

        return n

