import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class IPPhasesMixin:
    """IP 圈层: 官方运营 / IP 涌现与生死 / 迁移 / 模式漂移."""

    def _new_ip_slot(self) -> int:
        """分配新 IP id, 同时创建坐标 + 抽 niche_breadth (固有题材覆盖宽度)."""
        cfg = self.cfg
        dims = cfg["preference_dims"]
        ip_id = self._next_ip_id
        self._next_ip_id += 1
        self._pref_modes[ip_id] = self.rng.uniform(0.15, 0.85, size=dims)
        # 抽 niche_breadth: LogNormal, 模拟 IP 之间天然的"题材覆盖差异"
        self._ip_niche[ip_id] = float(self.rng.lognormal(
            mean=cfg.get("ip_niche_lognorm_mean", 0.0),
            sigma=cfg.get("ip_niche_lognorm_std", 0.7)))
        return ip_id

    def _retire_ip(self, ip_id: int):
        """IP 死亡: 从活跃 modes 中移除. 历史 agent ip_id 保留 (仅老数据)."""
        self._pref_modes.pop(ip_id, None)
        self._ip_niche.pop(ip_id, None)
        self._ip_orphan_since.pop(ip_id, None)

    def _ip_K(self, ip_id: int) -> float:
        """该 IP 热度 (用于新消费者引导)."""
        for off in self.officials:
            if off.ip_id == ip_id:
                return off.official_K
        return 0.0

    def _official_phase(self):
        """官方 IP 持有者每 tick 维护:
          - K(t) 自然衰减 + 创作者输出贡献 + 官方 release 脉冲
          - 营收 (与 K 成正比, 从 IP-aligned 消费者预算抽走小份)
          - 季度 satisficing 调整 support_level
          - 资金触底 → 退出 → 不再 release → K 自由衰减
          - support_level → 创作者 passion 反馈 (在 settlement 处)
        """
        cfg = self.cfg
        if not self.officials:
            return

        # 统计同 IP 活跃创作者输出 (供 K 增长)
        outputs_by_ip: dict[int, int] = {}
        for a in self._alive_creators:
            outputs_by_ip[a.ip_id] = outputs_by_ip.get(a.ip_id, 0) + sum(
                a.outputs_last_tick.get(k, 0)
                for k in ("paid_A","paid_B","free_A","free_B"))
        n_aligned_by_ip: dict[int, int] = {}
        for a in self._active:
            if not getattr(a, "is_event_org", False) \
                    and not getattr(a, "is_official", False):
                n_aligned_by_ip[a.ip_id] = n_aligned_by_ip.get(a.ip_id, 0) + 1

        K_decay_base = cfg["official_K_decay"]
        K_per_out = cfg["official_K_per_creator_output"]
        ops_cost = cfg["official_ops_cost_per_tick"]
        rev_per_c = cfg["official_revenue_per_consumer"]
        rev_K_bonus = cfg.get("official_revenue_K_bonus", 2.0)
        rev_K_half = cfg.get("official_revenue_K_half", 250.0)
        interval = cfg["official_decision_interval"]
        # IP 间注意力竞争: 衰减按相对 K 位置调
        comp_amp = cfg.get("ip_competition_decay_amp", 0.0)
        all_K = [o.official_K for o in self.officials]
        avg_K = sum(all_K) / max(len(all_K), 1) if all_K else 0.0

        for off in self.officials:
            # 相对位置: > 0 表示高于均值 (慢衰减); < 0 表示低于均值 (快衰减)
            if comp_amp > 0 and avg_K > 0:
                relative = (off.official_K - avg_K) / max(avg_K, 1)
                K_decay = K_decay_base + comp_amp * relative
                K_decay = max(0.99, min(0.9995, K_decay))
            else:
                K_decay = K_decay_base
            # 每 tick K 衰减 + 创作者贡献
            if off.official_active:
                off.official_K *= K_decay
                off.official_K += K_per_out * outputs_by_ip.get(off.ip_id, 0)
            else:
                # 退出后无 I_release, 仅自然衰减; 但仍可被创作者维持
                off.official_K *= K_decay
                off.official_K += 0.5 * K_per_out * outputs_by_ip.get(off.ip_id, 0)

            # 营收 + 成本 (仅 active 时计入)
            if off.official_active:
                # 营收 ∝ 人口, K 的边际贡献【饱和】(消费者预算有限) → 防爆炸
                # × 名义收入 (经济好官方营收涨); ops 成本 × CPI (运营成本通胀)
                n_consumers = n_aligned_by_ip.get(off.ip_id, 0)
                K = off.official_K
                rev = rev_per_c * n_consumers * (
                    1.0 + rev_K_bonus * K / (K + rev_K_half)) * self._macro_nominal
                off.official_capital += rev
                off.official_capital -= ops_cost * self._macro_cpi
                # EMA
                a_ema = 0.05
                off.official_revenue_ema = a_ema * rev + (1 - a_ema) * off.official_revenue_ema

                # release 决策 (商业再投资正循环)
                if self.tick >= off.official_next_release_tick:
                    # 1. 再投资: 从 capital 拿出一笔投内容 (富则投多, 风格异质)
                    reinvest_ratio = (cfg.get("official_reinvest_ratio_max", 0.45)
                                      * off.official_reinvest_aggr)
                    invest = max(0.0, off.official_capital) * reinvest_ratio
                    off.official_capital -= invest
                    off.official_cum_reinvest += invest
                    # 2. release 脉冲基准 = 固定 + 投资增益 (凹: 边际递减)
                    pulse = cfg["official_K_release_pulse"]
                    if invest > 0:
                        ref = cfg.get("official_reinvest_ref", 800.0)
                        gain = cfg.get("official_reinvest_pulse_gain", 60.0)
                        exp = cfg.get("official_reinvest_pulse_exp", 0.6)
                        pulse += gain * (invest / ref) ** exp
                    # 3. 内容成功度随机 (投钱不保证爆款; 创作者/消费者用脚投票)
                    # quality LogNormal E=1: 偶尔扑街(<0.3)或爆款(>3)
                    sigma = cfg.get("official_release_quality_sigma", 0.55)
                    quality = math.exp(self.rng.normal(0, sigma) - sigma * sigma / 2)
                    off.official_K += pulse * quality
                    off.official_last_release_tick = self.tick
                    # 3. 下次发布间隔: capital 越高越频繁 (商业自循环加速)
                    base_int = int(self.rng.integers(
                        cfg["official_release_interval_min"],
                        cfg["official_release_interval_max"]))
                    freq_f = cfg.get("official_release_freq_capital_factor", 0.0004)
                    interval_eff = max(40, int(base_int / (1.0 + freq_f * max(0.0, off.official_capital))))
                    off.official_next_release_tick = self.tick + interval_eff
                    off.official_total_releases += 1

                # 季度决策
                if self.tick > 0 and self.tick % interval == 0:
                    off.decide_quarterly_official(
                        cfg, n_same_ip_creators=outputs_by_ip.get(off.ip_id, 0))

                # 退出检查 (投资赌错 → 资金耗尽)
                if off.official_capital < cfg.get("official_bankruptcy_threshold", -2000):
                    off.official_active = False

    def _official_emergence_phase(self):
        """官方 / IP 涌现 (内生, 非消费者升级):
          - 路径 A (主): 外部商业实体新建 IP. 市场健康 (avg K 高) → 资本愿意入场.
          - 路径 B (稀): 极成功 creator 自立门户 (类似京阿尼起源).
          - 路径 C: 孤儿 IP 顶替 (现有 IP 没活官方, grace 期内被接手).
        """
        cfg = self.cfg
        if not cfg.get("official_enabled", False):
            return
        max_n_ips = cfg.get("max_n_ips", 10)
        base_p = cfg.get("ip_external_entry_prob_per_tick", 0.0)

        # 路径 C: 孤儿顶替 (优先 - 低成本接手已有圈子)
        orphan_mult = cfg.get("ip_orphan_replace_prob_mult", 3.0)
        for ip_id in list(self._pref_modes.keys()):
            has_active = any(o.ip_id == ip_id and o.official_active
                             for o in self.officials)
            if has_active:
                continue
            if self.rng.random() < base_p * orphan_mult:
                self._spawn_external_official(ip_id)

        # 路径 A: 外部新建 IP - 需 market 健康
        # 真实冲击 (米哈游崛起期): force_new_ip_prob 提高新 IP 进入概率
        if len(self._pref_modes) < max_n_ips:
            K_threshold = cfg.get("ip_external_entry_K_threshold", 200.0)
            K_active = [o.official_K for o in self.officials if o.official_active]
            avg_K = sum(K_active) / max(len(K_active), 1) if K_active else 0.0
            forced = self._shock_force_new_ip_prob
            entry_p = max(base_p if avg_K > K_threshold else 0.0, forced)
            if entry_p > 0 and self.rng.random() < entry_p:
                new_ip = self._new_ip_slot()
                self._spawn_external_official(new_ip)

        # 路径 B: 极少 creator → 自立门户
        if len(self._pref_modes) < max_n_ips:
            min_rep = cfg.get("creator_to_official_min_rep", 200)
            min_cap = cfg.get("creator_to_official_min_capital", 5000)
            min_qA = cfg.get("creator_to_official_min_qA", 0.50)
            p_path_b = cfg.get("creator_to_official_prob_per_tick", 0.00005)
            for a in self._alive_creators:
                if (a.reputation >= min_rep
                        and a.capital_L >= min_cap
                        and float(a.motivation_q[0]) >= min_qA):
                    if self.rng.random() < p_path_b:
                        self._creator_become_official(a)
                        break  # 一 tick 最多一次

    def _spawn_external_official(self, ip_id: int):
        """外部资本接管 / 新建一个官方 agent."""
        cfg = self.cfg
        dims = cfg["preference_dims"]
        if ip_id in self._pref_modes:
            center = self._pref_modes[ip_id]
        else:
            center = self.rng.uniform(0.15, 0.85, size=dims)
            self._pref_modes[ip_id] = center
            # 抽 niche_breadth (外部新建 IP)
            self._ip_niche[ip_id] = float(self.rng.lognormal(
                mean=cfg.get("ip_niche_lognorm_mean", 0.0),
                sigma=cfg.get("ip_niche_lognorm_std", 0.7)))
        pref = np.clip(center + self.rng.normal(0, cfg["preference_mode_std"],
                                                 size=dims), 0.0, 1.0)
        new_id = len(self.agents)
        off = Agent(aid=new_id, preference=pref,
                    attention=cfg["initial_attention_max"],
                    cfg=cfg, rng=self.rng,
                    birth_tick=self.tick, ip_id=ip_id)
        off.init_as_official(cfg, self.rng, target_ip_id=ip_id)
        self.agents.append(off)
        self._scan.append(off)
        self.officials.append(off)
        self._ip_orphan_since.pop(ip_id, None)

    def _creator_become_official(self, creator):
        """稀路径 B: 顶级 creator 自立门户开新 IP.
        Creator 维持身份, 额外 spawn 一个 official, IP 中心采用 creator 风格.
        """
        cfg = self.cfg
        dims = cfg["preference_dims"]
        new_ip_id = self._next_ip_id
        self._next_ip_id += 1
        # IP 坐标 = creator preference (creator 风格被推上 IP)
        self._pref_modes[new_ip_id] = np.clip(
            np.array(creator.preference, dtype=float), 0.05, 0.95)
        # niche_breadth: 路径 B 的 IP 偏小众 (起点是 individual 风格), 低于全体均值
        self._ip_niche[new_ip_id] = float(self.rng.lognormal(
            mean=cfg.get("ip_niche_lognorm_mean", 0.0) - 0.5,
            sigma=cfg.get("ip_niche_lognorm_std", 0.7)))
        new_id = len(self.agents)
        off = Agent(aid=new_id,
                    preference=np.array(creator.preference, dtype=float),
                    attention=cfg["initial_attention_max"],
                    cfg=cfg, rng=self.rng,
                    birth_tick=self.tick, ip_id=new_ip_id)
        off.init_as_official(cfg, self.rng, target_ip_id=new_ip_id)
        # 启动资金部分来自 creator (转移一半上限到 official_capital)
        transfer = min(creator.capital_L * 0.5,
                       cfg.get("creator_to_official_min_capital", 5000))
        off.official_capital += transfer
        creator.capital_L -= transfer
        self.agents.append(off)
        self._scan.append(off)
        self.officials.append(off)

    def _ip_lifecycle_phase(self):
        """IP 生死: 无活官方 → 计孤儿龄 → grace 过期且无创作者支撑 → IP 死亡 + 迁移困兽."""
        cfg = self.cfg
        grace = cfg.get("ip_orphan_grace_ticks", 365)
        min_cr = cfg.get("ip_death_min_creator_output", 1)
        for ip_id in list(self._pref_modes.keys()):
            has_active_off = any(o.ip_id == ip_id and o.official_active
                                 for o in self.officials)
            if has_active_off:
                self._ip_orphan_since.pop(ip_id, None)
                continue
            # 进入或维持 orphan
            self._ip_orphan_since.setdefault(ip_id, self.tick)
            if self.tick - self._ip_orphan_since[ip_id] <= grace:
                continue
            # grace 过期 - 检查 creator 输出是否还足以续命
            n_cr = sum(1 for a in self._alive_creators
                       if a.ip_id == ip_id)
            if n_cr >= min_cr:
                continue
            # IP 真死: 迁移所有附属 agent 到剩余活跃 IP
            self._migrate_dead_ip(ip_id)
            self._retire_ip(ip_id)

    def _creator_ip_migration_phase(self):
        """创作者跟热度走: 高 q_A 商业化作者在原 IP 凉透时跳到热 IP.
        低 q_A 爱好者守圈 (不会因为商业理由换坑).
        """
        cfg = self.cfg
        active_ips = list(self._pref_modes.keys())
        if len(active_ips) < 2:
            return
        K_by_ip = {off.ip_id: off.official_K
                   for off in self.officials if off.ip_id in self._pref_modes}
        if not K_by_ip:
            return
        avg_K = sum(K_by_ip.values()) / len(K_by_ip)
        if avg_K <= 0:
            return
        p_base = cfg.get("creator_jump_prob_base", 0.0)
        K_thresh_ratio = cfg.get("creator_jump_K_threshold", 0.4)
        qA_min = cfg.get("creator_jump_qA_min", 0.4)
        if p_base <= 0:
            return
        # 候选目标: 高 K IP (按 K 加权)
        ips, Ks = zip(*K_by_ip.items())
        weights = np.array([max(0.01, k) for k in Ks], dtype=float)
        weights = weights / weights.sum()
        for cr in self._alive_creators:
            qA = float(cr.motivation_q[0])
            if qA < qA_min:
                continue  # 爱好者不跳
            K_self = K_by_ip.get(cr.ip_id, 0.0)
            if K_self >= K_thresh_ratio * avg_K:
                continue  # 原 IP 还行不跳
            # 跳概率随 q_A 放大, 随 K_self 缺口放大
            deficit = max(0.0, 1.0 - K_self / max(avg_K, 1))
            p_eff = p_base * qA * (1.0 + 2.0 * deficit)
            if self.rng.random() < p_eff:
                new_ip = int(self.rng.choice(ips, p=weights))
                if new_ip != cr.ip_id:
                    cr.ip_id = new_ip

    def _migrate_dead_ip(self, dead_ip: int):
        """死 IP 的 agent 迁移到 K 加权抽中的其他活跃 IP."""
        other_ips = [ip for ip in self._pref_modes if ip != dead_ip]
        if not other_ips:
            return  # 不允许唯一 IP 死
        K_by_ip: dict[int, float] = {}
        for o in self.officials:
            if o.ip_id in other_ips and o.official_active:
                K_by_ip[o.ip_id] = max(K_by_ip.get(o.ip_id, 0.0), o.official_K)
        weights = np.array([max(0.01, K_by_ip.get(ip, 0.01))
                            for ip in other_ips], dtype=float)
        weights = weights / weights.sum()
        for a in self.agents:
            if a.ip_id == dead_ip:
                a.ip_id = int(self.rng.choice(other_ips, p=weights))

    def _drift_preference_modes(self):
        """偏好模式坐标缓慢随机游走 (内容微调). 整模式生灭由 emergence/death 负责."""
        cfg = self.cfg
        if not cfg.get("preference_drift_enabled", False):
            return
        sigma = cfg["preference_mode_drift_std"]
        dims = cfg["preference_dims"]
        for ip_id, coord in self._pref_modes.items():
            self._pref_modes[ip_id] = np.clip(
                coord + self.rng.normal(0, sigma, size=dims),
                0.05, 0.95)

    def _ip_migration_phase(self):
        """偶发 IP 迁移. K-加权时倾向往高 K 走 (热门 IP 吸入).
        圈子凉了 (低 K) → 离开率高; 找到新坑 (高 K) → 倾向加入.
        """
        cfg = self.cfg
        p = cfg.get("ip_migration_prob", 0.0)
        active_ips = list(self._pref_modes.keys())
        if p <= 0 or len(active_ips) < 2:
            return
        K_weighted = cfg.get("ip_migration_K_weight", False)
        # 只统计活跃 IP 的 K (死 IP 已被 retire)
        K_by_ip = {off.ip_id: off.official_K
                   for off in self.officials if off.ip_id in self._pref_modes}
        active_ip_set = set(active_ips)
        # 代际忠诚: 老人对原 IP 的黏性 (age 越大越不跳)
        tau = cfg.get("ip_loyalty_tau_ticks", 365)
        floor = cfg.get("ip_loyalty_floor", 0.1)
        for a in self._active:
            # 低 K IP 离开率扩大: 当前 IP K 越低, 实际 p_migrate 越高
            if K_weighted:
                K_self = K_by_ip.get(a.ip_id, 1.0)
                avg_K = sum(K_by_ip.values()) / max(len(K_by_ip), 1) or 1.0
                p_eff = p * (1.0 + 2.0 * max(0, 1 - K_self / avg_K))
            else:
                p_eff = p
            # 代际 imprint: 老人不爱跳坑
            loyalty_factor = max(floor, 1.0 / (1.0 + a.age / max(tau, 1)))
            p_eff *= loyalty_factor
            if self.rng.random() < p_eff:
                if K_weighted and K_by_ip:
                    others = [(ip, K) for ip, K in K_by_ip.items() if ip != a.ip_id]
                    if others:
                        ips, weights = zip(*others)
                        weights = np.array([max(0.01, w) for w in weights], dtype=float)
                        weights = weights / weights.sum()
                        new_ip = int(self.rng.choice(ips, p=weights))
                    else:
                        new_ip = int(self.rng.choice(active_ips))
                else:
                    new_ip = int(self.rng.choice(active_ips))
                if new_ip == a.ip_id and len(active_ips) > 1:
                    # 选一个不同的活跃 IP
                    alt = [ip for ip in active_ips if ip != a.ip_id]
                    new_ip = int(self.rng.choice(alt))
                a.ip_id = new_ip

