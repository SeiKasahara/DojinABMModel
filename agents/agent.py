"""具体 Agent 类: 组合各身份 mixin.

每个 Agent 天生是消费者; 部分人额外拥有创作者 / 展会方 / 官方身份.
状态字段集中在 __slots__ (热路径 + 省内存), 行为分散在 mixin.
"""
import math
import numpy as np

from .base import ASSET_TYPES, PAID_TYPES, FREE_TYPES, sample_motivation_q
from .consumer import ConsumerMixin
from .creator import CreatorMixin
from .event_org import EventOrgMixin
from .official import OfficialMixin


class Agent(ConsumerMixin, CreatorMixin, EventOrgMixin, OfficialMixin):
    """同人圈个体: 消费者 + 可选创作者/展会方/官方身份."""
    __slots__ = (
        # ---- identity ----
        "id", "preference", "age", "active", "birth_tick", "ip_id",
        # ---- consumer ----
        "consumer_type",
        # 4 个停留概率: 老粉/路人 × A/B (顺序遭遇时是否驻足)
        "p_stop_A_strong", "p_stop_B_strong",
        "p_stop_A_weak",   "p_stop_B_weak",
        # 漫展参与: 每人 event_goer_prob ∈ [0,1] (Beta 抽样); 每 event tick 掷骰
        "event_goer_prob", "_at_event", "_at_event_org_id",
        "budget_m", "info_wealth", "alpha_bayes", "attention",
        "relationship", "belief_rep", "memory",
        "commit_scale",  # 个体承诺敏感度 (LogNormal): 小→易上头, 大→慢热
        "consumed_paid_A_qty", "consumed_paid_B_qty", "consumed_free_qty",
        "liked_last_tick",
        # 累计购买 (用于 Ch1 末态诊断: 群体 I/II 消费 mix)
        "cum_paid_A_qty", "cum_paid_B_qty", "cum_free_qty",
        "cum_strong_visit_total", "cum_strong_visit_bought",
        # ---- creator ----
        "is_creator", "creator_alive",
        "passion", "reputation", "capital_L",
        "motivation_q", "outputs_last_tick", "interactions",
        "inventory_stock", "inventory_batches", "demand_ema",
        "last_broadcast",
        # 真实经营会计 (不被 exogenous_income 与 capital_decay 掩盖)
        # operating_margin = cum_sales_revenue - cum_printing_cost
        # cum_printing_cost 含 paid + free 全部物理印刷成本
        # (签绘/夹页/试阅本也是真金白银印的, 不是因免费就零成本)
        "cum_sales_revenue", "cum_printing_cost",
        "_gift_reward_pending", "cum_gift_reward",  # 赠予外部奖励 (本 tick 待结算 + 累计)
        # 参展节奏: q_i 加权基线 + 累计参展次数 + 末次活跃 tick (死亡时刻)
        "event_attendance_base", "events_attended_count",
        "last_alive_tick",
        # 动机内生漂移
        "motivation_anchor",                # 初始 q_i (内在底色)
        "u_A_raw_ema", "u_B_raw_ema",       # 各通道 raw 反馈追踪
        "u_D_raw_ema", "u_E_raw_ema",
        "n_reflections",                    # 已反思次数 (诊断用)
        # 报童 service level 内生 (per-creator adaptive)
        "print_margin_ema",                 # 个人 safety stock 倍率, 缺货→↑ 清仓→↓
        # 价格内生 (per-creator markup)
        "price_paid_A", "price_paid_B",     # 个人定价, 跟随市场反馈微调
        # 收入分层 (代表消费者的中国可支配收入分布)
        "income_tier",                       # "student"/"working"/"professional"
        "income_factor",                     # 相对 base_income_per_tick 的倍率
        "time_factor",                       # 时间禀赋 T_i 基线倍率 (跟收入反向: 学生高/职业党低)
        "time_availability",                 # 时间可用度 ∈(0,1], 商业/生活占用动态 (正面退坑)
        "_fatigue_pending",                  # 本 tick 过度产出疲劳 (settlement 扣精力)
        # 价格评审窗 (每 ~6 个月一次, 跟创作者实际重定价节奏对齐)
        "next_price_review_tick",
        "_stockout_window_count", "_clearance_window_count",
        # 个人产品偏好 (千人千面: paid_A/paid_B/free_A/free_B 混合比例)
        "product_affinity",
        # ---- event organizer (ch09) ----
        "is_event_org",
        "org_capital", "org_passion",
        "p_ticket", "p_booth_base",
        "org_last_cycle_revenue", "org_last_cycle_cost",
        "org_last_cycle_profit",
        "org_total_events_held", "org_active",
        "org_skip_next_cycle",              # 本周期是否跳过 (capital/passion 不济)
        "org_total_skipped",
        # multi-org: 错开周期 + 自己的声誉与 cycle revenue
        "org_cycle_offset",                 # 自己的周期偏移
        "org_event_period",                 # org 自主决定的漫展周期 (ticks)
        "org_reputation",                   # 漫展品牌声誉
        "org_cycle_revenue",                # 本 cycle 累积收入
        "org_ip_orientation",               # "comprehensive" or "only_<ip_id>"
        "org_attendee_ip_counts",           # 累计 per-IP 参与人次 (诊断 IP 隔离)
        # 奥地利学派素人办展: 冒险倾向 + 累积技能
        "org_aggressiveness",               # Beta(a,b) 抽样 ∈ [0,1]: 激进定价/规模
        "org_skill",                        # 累积式 [-1, 1+]: 单次成功 +, 失败 -; 控决策噪声
        "org_total_collapses",              # 单次塌方累计次数 (诊断)
        # ---- official IP holder (ch04) ----
        "is_official", "official_active",   # 退出后 IP 失去新内容供给
        "official_capital", "official_K",   # 资金 + 该 IP 热度
        "support_level",
        "official_last_release_tick", "official_next_release_tick",
        "official_revenue_ema",
        "official_total_releases",
        "official_total_takedowns",
        "official_reinvest_aggr",            # 商业再投资风格 (激进=投入比例高/赌大IP)
        "official_cum_reinvest",             # 累计再投资额 (诊断)
        "_content_pos_cache",       # content_position 缓存 (低 q_A 用)
        "_ip_modes_ref",            # 引用 model._pref_modes (高 q_A 动态查询)
    )

    def __init__(self, aid: int, preference: np.ndarray,
                 attention: float, cfg: dict, rng: np.random.Generator,
                 birth_tick: int = 0, ip_id: int = 0):
        self.id = aid
        self.preference = preference
        self.age = 0
        self.active = True
        self.birth_tick = birth_tick
        self.ip_id = ip_id                  # 主 IP 圈层归属

        # ---- 消费者类型 → 4 个停留概率 (老粉/路人 × A/B) ----
        # 每人在类型基线上加 ±p_stop_noise 噪声.
        ns = cfg.get("p_stop_noise_std", 0.0)
        if rng.random() < cfg["frac_type_A"]:
            self.consumer_type = "A_priority"
            self.p_stop_A_strong = float(np.clip(
                cfg["p_stop_A_strong_A_type"] + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_B_strong = float(np.clip(
                cfg["p_stop_B_strong_A_type"] + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_A_weak = float(np.clip(
                cfg["p_stop_A_weak_A_type"]   + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_B_weak = float(np.clip(
                cfg["p_stop_B_weak_A_type"]   + rng.normal(0, ns), 0.0, 1.0))
        else:
            self.consumer_type = "balanced"
            self.p_stop_A_strong = float(np.clip(
                cfg["p_stop_A_strong_B_type"] + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_B_strong = float(np.clip(
                cfg["p_stop_B_strong_B_type"] + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_A_weak = float(np.clip(
                cfg["p_stop_A_weak_B_type"]   + rng.normal(0, ns), 0.0, 1.0))
            self.p_stop_B_weak = float(np.clip(
                cfg["p_stop_B_weak_B_type"]   + rng.normal(0, ns), 0.0, 1.0))

        # 漫展参与倾向: Beta 分布 → U 型 (有人纯线上, 有人必去, 中间分散)
        self.event_goer_prob = float(rng.beta(
            cfg.get("event_goer_alpha", 0.6),
            cfg.get("event_goer_beta",  0.6)))
        self._at_event = False  # 每 event tick 在 _refill_budgets 重算
        self._at_event_org_id = None  # 本 tick 参与了哪个 org (multi-org 时)

        self.budget_m = 0.0
        self.info_wealth = rng.uniform(
            cfg["info_wealth_min"], cfg["info_wealth_max"])
        # α_Bayes = base * (1 - W_j): 信息富有者削弱先验依赖
        self.alpha_bayes = cfg["alpha_bayes_base"] * (1.0 - self.info_wealth)
        self.attention = attention

        self.relationship: dict[int, float] = {}
        self.belief_rep: dict[int, float] = {}
        self.memory: dict[int, float] = {}      # cid → 记忆强度
        # 个体 commitment 敏感度 (LogNormal): 控制承诺涌现速度的异质性
        # commit_weight = r / (commit_scale + r) ∈ [0,1] 平滑取代硬阈值
        self.commit_scale = float(rng.lognormal(
            mean=math.log(cfg.get("commit_scale_median", 0.30)),
            sigma=cfg.get("commit_scale_lognorm_std", 0.6)))
        self.consumed_paid_A_qty: dict[int, float] = {}
        self.consumed_paid_B_qty: dict[int, float] = {}
        self.consumed_free_qty: dict[int, float] = {}
        self.liked_last_tick: set[int] = set()
        self.cum_paid_A_qty: float = 0.0
        self.cum_paid_B_qty: float = 0.0
        self.cum_free_qty: float = 0.0
        # 老粉拜访留存率 (prop:commitment 代理): 走过的老粉次数 vs 实际买到的
        self.cum_strong_visit_total: int = 0
        self.cum_strong_visit_bought: int = 0

        # ---- 创作者 (默认关闭) ----
        self.is_creator = False
        self.creator_alive = False
        self.passion = 0.0
        self.reputation = 0.0
        self.capital_L = 0.0
        self.motivation_q = np.zeros(4)
        self.outputs_last_tick: dict[str, int] = {a: 0 for a in ASSET_TYPES}
        self.interactions = 0
        self.event_attendance_base = 0.0    # 创作者参展倾向 (q_i 加权)
        self.events_attended_count = 0       # 累计参展次数
        self.last_alive_tick = -1            # 末次 creator_alive=True 时的 tick
        self.motivation_anchor = np.zeros(4) # 初始 q_i 锚 (init_as_creator 时填)
        self.u_A_raw_ema = 0.0               # 各通道 raw 反馈 EMA
        self.u_B_raw_ema = 0.0
        self.u_D_raw_ema = 0.0
        self.u_E_raw_ema = 0.0
        self.n_reflections = 0
        # ---- event organizer (ch09 平台型 agent) ----
        self.is_event_org = False
        self.org_capital = 0.0
        self.org_passion = 0.0
        self.p_ticket = 0.0                  # 入场费
        self.p_booth_base = 0.0              # 基础摊位费 (高 θ 享折扣)
        self.org_last_cycle_revenue = 0.0
        self.org_last_cycle_cost = 0.0
        self.org_last_cycle_profit = 0.0
        self.org_total_events_held = 0
        self.org_active = False              # 停办则 False (永久退出)
        self.org_skip_next_cycle = False     # 本次跳过 (临时性)
        self.org_total_skipped = 0
        self.org_cycle_offset = 0
        self.org_event_period = 70
        self.org_reputation = 0.0
        self.org_cycle_revenue = 0.0
        self.org_ip_orientation = "comprehensive"
        self.org_attendee_ip_counts = {}
        # 官方 IP 持有者 (默认关闭)
        self.is_official = False
        self.official_active = False
        self.official_capital = 0.0
        self.official_K = 0.0
        self.support_level = 0.0
        self.official_last_release_tick = -1
        self.official_next_release_tick = -1
        self.official_revenue_ema = 0.0
        self.official_total_releases = 0
        self.official_total_takedowns = 0
        self.inventory_stock: dict[str, float] = {a: 0.0 for a in ASSET_TYPES}
        self.inventory_batches: dict[str, list] = {a: [] for a in ASSET_TYPES}
        self.demand_ema: dict[str, float] = {a: 1.0 for a in ASSET_TYPES}
        self.last_broadcast: str | None = None
        # 经营会计 (不受 exogenous_income / capital_decay 影响)
        self.cum_sales_revenue: float = 0.0
        self.cum_printing_cost: float = 0.0
        self._gift_reward_pending: float = 0.0
        self.cum_gift_reward: float = 0.0
        # ---- 内生 newsvendor margin (creator 起就有, 用 cfg 默认值初始化) ----
        self.print_margin_ema = cfg.get("print_qty_base_margin", 0.20)
        # ---- 内生 per-creator 价格 (大方差: 声望/页数/印量差异) ----
        init_std = cfg.get("price_initial_std", 0.30)
        self.price_paid_A = max(0.5, float(cfg["price_paid_A"]) * (
            1.0 + rng.normal(0, init_std)))
        self.price_paid_B = max(0.3, float(cfg["price_paid_B"]) * (
            1.0 + rng.normal(0, init_std)))
        # 价格评审节奏: 半年 ± 1 月一次, 个体错开
        period = cfg.get("price_review_period_ticks", 180)
        period_std = cfg.get("price_review_period_std", 30)
        self.next_price_review_tick = int(rng.integers(
            max(1, period - period_std), period + period_std + 1))
        self._stockout_window_count = 0
        self._clearance_window_count = 0
        # 产品组合偏好 (paid_A/paid_B/free_A/free_B):
        # Dirichlet α=1 → uniform on simplex, 比例任意但不集中极端单选
        # 千人千面 = 比例非常不同, 不等于"只做 1 种"
        prod_alpha = cfg.get("product_affinity_alpha", 1.0)
        self.product_affinity = rng.dirichlet(np.full(4, prod_alpha))
        # ---- 收入分层 (consumer / 中国可支配收入参考) ----
        # 城镇可支配 ~4500 RMB/月, 学生 ~1500, 在职 ~5000, 高薪 ~12000
        # 同人占可支配 5-15% → 月余 75-1800 RMB
        # 取 base_income_per_tick 为"中位在职"基准, 用 income_factor 缩放
        r = rng.random()
        s_frac = cfg.get("income_frac_student", 0.55)
        w_frac = cfg.get("income_frac_working", 0.35)
        # 时间禀赋 T_i 跟收入分层【反向】挂钩 (ch02 §producer-投资组合 时间约束):
        # 学生时间多钱少, 职业党钱多时间少. time_factor = 相对中位在职的可投入时间倍数.
        if r < s_frac:
            self.income_tier = "student"
            self.income_factor = float(np.clip(rng.normal(
                cfg.get("income_factor_student", 0.30),
                cfg.get("income_factor_student_std", 0.10)), 0.05, 1.0))
            self.time_factor = float(np.clip(rng.normal(
                cfg.get("time_factor_student", 1.80),
                cfg.get("time_factor_student_std", 0.40)), 0.5, 4.0))
        elif r < s_frac + w_frac:
            self.income_tier = "working"
            self.income_factor = float(np.clip(rng.normal(
                cfg.get("income_factor_working", 1.00),
                cfg.get("income_factor_working_std", 0.25)), 0.2, 3.0))
            self.time_factor = float(np.clip(rng.normal(
                cfg.get("time_factor_working", 1.00),
                cfg.get("time_factor_working_std", 0.25)), 0.2, 3.0))
        else:
            self.income_tier = "professional"
            self.income_factor = float(np.clip(rng.normal(
                cfg.get("income_factor_professional", 2.40),
                cfg.get("income_factor_professional_std", 0.60)), 0.5, 6.0))
            self.time_factor = float(np.clip(rng.normal(
                cfg.get("time_factor_professional", 0.50),
                cfg.get("time_factor_professional_std", 0.15)), 0.15, 1.5))
        # 时间可用度初始满档 (后续被商业/生活占用动态压低再恢复)
        self.time_availability = 1.0
        self._fatigue_pending = 0.0
        # 缓存 content_position (低 q_A creator 永久缓存)
        self._content_pos_cache: np.ndarray | None = None
        # 高 q_A 用动态 IP 中心查询 (由 model 在 become_creator 时挂载)
        self._ip_modes_ref: dict | None = None

    @property
    def content_position(self) -> np.ndarray:
        """内容坐标 = (1 - q_A) × 个人偏好 + q_A × 市场中心.

        - 低 q_A creator: 中心权重小, 偏个人风格, 永久缓存
        - 高 q_A creator: 中心权重大, 跟随 IP 中心动态漂移 (迎合受众)
          中心从 model._pref_modes[ip_id] 实时读取, _drift_preference_modes
          会让 IP 中心慢漂, 高 q_A creator content position 跟着漂
        """
        if not self.is_creator:
            if self._content_pos_cache is None:
                self._content_pos_cache = self.preference.copy()
            return self._content_pos_cache
        pull = float(self.motivation_q[0])
        # 取当前 IP 中心: 优先从挂载的 _ip_modes_ref 取实时值
        if self._ip_modes_ref is not None and self.ip_id in self._ip_modes_ref:
            center = self._ip_modes_ref[self.ip_id]
        else:
            center = 0.5  # fallback
        # 高 q_A creator: 每次重算 (内容随市场漂); 低 q_A: 缓存即可
        if pull >= 0.40:
            return (1 - pull) * self.preference + pull * center
        if self._content_pos_cache is None:
            self._content_pos_cache = (1 - pull) * self.preference + pull * center
        return self._content_pos_cache

    def _invalidate_content_cache(self):
        self._content_pos_cache = None

