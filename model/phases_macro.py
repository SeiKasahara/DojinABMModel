import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class MacroPhasesMixin:
    """宏观与外生冲击: 名义收入/CPI 趋势 / 真实冲击 / 铁拳事件."""

    def _apply_macro_trend(self):
        """宏观经济趋势: 名义收入 + CPI 年度插值.
        名义收入 → 消费者名义预算 + 官方营收; CPI → 名义价格 + 成本.
        实际购买力 = 名义/CPI 自然涌现 (含通胀/通缩).
        """
        cfg = self.cfg
        if not cfg.get("enable_macro_trend", False):
            self._macro_nominal = 1.0
            self._macro_cpi = 1.0
            return
        nom = cfg.get("macro_nominal_income_yearly", [1.0])
        cpi = cfg.get("macro_cpi_yearly", [1.0])
        yr = self.tick / 365.0
        i = int(yr)
        f = yr - i

        def _interp(series):
            if i + 1 < len(series):
                return series[i] * (1 - f) + series[i + 1] * f
            return series[-1]
        self._macro_nominal = _interp(nom)
        self._macro_cpi = _interp(cpi)

    def _apply_real_shocks(self):
        """逐 tick 检查活跃的真实外生冲击事件, 聚合 multipliers.
        multiplicative: 多个 shock 同时生效时相乘 (符合现实"经济差+监管严"叠加).
        """
        # 重置默认 (中性)
        self._shock_alpha_mult = 1.0
        self._shock_budget_mult = 1.0
        self._shock_exogenous_mult = 1.0
        self._shock_collapse_mult = 1.0
        self._shock_info_flow_mult = 1.0
        self._shock_event_force_skip = False
        self._shock_force_new_ip_prob = 0.0
        self._active_shocks = []
        cfg = self.cfg
        if not cfg.get("enable_real_shocks", False):
            return
        t = self.tick
        for sh in cfg.get("real_shocks", []):
            if not (sh.get("start", 0) <= t <= sh.get("end", -1)):
                continue
            self._active_shocks.append(sh.get("name", ""))
            self._shock_alpha_mult *= sh.get("alpha_mult", 1.0)
            self._shock_budget_mult *= sh.get("budget_mult", 1.0)
            self._shock_exogenous_mult *= sh.get("exogenous_mult", 1.0)
            self._shock_collapse_mult *= sh.get("collapse_mult", 1.0)
            self._shock_info_flow_mult *= sh.get("info_flow_mult", 1.0)
            if sh.get("event_force_skip", False):
                self._shock_event_force_skip = True
            self._shock_force_new_ip_prob = max(
                self._shock_force_new_ip_prob,
                sh.get("force_new_ip_prob", 0.0))

    def _in_aftermath(self) -> bool:
        cfg = self.cfg
        if not cfg.get("crackdown_enabled", False):
            return False
        t0 = cfg["crackdown_tick"]
        dur = cfg["post_crackdown_duration"]
        return t0 < self.tick <= t0 + dur

    def _crackdown_phase(self) -> int:
        """主事件: 高 q_A 创作者 + 整圈 IP 下架 + 库存销毁 + 删帖 + 资本冻结.
        Returns: 退出的创作者数 (用于 exit_crackdown).
        """
        cfg = self.cfg
        if not cfg.get("crackdown_enabled", False):
            return 0
        if self.tick != cfg["crackdown_tick"]:
            return 0

        rng = self.rng
        n_killed_creators = 0
        affected_creator_ids = []

        # ---- 1. q_A 高的创作者按 ratio 被打 ----
        qA_thr = cfg["crackdown_target_qA_threshold"]
        kill_ratio = cfg["crackdown_target_ratio"]
        target_ips = set(cfg.get("crackdown_target_ips", []))

        for a in self.agents:
            if not a.creator_alive:
                continue
            hit = False
            # 高声誉敏感型被点名
            if a.motivation_q[0] >= qA_thr and rng.random() < kill_ratio:
                hit = True
            # 整圈下架
            if a.ip_id in target_ips:
                hit = True
            if hit:
                a.creator_alive = False
                a.active = False
                a.passion = 0.0
                n_killed_creators += 1
                affected_creator_ids.append(a.id)

        # ---- 2. 全市场付费库存销毁 + 无料部分销毁 (下架删帖) ----
        kill_paid = cfg["crackdown_kill_paid_inventory"]
        kill_free = cfg["crackdown_kill_free_inventory"]
        total_killed_inv = 0.0
        for a in self.agents:
            if not a.is_creator:
                continue
            for asset in ASSET_TYPES:
                rate = kill_paid if asset in ("paid_A", "paid_B") else kill_free
                if rate <= 0:
                    continue
                killed = a.inventory_stock[asset] * rate
                a.inventory_stock[asset] = max(0.0, a.inventory_stock[asset] - killed)
                total_killed_inv += killed
                for b in a.inventory_batches[asset]:
                    b["qty"] *= (1.0 - rate)
                a.inventory_batches[asset] = [
                    b for b in a.inventory_batches[asset] if b["qty"] > 0.01]

        # ---- 3. 消费者记忆全面削减 (大规模删帖) ----
        purge = cfg["crackdown_memory_purge_rate"]
        attn_hit = cfg["crackdown_consumer_attention_hit"]
        for a in self.agents:
            if not a.active:
                continue
            new_mem = {}
            for cid, m in a.memory.items():
                # 被下架的创作者记忆直接清零
                if cid in affected_creator_ids:
                    continue
                m2 = m * purge
                if m2 > 0.02:
                    new_mem[cid] = m2
            a.memory = new_mem
            # 消费者注意力被打击 (心灰意冷)
            a.attention = max(0.0, a.attention - attn_hit)
            if a.attention <= 0:
                a.active = False

        # ---- 4. 资本冻结 (店铺收益冻结) ----
        freeze = cfg["crackdown_capital_freeze"]
        for a in self.agents:
            if a.is_creator and a.capital_L > 0:
                a.capital_L *= (1.0 - freeze)

        # ---- 5. 记录元数据 ----
        self.history["crackdown_meta"] = {
            "tick": self.tick,
            "n_killed_creators": n_killed_creators,
            "target_ips": list(target_ips),
            "inventory_destroyed": float(total_killed_inv),
            "memory_purge_rate": purge,
            "duration": cfg["post_crackdown_duration"],
        }
        return n_killed_creators

    def _apply_aftermath_effects(self):
        """后遗症期: 付费创作者每 tick 额外热情损耗 (自我审查心理压力)."""
        cfg = self.cfg
        if not self._in_aftermath():
            return
        drain = cfg["post_crackdown_paid_passion_drain"]
        for a in self.agents:
            if not a.creator_alive:
                continue
            # 仍在做付费的人压力大
            if (a.inventory_stock["paid_A"] > 0
                    or a.inventory_stock["paid_B"] > 0):
                a.passion = max(0.0, a.passion - drain)
                if a.passion <= 0:
                    a.creator_alive = False

