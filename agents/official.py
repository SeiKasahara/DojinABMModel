import math
import numpy as np

from .base import ASSET_TYPES, PAID_TYPES, FREE_TYPES, sample_motivation_q

class OfficialMixin:
    """官方 IP 持有者行为 (ch04): 起源/support 基线/季度决策."""
    __slots__ = ()

    def init_as_official(self, cfg: dict, rng: np.random.Generator,
                         target_ip_id: int):
        """官方 IP 持有者初始化.
        与 creator 不同, 官方起源于商业实体, q_A 倾向更高 (mean ≈ 0.55).
        """
        self.is_official = True
        self.official_active = True
        self.is_creator = False
        self.is_event_org = False
        self.ip_id = target_ip_id

        # 公司 q_i: 偏 A 主导, 但允许 variance
        qA = float(np.clip(rng.normal(cfg["official_q_A_mean"],
                                       cfg["official_q_A_std"]), 0.05, 0.95))
        remain = 1.0 - qA
        raw = rng.dirichlet(np.ones(3))
        qB, qD, qE = raw * remain
        self.motivation_q = np.array([qA, qB, qD, qE], dtype=float)
        self.motivation_anchor = self.motivation_q.copy()

        self.official_capital = cfg["official_initial_capital"]
        self.official_K = cfg["official_initial_K"]

        # 初始 support_level: 在 baseline(q_A) 上加点噪声
        bl = self._support_baseline(cfg)
        self.support_level = float(np.clip(bl + rng.normal(0, 0.10), -1, 1))

        self.official_last_release_tick = 0
        self.official_next_release_tick = int(rng.integers(
            cfg["official_release_interval_min"],
            cfg["official_release_interval_max"]))
        self.official_total_releases = 0
        self.official_total_takedowns = 0
        # 商业再投资风格 (Beta 抽样): 激进 → 投入比例高, 赌大 IP; 保守 → 稳健
        self.official_reinvest_aggr = float(rng.beta(
            cfg.get("official_reinvest_beta_a", 2.0),
            cfg.get("official_reinvest_beta_b", 2.0)))
        self.official_cum_reinvest = 0.0

    def _support_baseline(self, cfg: dict) -> float:
        """商业化 q_A 决定 baseline support_level.
        线性插值: q_A=0 → +0.5 (爱好者扶持), q_A=1 → -0.6 (商业打压).
        """
        qA = float(self.motivation_q[0])
        s0 = cfg.get("official_baseline_support_at_qA0",  0.5)
        s1 = cfg.get("official_baseline_support_at_qA1", -0.6)
        return s0 + (s1 - s0) * qA

    def decide_quarterly_official(self, cfg: dict,
                                   n_same_ip_creators: int) -> dict:
        """每季 satisficing 决策 (不每 tick 优化).
        返回 dict with action flags (for model phase to act on).
        基于:
          - 营收 EMA: 跌 → 降 support (打压更狠) / 准备 release
          - K(t): 跌 → 准备 release
          - 自身 baseline + 实际反馈
        """
        actions = {"release_pulse": False, "raise_takedown": False}
        if not self.official_active:
            return actions

        # 目标 support: 朝 baseline 慢回归 + 营收反馈
        bl = self._support_baseline(cfg)
        rev_ratio = (self.official_revenue_ema
                      / max(cfg["official_ops_cost_per_tick"]
                            * cfg["official_decision_interval"], 1e-6))
        # 若营收远低于成本: 商业化倾向更强 (打压, 涨授权)
        if rev_ratio < 0.5:
            target = max(-1.0, bl - 0.2)
            actions["raise_takedown"] = True
        elif rev_ratio > 2.0 and bl < 0:
            # 大赚的商业型也可能略放松
            target = bl + 0.1
        else:
            target = bl
        # 慢调整
        self.support_level = float(np.clip(
            0.7 * self.support_level + 0.3 * target, -1, 1))
        return actions
        """org 在 rush 首 tick 决定本周期是否办漫展.
        条件: capital 足够付租金 + passion 不在崩溃边缘.
        否则 skip 本次 (可恢复, 不是永久退出).
        """
        if not self.is_event_org or not self.org_active:
            return False
        # 资金能否覆盖场地租金 (留一点周转)
        if self.org_capital < cfg["org_event_venue_cost"] * 0.7:
            self.org_skip_next_cycle = True
            return False
        # 热情太低 → 心累不想办
        if self.org_passion < cfg["org_event_passion_cost"] * 1.5:
            self.org_skip_next_cycle = True
            return False
        self.org_skip_next_cycle = False
        return True

