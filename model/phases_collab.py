import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class CollabPhasesMixin:
    """创作者合作网与同人社团生命周期."""

    def _collaboration_phase(self) -> int:
        """创作者合作: 内容相近 + 既有合作 → 联动/合志/二创.
        合作经 u_E 通道给热情加成, 双方声誉小幅增长.
        """
        cfg = self.cfg
        if not cfg.get("collab_enabled", False):
            return 0
        alive = self._alive_creators
        if len(alive) < 2:
            return 0

        n_pairs = self.rng.poisson(cfg["lambda_collab_per_tick"])
        if n_pairs == 0:
            return 0

        n_done = 0
        for _ in range(int(n_pairs)):
            initiator = alive[int(self.rng.integers(0, len(alive)))]
            others = [c for c in alive if c.id != initiator.id]
            if not others:
                continue

            # 权重 = exp(-coef · 内容距离) · (1 + 既有合作系数)
            weights = []
            init_pos = initiator.content_position
            for c in others:
                _diff = init_pos - c.content_position
                d = math.sqrt(float(_diff @ _diff))
                w = math.exp(-cfg["collab_dist_coef"] * d)
                if self.C_net.has_edge(initiator.id, c.id):
                    w *= cfg["collab_preferential_factor"]
                weights.append(w)
            weights = np.array(weights)
            if weights.sum() <= 0:
                continue
            probs = weights / weights.sum()
            partner = others[int(self.rng.choice(len(others), p=probs))]

            # 加 / 强化边
            if self.C_net.has_edge(initiator.id, partner.id):
                self.C_net[initiator.id][partner.id]["weight"] += 1.0
            else:
                if initiator.id not in self.C_net:
                    self.C_net.add_node(initiator.id)
                if partner.id not in self.C_net:
                    self.C_net.add_node(partner.id)
                self.C_net.add_edge(initiator.id, partner.id, weight=1.0)

            # 双方热情加成 (经 q_E 通道)
            boost = cfg["collab_passion_boost"]
            initiator.passion += boost * initiator.motivation_q[3]
            partner.passion += boost * partner.motivation_q[3]
            # 双方声誉小幅提升
            rb = cfg["collab_rep_boost"]
            initiator.reputation += rb
            partner.reputation += rb
            n_done += 1

            # 同人社团涌现 / 加入: 累积合作 ≥ 阈值
            if cfg.get("studio_enabled", False):
                edge_w = self.C_net[initiator.id][partner.id]["weight"]
                if edge_w >= cfg.get("studio_form_threshold", 3):
                    self._try_form_or_join_studio(initiator, partner)
                # 给所在社团品牌打 tick
                self._accrue_studio_brand(initiator.id, partner.id, cfg)

        return n_done

    def _try_form_or_join_studio(self, c1, c2):
        """合作 ≥ threshold 触发. 4 种情况:
          - 两人都没社团 → 新建
          - 仅 c1 在社团 → c2 加入 (若未满)
          - 仅 c2 在社团 → c1 加入 (若未满)
          - 两人都在同社团 → 跳过
          - 两人在不同社团 → 跳过 (不合并, 保留两个组织)
        """
        cfg = self.cfg
        s1 = self.studio_of.get(c1.id)
        s2 = self.studio_of.get(c2.id)
        max_n = cfg.get("studio_max_members", 5)
        if s1 is None and s2 is None:
            new_idx = len(self.studios)
            self.studios.append({
                "id": new_idx,
                "members": {c1.id, c2.id},
                "brand": cfg.get("studio_initial_brand", 3.0),
                "formation_tick": self.tick,
                "active": True,
                "dissolved_tick": None,
            })
            self.studio_of[c1.id] = new_idx
            self.studio_of[c2.id] = new_idx
        elif s1 is not None and s2 is None:
            st = self.studios[s1]
            if st["active"] and len(st["members"]) < max_n:
                st["members"].add(c2.id)
                self.studio_of[c2.id] = s1
        elif s2 is not None and s1 is None:
            st = self.studios[s2]
            if st["active"] and len(st["members"]) < max_n:
                st["members"].add(c1.id)
                self.studio_of[c1.id] = s2

    def _accrue_studio_brand(self, cid1, cid2, cfg):
        """合作发生 → 若在同社团, 品牌效应+."""
        s1 = self.studio_of.get(cid1)
        s2 = self.studio_of.get(cid2)
        if s1 is not None and s1 == s2 and self.studios[s1]["active"]:
            self.studios[s1]["brand"] += cfg.get("studio_brand_per_collab", 1.0)

    def _studio_lifecycle_phase(self):
        """每 tick: 品牌效应衰减 + 成员声誉分红 + 死亡解散."""
        cfg = self.cfg
        if not cfg.get("studio_enabled", False) or not self.studios:
            return
        decay = cfg.get("studio_brand_per_tick_decay", 0.999)
        rep_share = cfg.get("studio_member_rep_share", 0.0)
        pas_share = cfg.get("studio_member_passion_share", 0.0)
        diss_thr = cfg.get("studio_dissolve_brand_threshold", 5.0)
        for st in self.studios:
            if not st["active"]:
                continue
            # 清死去成员
            alive_members = {cid for cid in st["members"]
                             if self.agents[cid].creator_alive}
            st["members"] = alive_members
            # brand 衰减
            st["brand"] *= decay
            # 成员人数 < 2 或 brand < 阈值 → 解散
            if len(alive_members) < 2 or st["brand"] < diss_thr:
                st["active"] = False
                st["dissolved_tick"] = self.tick
                for cid in alive_members:
                    self.studio_of.pop(cid, None)
                continue
            # 给成员分红 (rep + passion, 按 brand 强度)
            scale = st["brand"]
            for cid in alive_members:
                ag = self.agents[cid]
                ag.reputation += rep_share * scale * 0.01
                ag.passion += pas_share * scale * 0.01

