import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class EventOrgPhasesMixin:
    """展会方阶段 (ch09): 全局相位 / 涌现 / 决策 / 结算."""

    def _event_state(self) -> str:
        """全局活动相位 = 各 org 状态聚合 (优先级 event > rush > lull > normal).
        多 org 并存时, 任一 org event → 全局 event.
        铁拳后头部窗口 → cancelled (单独处理).
        """
        cfg = self.cfg
        if not cfg.get("event_enabled", False):
            return "normal"
        # 铁拳后头部窗口
        meta = self.history.get("crackdown_meta")
        if meta:
            t0 = meta["tick"]
            cancel_end = t0 + cfg.get("post_crackdown_event_cancelled_window", 0)
            if t0 < self.tick <= cancel_end:
                return "cancelled"
        # 多 org 聚合
        if cfg.get("event_org_enabled", False):
            if not self.event_orgs:
                return "normal"
            states = [org.current_event_state(self.tick, cfg)
                      for org in self.event_orgs]
            order = {"event": 3, "rush": 2, "lull": 1, "normal": 0}
            best = max(states, key=lambda s: order.get(s, 0))
            return best
        # 无 org 启用: 走默认日历 (向后兼容)
        period = cfg.get("event_period_default", 70)
        t = self.tick
        if t == 0:
            return "normal"
        days_into = t % period
        days_to_next = period - days_into
        if days_into == 0:
            return "event"
        if days_to_next <= cfg["event_prep_window"]:
            return "rush"
        if days_into <= cfg["event_post_lull"]:
            return "lull"
        return "normal"

    def _orgs_with_event_today(self) -> list:
        # 真实冲击: 漫展全停 (SARS/疫情期), 任何 org 今天都没活动
        if getattr(self, "_shock_event_force_skip", False):
            return []
        """本 tick 处于 event 相位的 org 列表 (agent 选择参与对象)."""
        return [org for org in self.event_orgs
                if org.current_event_state(self.tick, self.cfg) == "event"]

    def _org_emergence_phase(self):
        """办展方涌现: 当市场已经有足够创作者活跃, 某个老牌消费者可能发起办展.
        条件:
          - 现有 active org 数 < max
          - 活跃创作者数 ≥ 阈值 (说明市场有内容支撑)
          - 候选 consumer 在圈内时间 ≥ min_age (经验沉淀)
          - 候选 consumer attention 仍高 (还很投入)
          - 倾向 q_E (人际定点) 或 q_B (社交) 主导 (想把大家聚起来)
        """
        cfg = self.cfg
        if not cfg.get("event_org_enabled", False):
            return
        active_orgs = sum(1 for o in self.event_orgs if o.org_active)
        if active_orgs >= cfg.get("max_event_orgs", 3):
            return
        n_creators = len(self._alive_creators)
        if n_creators < cfg.get("org_emergence_min_creators", 30):
            return
        p = cfg.get("org_emergence_prob_per_tick", 0.0)
        if p <= 0 or self.rng.random() > p:
            return

        # 找候选: active 消费者(可含曾任 creator), 在圈年龄达标, 注意力高
        min_age = cfg.get("org_emergence_min_age", 300)
        min_attn = cfg.get("org_emergence_min_attention", 60)
        candidates = []
        for a in self._active:
            if getattr(a, "is_event_org", False): continue
            if getattr(a, "is_official", False): continue
            if a.age < min_age: continue
            if a.attention < min_attn: continue
            candidates.append(a)
        if not candidates:
            return
        # 优先 q_B/q_E 主导 (社交 / 关系导向)
        weights = []
        for a in candidates:
            qB = a.motivation_q[1] if a.is_creator else 0.25
            qE = a.motivation_q[3] if a.is_creator else 0.25
            weights.append(0.1 + qB + qE)
        weights = np.array(weights, dtype=float)
        weights = weights / weights.sum()
        founder = candidates[int(self.rng.choice(len(candidates), p=weights))]
        # 计算 offset (随机)
        period_default = cfg.get("event_period_default", 70)
        offset = int(self.rng.integers(0, period_default))
        founder.become_event_org(cfg, self.rng, cycle_offset=offset)
        self.event_orgs.append(founder)

    def _event_org_decide_phase(self):
        """每个 org 各自:
          rush 首 tick → 调价 + 决定是否办 + (按声誉) reputation 慢衰减
          每 tick → 平时成本 + 退出检查
        """
        cfg = self.cfg
        if not self.event_orgs:
            return

        # 氛围信号 (所有 org 共享)
        atmos_signal = 0.0
        h = self.history.get("G_free_supply", [])
        if len(h) > 100:
            recent = sum(h[-20:]) / 20
            older = sum(h[-100:-80]) / 20
            atmos_signal = recent - older

        rep_decay = cfg.get("org_rep_decay_per_tick", 1.0)

        for org in self.event_orgs:
            if not org.org_active:
                continue
            # 本 org 是否进入 rush 首 tick (用 org 自己日历计算)
            state_now = org.current_event_state(self.tick, cfg)
            state_prev = org.current_event_state(self.tick - 1, cfg) \
                         if self.tick > 0 else "normal"
            if state_now == "rush" and state_prev != "rush":
                org.decide_pricing(cfg, atmosphere_signal=atmos_signal,
                                    rng=self.rng)
                org.decide_hold_cycle(cfg, rng=self.rng)

            # 平时成本 + 声誉缓慢衰减
            org.org_capital -= cfg["org_ops_cost_per_tick"]
            org.org_passion -= cfg["org_passion_decay_per_tick"]
            org.org_reputation *= rep_decay

            # 破产判定: 容忍区间内继续运营, 超过 bankruptcy 永久退出
            if (org.org_passion <= 0
                    or org.org_capital < cfg.get("org_bankruptcy_threshold", -15000)):
                org.org_active = False
                org.org_passion = max(0.0, org.org_passion)

    def _event_org_settle_phase(self):
        """每个 org 各自: 自己的 event tick → 清算 revenue + 声誉更新."""
        cfg = self.cfg
        if not self.event_orgs:
            return

        # 本 tick 各 agent 在哪个 org → 用于声誉计算
        attendees_per_org: dict[int, int] = {}
        for a in self._active:
            if a._at_event and a._at_event_org_id is not None:
                attendees_per_org[a._at_event_org_id] = \
                    attendees_per_org.get(a._at_event_org_id, 0) + 1

        g_recent = (self.history["G_free_supply"][-1]
                    if self.history.get("G_free_supply") else 0.0)

        for org in self.event_orgs:
            if not org.org_active:
                continue
            # 仅在 org 自己的 event tick 清算
            if org.current_event_state(self.tick, cfg) != "event":
                continue

            venue_cost = cfg["org_event_venue_cost"]
            org.org_capital -= venue_cost
            org.org_passion -= cfg["org_event_passion_cost"]
            org.org_total_events_held += 1

            cycle_profit = org.org_cycle_revenue - venue_cost
            org.org_last_cycle_revenue = org.org_cycle_revenue
            org.org_last_cycle_profit = cycle_profit
            org.org_last_cycle_cost = venue_cost

            # q_i 加权 passion 反馈
            qA = org.motivation_q[0]
            org.org_passion += qA * cfg["org_passion_per_profit"] * cycle_profit
            q_welfare = sum(org.motivation_q[1:])
            org.org_passion += q_welfare * cfg["org_passion_per_atmosphere"] * g_recent

            # 声誉更新: 来自实际参与 + 氛围
            n_att = attendees_per_org.get(org.id, 0)
            org.org_reputation += cfg["org_rep_per_attendee"] * n_att
            org.org_reputation += cfg["org_rep_per_atmosphere"] * g_recent

            # ---- 单次塌方 (奥地利"创造性破坏"): 大亏 → 信任暴跌 ----
            collapse_ratio = cfg.get("org_collapse_loss_ratio", 0.5)
            if cycle_profit < -venue_cost * collapse_ratio:
                org.org_reputation *= cfg.get("org_collapse_rep_multiplier", 0.4)
                org.org_passion -= cfg.get("org_collapse_passion_loss", 30.0)
                org.org_total_collapses += 1

            # ---- skill 累积: 盈利 → +, 亏损 → -- (亏损惩罚更重) ----
            if cycle_profit > 0:
                org.org_skill = min(1.0, org.org_skill
                                    + cfg.get("org_skill_per_success", 0.05))
            else:
                org.org_skill = max(-0.5, org.org_skill
                                    + cfg.get("org_skill_per_failure", -0.10))

            # 重置 cycle revenue
            org.org_cycle_revenue = 0.0

            # 破产判定: 容忍区间内继续运营, 超过 bankruptcy 永久退出
            if (org.org_passion <= 0
                    or org.org_capital < cfg.get("org_bankruptcy_threshold", -15000)):
                org.org_active = False
                org.org_passion = max(0.0, org.org_passion)

