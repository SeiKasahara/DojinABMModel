import math
import numpy as np

from .base import ASSET_TYPES, PAID_TYPES, FREE_TYPES, sample_motivation_q

class EventOrgMixin:
    """展会方行为 (ch09): 起源/相位/satisficing 调价/办展决策."""
    __slots__ = ()

    def become_event_org(self, cfg: dict, rng: np.random.Generator,
                          cycle_offset: int = 0):
        """从 active consumer (可能曾是 creator) 涌现为办展方.
        现有的 consumer state (relationship, memory, attention) 都保留,
        只是新加展会方状态.
        """
        # 如果他是 creator, 先退掉
        was_creator = self.is_creator
        if was_creator:
            self.is_creator = False
            self.creator_alive = False
        # 然后跑标准 org init 流程
        self.init_as_event_org(cfg, rng, cycle_offset=cycle_offset)

    def init_as_event_org(self, cfg: dict, rng: np.random.Generator,
                          cycle_offset: int = 0):
        """ch09: 展会方起源为想做平台的同人爱好者.
        cycle_offset: 错开周期, 让不同 org 在不同 tick 办展.
        """
        self.is_event_org = True
        self.org_active = True
        self.is_creator = False
        self.org_capital = cfg["org_initial_capital"]
        self.org_passion = cfg["org_initial_passion"]
        # 素人画像: 冒险倾向 (Beta) + 起手 skill=0
        self.org_aggressiveness = float(rng.beta(
            cfg.get("org_aggressiveness_beta_a", 2.5),
            cfg.get("org_aggressiveness_beta_b", 2.0)))
        self.org_skill = cfg.get("org_initial_skill", 0.0)
        self.org_total_collapses = 0
        self.motivation_q = sample_motivation_q(rng, cfg)
        self.motivation_anchor = self.motivation_q.copy()
        self.p_ticket = cfg["org_p_ticket_init"]
        self.p_booth_base = cfg["org_p_booth_init"]
        self.org_last_cycle_revenue = 0.0
        self.org_last_cycle_cost = 0.0
        self.org_last_cycle_profit = 0.0
        self.org_total_events_held = 0
        self.org_cycle_offset = cycle_offset
        # 自主决定漫展周期 (每个 org 不同, 后续 satisficing 调)
        self.org_event_period = int(rng.integers(
            cfg.get("org_event_period_min", 50),
            cfg.get("org_event_period_max", 120) + 1))
        self.org_reputation = cfg["org_initial_reputation"]
        self.org_cycle_revenue = 0.0
        self.org_skip_next_cycle = False
        self.org_total_skipped = 0
        # IP 定位: 综合展 vs 单 IP Only 展
        if rng.random() < cfg.get("org_comprehensive_prob", 0.3):
            self.org_ip_orientation = "comprehensive"
        else:
            self.org_ip_orientation = f"only_{self.ip_id}"
        self.org_attendee_ip_counts = {}

    def current_event_state(self, tick: int, cfg: dict) -> str:
        """该展会方在 tick 处于什么相位 (考虑错开 + skip).
        返回 normal / rush / event / lull.
        展会方死了 → 永远 normal.
        """
        if not self.org_active:
            return "normal"
        if self.org_skip_next_cycle:
            # 跳过本周期: rush/event/lull 都失效, 等 event tick 过后清标记
            period = self.org_event_period
            t = tick - self.org_cycle_offset
            if t < 0:
                return "normal"
            days_into = t % period
            if days_into == 0 and t > 0:
                self.org_skip_next_cycle = False
                self.org_total_skipped += 1
            return "normal"
        period = self.org_event_period
        t = tick - self.org_cycle_offset
        if t < 0 or t == 0:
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

    def decide_pricing(self, cfg: dict, atmosphere_signal: float = 0.0,
                       rng: np.random.Generator | None = None):
        """漫展周期前满意度调价.

        三条简单规则 + 素人噪声:
          (1) 上次盈利 < 0 → 涨价; > 0 → 维持或微降
          (2) 高 q_A → 进一步推高摊位费 (从声誉投资型榨取)
              高 q_D/B/E → 控制摊位费, 保用爱发电型
          (3) 资金 (org_capital) 低 → 涨价 (生存压力推高有效折现率, ch09 §7.2)
          (4) 素人 noise: skill 低 → 调价方向噪声大 (有时反向)
          (5) aggressiveness 高 → 调整幅度放大 (爱赌大的)
        """
        if not self.is_event_org or not self.org_active:
            return
        step = cfg["org_price_adjust_step"]
        qA, qB, qD, qE = self.motivation_q
        commercial_pull = qA - 0.5 * (qB + qD + qE)  # ∈ [-1.5, 1] 商业化倾向

        # 素人噪声因子: skill=0 时 noise 最大, skill→1 时 noise 趋近 0
        noise_base = cfg.get("org_decision_noise_base", 0.40)
        noise_decay = cfg.get("org_decision_noise_skill_decay", 0.5)
        skill = getattr(self, "org_skill", 0.0)
        noise_amp = max(0.05, noise_base * (1.0 - skill * noise_decay))
        # 冒险度: 0.5=中庸, →1 调整幅度放大
        aggr = getattr(self, "org_aggressiveness", 0.5)
        amp = 0.6 + 0.8 * aggr     # ∈ [0.6, 1.4]
        eff_step = step * amp

        def _noisy_adjust(p: float, direction: float) -> float:
            """direction>0 涨, <0 降. 素人有 noise_amp 概率反向."""
            if rng is not None and float(rng.random()) < noise_amp:
                direction = -direction  # 素人手抖
            return p * (1 + direction * eff_step)

        # ---- (1) 盈亏反馈 ----
        if self.org_last_cycle_profit < 0:
            # 亏了, 倾向涨价
            self.p_ticket = _noisy_adjust(self.p_ticket, +1.0)
            self.p_booth_base = _noisy_adjust(self.p_booth_base, +1.0)
        elif self.org_last_cycle_profit > cfg["org_event_venue_cost"] * 0.5:
            # 大赚, 可降一点 (welfare-oriented) 或维持 (commercial)
            if commercial_pull < 0:
                self.p_ticket = _noisy_adjust(self.p_ticket, -0.5)
                self.p_booth_base = _noisy_adjust(self.p_booth_base, -0.5)

        # ---- (2) q_i 漂移 ----
        if commercial_pull > 0.2:
            # 商业化: 推高摊位费
            self.p_booth_base *= (1 + step * commercial_pull * 0.3)
        elif commercial_pull < -0.2:
            # 福利化: 控制摊位费, 票价也低
            self.p_booth_base *= (1 - step * abs(commercial_pull) * 0.2)
            self.p_ticket *= (1 - step * abs(commercial_pull) * 0.15)

        # ---- (3) 资金压力 ----
        if self.org_capital < cfg["org_event_venue_cost"]:
            self.p_ticket *= (1 + step * 0.5)
            self.p_booth_base *= (1 + step * 0.3)

        # ---- (4) 氛围反馈 ----
        # 上次氛围 < bar → 福利型办展方愿意提高 N_b^G 配额, 降摊位费
        if atmosphere_signal < 0 and commercial_pull < 0:
            self.p_booth_base *= (1 - step * 0.1)

        # ---- (5) 周期自主调整 (办展方自己决定下次什么时候办) ----
        # 上次大赚 → 想办更频繁 (缩短周期)
        # 上次亏损 → 拉长周期, 让市场恢复
        # 资金紧张 → 拉长周期保命
        period_step = cfg.get("org_event_period_adjust", 5)
        period_min = cfg.get("org_event_period_min", 50)
        period_max = cfg.get("org_event_period_max", 120)
        if self.org_last_cycle_profit > cfg["org_event_venue_cost"] * 0.5:
            # 大赚: 商业型加快, 福利型维持
            if commercial_pull > 0:
                self.org_event_period = max(period_min,
                                             self.org_event_period - period_step)
        elif self.org_last_cycle_profit < 0:
            # 亏损: 拉长周期等市场恢复
            self.org_event_period = min(period_max,
                                         self.org_event_period + period_step)
        if self.org_capital < cfg["org_event_venue_cost"]:
            # 资金紧张, 进一步拉长
            self.org_event_period = min(period_max,
                                         self.org_event_period + period_step)

        # 边界
        self.p_ticket = float(np.clip(self.p_ticket,
                                       cfg["org_p_ticket_min"],
                                       cfg["org_p_ticket_max"]))
        self.p_booth_base = float(np.clip(self.p_booth_base,
                                           cfg["org_p_booth_min"],
                                           cfg["org_p_booth_max"]))

    def decide_hold_cycle(self, cfg: dict,
                          rng: np.random.Generator | None = None) -> bool:
        """org 在 rush 首 tick 决定本周期是否办漫展 (素人版).
        条件: capital 足够付租金 + passion 不在崩溃边缘.
        素人决策有 noise: skill 低时可能误判 (敢办亏本展 / 怕亏放弃赚钱机会).
        高 aggressiveness → 即使危险也要试.
        """
        if not self.is_event_org or not self.org_active:
            return False
        # 客观判断
        cap_ok = self.org_capital >= cfg["org_event_venue_cost"] * 0.7
        pas_ok = self.org_passion >= cfg["org_event_passion_cost"] * 1.5
        rational = cap_ok and pas_ok
        # 素人噪声: skill 低时翻转概率高
        noise_amp = max(0.05, cfg.get("org_decision_noise_base", 0.40)
                        * (1.0 - getattr(self, "org_skill", 0.0)
                           * cfg.get("org_decision_noise_skill_decay", 0.5)))
        # aggressiveness 高 → 偏激进 (敢办), 低 → 偏保守 (倾向 skip)
        aggr = getattr(self, "org_aggressiveness", 0.5)
        # 决策 = 理性 + noise + aggr 偏置
        flip = rng is not None and float(rng.random()) < noise_amp
        bias = (aggr - 0.5) * 0.5  # ∈ [-0.25, 0.25]
        roll = (rng.random() if rng is not None else 0.5) + bias
        if flip:
            decision = not rational  # 翻转
        elif rational:
            # 客观条件允许办展时仍可能退缩
            decision = roll > 0.05
        else:
            # 客观条件不该办时, 高冒险型办展方可能硬办
            decision = roll < (aggr - 0.5) * 0.4
        if not decision:
            self.org_skip_next_cycle = True
            return False
        self.org_skip_next_cycle = False
        return True

    def booth_fee_for(self, creator_reputation: float, cfg: dict) -> float:
        """ch09 §6.3 anchor tenant: 高 θ 享受折扣."""
        if creator_reputation >= cfg["org_anchor_theta_threshold"]:
            return self.p_booth_base * (1 - cfg["org_anchor_discount"])
        return self.p_booth_base

