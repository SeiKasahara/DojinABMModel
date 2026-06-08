import math
import numpy as np

from .base import ASSET_TYPES, PAID_TYPES, FREE_TYPES, sample_motivation_q

class ConsumerMixin:
    """消费者行为: 注意力停时 + 印象贝叶斯漂移."""
    __slots__ = ()

    def update_attention(self, decay: float, boost: float, n_consumed: int,
                         cap: float = 1e9):
        if not self.active:
            return
        self.attention = min(cap, self.attention + (-decay + boost * n_consumed))
        self.age += 1
        if self.attention <= 0:
            self.attention = 0.0
            self.active = False

    def update_belief(self, creator_id: int, signal_rep: float,
                      skepticism: float = 0.0):
        """印象朝信号慢慢漂. skepticism ∈ [0,1] 减慢学习.

        impression ← impression + lr · (signal - impression)
        lr = (1 - α_base) · (1 - skepticism)

        当 y > 0 (大家都为补贴 po) → skepticism 上升 → 学得慢 → 信号被打折.
        ch3 §3.2.3 的 σ_s² 通胀效应作为聚合后果浮现, 而不被 agent 内部计算.
        """
        prior = self.belief_rep.get(creator_id, signal_rep)
        lr = (1.0 - self.alpha_bayes) * max(0.0, 1.0 - skepticism)
        self.belief_rep[creator_id] = prior + lr * (signal_rep - prior)

