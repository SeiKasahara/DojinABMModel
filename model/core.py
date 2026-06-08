import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class CoreMixin:
    """引擎核心: 初始化 / 每 tick 演化编排 (step) / 缓存 / 主循环."""

    def __init__(self, config: dict):
        self.cfg = config
        self.rng = np.random.default_rng(config.get("random_seed"))
        # stdlib random 实例 (用 numpy seed 派生, hot 路径上 sample/choices 比 np 快 10×+)
        self.py_rng = random.Random(int(self.rng.integers(0, 2**31)))
        self.tick = 0

        self.agents: list[Agent] = []
        self.M_net: nx.Graph | None = None       # 市场网络
        self.G_net: nx.Graph | None = None       # 无料网络
        self.C_net: nx.Graph | None = None       # 创作者合作网络
        self._current_event_state = "normal"     # 当前活动相位
        self.event_orgs: list[Agent] = []        # ch09 展会方 (可多个并存)
        self.officials: list[Agent] = []         # ch04 官方 IP 持有者 (每 IP 一个)
        # 同人社团: 重复合作 dyad 升格而成
        # 每个 studio = dict(id, members:set[creator_id], brand, formation_tick, active)
        self.studios: list[dict] = []
        self.studio_of: dict[int, int] = {}      # creator_id → studio_idx
        # 宏观经济趋势 (名义收入 + CPI, 默认中性)
        self._macro_nominal = 1.0
        self._macro_cpi = 1.0
        # 真实外生冲击 multipliers (默认中性 1.0)
        self._shock_alpha_mult = 1.0
        self._shock_budget_mult = 1.0
        self._shock_exogenous_mult = 1.0
        self._shock_collapse_mult = 1.0
        self._shock_info_flow_mult = 1.0
        self._shock_event_force_skip = False
        self._shock_force_new_ip_prob = 0.0
        self._active_shocks: list[str] = []  # 当前 tick 活跃 shock 名 (诊断用)
        # per-tick caches (避免 hot loops 扫遍历史死人)
        self._active: list[Agent] = []
        self._alive_creators: list[Agent] = []
        self._ever_creators: list[Agent] = []
        # 增量扫描集: active + 所有 creator + official + org (剔除永久死消费者).
        # 死消费者 (attention 耗尽退坑, 永不复活) 移出每 tick 扫描, 但保留在
        # self.agents 供 cid 索引 + 末态分析. 大幅减少 hot-loop 遍历量.
        self._scan: list[Agent] = []

        self.history: dict = {
            "tick": [],
            "active_agents": [], "alive_creators": [],
            "retired_consuming": [], "retired_quit": [],
            "new_creators_tick": [], "new_consumers_tick": [],
            "quit_agents_tick": [],
            "total_agents": [],
            # 创作者状态
            "avg_passion": [], "avg_reputation": [],
            "max_reputation": [], "avg_capital": [],
            # 消费者状态
            "avg_attention": [], "avg_budget_left": [],
            "n_active_relationships": [],
            # 经济流量
            "total_revenue": [], "total_profit": [],
            "n_paid_A": [], "n_paid_B": [],
            "n_free_A": [], "n_free_B": [],
            # 不可能三角
            "B_commercial": [], "G_free_supply": [], "E_newcomer_access": [],
            # 动机混合
            "avg_q_A": [], "avg_q_B": [], "avg_q_D": [], "avg_q_E": [],
            # 承诺消费监测
            "n_relationship_breaks": [],
            # 长尾 / 活动 / 漂移 / 合作
            "total_inventory": [],
            "event_state_per_tick": [],
            "n_collabs_tick": [],
            "n_collab_edges": [],
            "pref_modes_snapshots": {},
            # 新洞察 tracking
            "cross_ip_revenue": [],
            "intra_ip_revenue": [],
            "exit_collapse_tick": [],
            "exit_passion_tick": [],
            "exit_attention_tick": [],
            "exit_life_tick": [],
            "exit_crackdown_tick": [],
            "in_aftermath": [],            # bool flag per tick
            "consumer_birth_death": [],
            "crackdown_meta": None,        # dict with event details
            # 事件
            "crisis_events": [],
            # 快照
            "creator_snapshots": {}, "network_snapshots": {},
            "degree_snapshots_M": {}, "degree_snapshots_G": {},
            "preference_snapshots": {},
        }

        self._init_agents()
        self._init_networks()
        self._save_snapshot()

    def _sample_preference(self) -> tuple[np.ndarray, int]:
        """多峰分布偏好 = IP 圈层: 返回 (preference, ip_id).

        mode_idx 即 ip_id — 个体的主要 IP 归属.
        若已有 official 注入, 按 IP 热度 K 加权抽样
        (高 K 的 IP 更容易吸引新人; 死 IP 几乎不进新人).
        """
        cfg = self.cfg
        dims = cfg["preference_dims"]
        active_ips = list(self._pref_modes.keys())
        if not active_ips:
            # 万一所有 IP 都死了, 返回坐标中心
            return np.full(dims, 0.5), 0
        # K-加权: 优先抽到高 K IP (新人入坑倾向)
        if cfg.get("official_enabled", False) and self.officials:
            ip_K_max = {}
            for off in self.officials:
                if off.ip_id in self._pref_modes:
                    ip_K_max[off.ip_id] = max(
                        ip_K_max.get(off.ip_id, 0.0), off.official_K)
            weights = np.array(
                [max(0.01, ip_K_max.get(ip, 0.01)) for ip in active_ips],
                dtype=float)
            if weights.sum() > 0:
                weights = weights / weights.sum()
                mode_idx = int(self.rng.choice(active_ips, p=weights))
            else:
                mode_idx = int(self.rng.choice(active_ips))
        else:
            mode_idx = int(self.rng.choice(active_ips))
        center = self._pref_modes[mode_idx]
        pref = center + self.rng.normal(0, cfg["preference_mode_std"], size=dims)
        return np.clip(pref, 0.0, 1.0), mode_idx

    @property
    def _n_pref_modes(self) -> int:
        """活跃 IP 数 (dict-based, 可生灭)."""
        return len(self._pref_modes)

    def _init_agents(self):
        cfg = self.cfg
        n = cfg["num_agents"]
        n_creators = int(n * cfg["initial_creator_fraction"])
        dims = cfg["preference_dims"]

        # IP 圈层: dict-based, 可生灭 (ip_id 单调递增, 不重用)
        self._pref_modes: dict[int, np.ndarray] = {}
        self._ip_niche: dict[int, float] = {}     # ip_id → 固有题材覆盖宽度 (LogNormal 抽样)
        self._next_ip_id = 0
        self._ip_orphan_since: dict[int, int] = {}  # ip_id → 官方退出 tick
        for _ in range(cfg.get("preference_n_initial_modes",
                                cfg.get("preference_n_modes", 5))):
            self._new_ip_slot()

        for i in range(n):
            pref, ip = self._sample_preference()
            agent = Agent(
                aid=i,
                preference=pref,
                attention=self.rng.uniform(
                    cfg["initial_attention_min"], cfg["initial_attention_max"]),
                cfg=cfg, rng=self.rng, birth_tick=0, ip_id=ip,
            )
            # 挂载 IP 中心 ref (高 q_A creator 动态查询用)
            agent._ip_modes_ref = self._pref_modes
            if i < n_creators:
                agent.init_as_creator(
                    passion=self.rng.uniform(
                        cfg["initial_passion_min"], cfg["initial_passion_max"]),
                    reputation=self.rng.uniform(
                        cfg["initial_reputation_min"], cfg["initial_reputation_max"]),
                    capital=self.rng.uniform(
                        cfg["initial_capital_min"], cfg["initial_capital_max"]),
                    motivation_q=sample_motivation_q(self.rng, cfg),
                    birth_tick=0,
                )
            self.agents.append(agent)

        # ch09 展会方: 默认 tick 0 不存在, 由 _org_emergence_phase 涌现.
        # 如果 cfg["n_event_orgs"] > 0 则在 tick 0 也 spawn 几个 (向后兼容).
        if cfg.get("event_org_enabled", False) and cfg.get("n_event_orgs", 0) > 0:
            n_orgs = cfg["n_event_orgs"]
            period = cfg.get("event_period_default", 70)
            explicit = cfg.get("org_cycle_offsets", None)
            for k in range(n_orgs):
                org_id = len(self.agents)
                pref, ip = self._sample_preference()
                org = Agent(aid=org_id, preference=pref,
                            attention=cfg["initial_attention_max"],
                            cfg=cfg, rng=self.rng, birth_tick=0, ip_id=ip)
                if explicit is not None and k < len(explicit):
                    offset = int(explicit[k])
                else:
                    offset = int(self.rng.integers(0, period))
                org.init_as_event_org(cfg, self.rng, cycle_offset=offset)
                self.agents.append(org)
                self.event_orgs.append(org)

        # ch04 官方 IP 持有者: 每个初始 IP 一个
        if cfg.get("official_enabled", False):
            n_per_ip = cfg.get("n_officials_per_ip", 1)
            for ip in list(self._pref_modes.keys()):
                for _ in range(n_per_ip):
                    off_id = len(self.agents)
                    pref, _ = self._sample_preference()
                    off = Agent(aid=off_id, preference=pref,
                                attention=cfg["initial_attention_max"],
                                cfg=cfg, rng=self.rng, birth_tick=0, ip_id=ip)
                    off.init_as_official(cfg, self.rng, target_ip_id=ip)
                    self.agents.append(off)
                    self.officials.append(off)

    def _init_networks(self):
        cfg = self.cfg
        n = cfg["num_agents"]
        seed_M = int(self.rng.integers(0, 2**31))
        seed_G = int(self.rng.integers(0, 2**31))

        self.M_net = nx.barabasi_albert_graph(
            n=n, m=cfg["M_BA_m"], seed=seed_M)
        self.G_net = nx.watts_strogatz_graph(
            n=n, k=cfg["G_initial_k"], p=cfg["G_s_rand"], seed=seed_G)
        # C_net: 仅含 creator 节点 (按需添加)
        self.C_net = nx.Graph()
        for a in self.agents:
            if a.is_creator:
                self.C_net.add_node(a.id)

    def _refresh_caches(self):
        """每 tick 重建 active/creator 缓存 + 维护增量扫描集 _scan.
        永久死消费者 (not active and not creator/official/org) 移出 _scan,
        不再参与每 tick 扫描. 首次 _scan 空时从 self.agents 初始化.
        """
        scan_src = self._scan if self._scan else self.agents
        active = []
        alive_cr = []
        is_cr = []
        new_scan = []
        for a in scan_src:
            # 保留条件: 活跃 / 是创作者(可回坑) / 官方 / 办展方
            if not (a.active or a.is_creator
                    or a.is_official or a.is_event_org):
                continue  # 永久死消费者, 移出扫描集
            new_scan.append(a)
            if a.is_creator:
                is_cr.append(a)
                # creator_alive 与 active 独立: 一个仍在产出的创作者
                # 可能消费侧 active=False; 与旧 [a for a in agents if a.creator_alive] 对齐
                if a.creator_alive:
                    alive_cr.append(a)
            if a.active:
                active.append(a)
        self._scan = new_scan
        self._active = active
        self._alive_creators = alive_cr
        self._ever_creators = is_cr

    def step(self):
        cfg = self.cfg
        self._refresh_caches()
        # 宏观经济趋势 (名义收入 + CPI 年度插值)
        self._apply_macro_trend()
        # 真实外生冲击调制 (2000-2020 中国二次元/宏观事件)
        self._apply_real_shocks()
        # 市场饱和度: per-IP M_i 求和, 不再用人为 global M_total
        # 每 IP 自带 niche_breadth (LogNormal 抽样, 固有), 求总潜在池
        M_floor = cfg.get("ip_M_floor", 50.0)
        M_amp = cfg.get("ip_M_amp", 300.0)
        M_total = sum(M_floor + M_amp * self._ip_niche.get(ip, 1.0)
                      for ip in self._pref_modes)
        self._M_total = M_total
        # 市场饱和度 [0,1+]: 驱动注意力衰减放大
        self._market_saturation = len(self._active) / max(M_total, 1)

        active_at_start = len(self._active)
        alive_creators_start = {a.id for a in self._alive_creators}

        self._current_event_state = self._event_state()
        # 铁拳主事件 (一次性, 在 phases 之前执行 → 当 tick 后续阶段受影响)
        n_exit_crackdown = self._crackdown_phase()
        # ch09 展会方涌现 (一开始没有 org; 从有经验的消费者中涌现)
        self._org_emergence_phase()
        # ch09 展会方决策 (赶稿期 → 调价; 漫展后 → 清算)
        # 必须在 refill_budgets 之后 (event tick 时才能拿到本次 revenue)
        self._event_org_decide_phase()
        # ch04 官方 IP 持有者: 每 tick K 衰减 + 营收 + 退出检查;
        # 每季 satisficing; release tick → I_pulse
        self._official_phase()
        # 官方 / IP 涌现 (外部资本 / 顶替 / 稀有 creator 路径)
        self._official_emergence_phase()
        # IP 生死 (无官方 + 无创作支撑 + 超 grace → 死亡 + 迁移)
        self._ip_lifecycle_phase()

        self._refill_budgets()
        # 漫展结算 (refill_budgets 已把 revenue 累积到 _cycle_revenue)
        self._event_org_settle_phase()
        self._production_phase()
        n_broadcasts = self._broadcast_phase()
        candidates_paid, candidates_free = self._diffusion_phase()
        # 衡量 attention 退坑 (前后差)
        active_pre_consumption = sum(1 for a in self._scan if a.active)
        consumption_records = self._consumption_phase(
            candidates_paid, candidates_free)
        active_post_consumption = sum(1 for a in self._scan if a.active)
        n_exit_attention = active_pre_consumption - active_post_consumption

        # 衡量热情退创 (settlement 前后)
        creators_pre = {a.id for a in self._scan if a.creator_alive}
        self._settlement_phase(consumption_records)
        creators_post = {a.id for a in self._scan if a.creator_alive}
        n_exit_passion = len(creators_pre - creators_post)

        self._collapse_check()
        n_exit_collapse = getattr(self, "_n_exit_collapse_this_tick", 0)

        n_returns = self._passive_recovery_phase()
        self._exogenous_income_phase()
        n_collabs = self._collaboration_phase()
        # 同人社团生命周期: brand 衰减 + 分红 + 解散
        self._studio_lifecycle_phase()
        clearance_qty, _ = self._inventory_clearance_phase()
        self._update_demand_ema(consumption_records)
        self._ip_migration_phase()
        # 创作者跟热度走 (商业化倾向 → 跳坑)
        self._creator_ip_migration_phase()
        self._life_event_phase()
        n_exit_life = getattr(self, "_n_exit_life_this_tick", 0)
        self._apply_aftermath_effects()

        self._drift_preference_modes()
        self._decay_inventory_and_collab()
        self._decay_memory_phase()
        new_creators, new_consumers, _ = self._exit_entry_phase()

        active_at_end = sum(1 for a in self._scan if a.active)
        quit_count = max(0, active_at_start + new_consumers - active_at_end)

        self.tick += 1
        # 记录各退出原因
        self.history["exit_collapse_tick"].append(n_exit_collapse)
        self.history["exit_passion_tick"].append(n_exit_passion)
        self.history["exit_attention_tick"].append(n_exit_attention)
        self.history["exit_life_tick"].append(n_exit_life)
        self.history["exit_crackdown_tick"].append(n_exit_crackdown)
        self.history["in_aftermath"].append(self._in_aftermath())
        # 重建缓存反映本 tick 末态 (中途有退坑/回坑/转创作/新增), 供 record 用
        self._refresh_caches()
        self._record_history(new_creators, new_consumers, quit_count,
                             consumption_records, n_returns, n_collabs,
                             n_broadcasts, clearance_qty)

        if self.tick % cfg["snapshot_interval"] == 0:
            self._save_snapshot()

    def _support_for_ip(self, ip_id: int) -> float:
        """该 IP 的官方 support_level (官方退出后视为 0)."""
        for off in self.officials:
            if off.ip_id == ip_id and off.official_active:
                return off.support_level
        return 0.0

    def skepticism(self) -> float:
        """全局怀疑度. 平时 0, y > 0 时按 skepticism_y_coef · y 抬起.

        当大家都为平台补贴/外部奖励发免费内容时, 观察者对所有创作者的
        当期信号都打折. 这是 ch3 §3.2.3 σ_s² 通胀的最简行动等价物.
        """
        y = self.cfg.get("external_incentive_y", 0.0)
        if y <= 0:
            return 0.0
        coef = self.cfg.get("skepticism_y_coef", 0.5)
        return float(min(0.9, max(0.0, coef * y)))

    def run(self, ticks: int | None = None):
        ticks = ticks or self.cfg["max_ticks"]
        for t in range(ticks):
            self.step()
            if t % 50 == 0:
                alive_cr = len(self._alive_creators)
                active = len(self._active)
                rev = self.history["total_revenue"][-1]
                print(f"  Tick {self.tick:4d} | "
                      f"活跃: {active:3d} | 创作者: {alive_cr:3d} | "
                      f"营收: {rev:6.1f} | "
                      f"B: {self.history['B_commercial'][-1]:5.1f} | "
                      f"G: {self.history['G_free_supply'][-1]:.2f} | "
                      f"E: {self.history['E_newcomer_access'][-1]:.2f}")
            if not self._active:
                print(f"  全员退坑 @ Tick {self.tick}")
                break
        return self.history

