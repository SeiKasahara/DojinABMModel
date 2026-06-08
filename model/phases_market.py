import math
import random
import numpy as np
import networkx as nx

from ..agents import (Agent, ASSET_TYPES, PAID_TYPES, FREE_TYPES,
                      sample_motivation_q)

class MarketPhasesMixin:
    """市场阶段: 预算补给 / 生产 / 广播 / 扩散 / 消费 / 结算 / 需求 EMA."""

    def _refill_budgets(self):
        cfg = self.cfg
        base_normal = cfg["base_income_per_tick"] * cfg["recession_income_factor"]
        is_event = self._current_event_state == "event"
        event_mult = cfg["event_demand_multiplier"] if is_event else 1.0
        carry = cfg["budget_carry_factor"]
        creator_thr = cfg.get("creator_passion_attend_threshold", 60.0)
        creator_cost = cfg.get("creator_event_passion_cost", 8.0)

        # 本 tick 哪些 org 在办漫展 (可能 0/1/多个)
        orgs_today = self._orgs_with_event_today() if is_event else []
        # 用于按声誉 + 价格选 org 的预计算
        if orgs_today:
            temp = cfg.get("org_choice_temp", 1.5)
            price_pen = cfg.get("org_price_penalty", 0.05)
            only_cross_ip_pen = cfg.get("org_only_cross_ip_penalty", 0.15)

        def _ip_factor(org_orient: str, agent_ip: int) -> float:
            """IP 定位 → score 乘子.
            comprehensive 展: 所有 IP 等价.
            only_X 展: IP=X → 1.0, 其他 IP → 强折扣.
            """
            if org_orient == "comprehensive":
                return 1.0
            if org_orient.startswith("only_"):
                try:
                    target = int(org_orient.split("_", 1)[1])
                except (ValueError, IndexError):
                    return 1.0
                return 1.0 if agent_ip == target else only_cross_ip_pen
            return 1.0

        def _pick_org_for(agent, is_creator_attend: bool):
            """在 orgs_today 里按 (声誉 × 价格折扣 × IP 相容) satisficing 选一个."""
            if not orgs_today:
                return None
            scores = []
            for o in orgs_today:
                price = (o.booth_fee_for(agent.reputation, cfg)
                         if is_creator_attend else o.p_ticket)
                base = max(0.01, o.org_reputation) * math.exp(
                    -price_pen * price / temp)
                score = base * _ip_factor(o.org_ip_orientation, agent.ip_id)
                scores.append(score)
            total = sum(scores)
            if total <= 0:
                return None
            probs = [s / total for s in scores]
            idx = int(self.rng.choice(len(orgs_today), p=probs))
            return orgs_today[idx]

        for a in self._active:
            if getattr(a, "is_event_org", False) or getattr(a, "is_official", False):
                a._at_event = False
                a._at_event_org_id = None
                continue

            target_org = None
            if is_event and orgs_today:
                # 本 tick 哪个 org 跟我 IP 最匹配 → 决定我去不去的核心
                best_ip_factor = max(
                    _ip_factor(o.org_ip_orientation, a.ip_id)
                    for o in orgs_today)
                if a.creator_alive:
                    ratio = a.passion / max(creator_thr, 1e-6)
                    pf = max(0.05, 1.0 / (1.0 + math.exp(-1.5 * (ratio - 1.0))))
                    ap = a.event_attendance_base * pf
                else:
                    ap = a.event_goer_prob
                # 没有任何匹配 IP 的展 → attendance 概率被 ip_factor 严重压低
                ap = ap * best_ip_factor
                wants_to_attend = (self.rng.random() < ap)
                if wants_to_attend:
                    target_org = _pick_org_for(a, a.creator_alive)
                    if target_org is None:
                        a._at_event = False
                    elif a.creator_alive:
                        fee = target_org.booth_fee_for(a.reputation, cfg)
                        if a.capital_L >= fee:
                            a.capital_L -= fee
                            target_org.org_capital += fee
                            target_org.org_cycle_revenue += fee
                            a._at_event = True
                            a._at_event_org_id = target_org.id
                            target_org.org_attendee_ip_counts[a.ip_id] = \
                                target_org.org_attendee_ip_counts.get(a.ip_id, 0) + 1
                            a.passion = max(0.0, a.passion - creator_cost)
                            a.events_attended_count += 1
                            if a.passion <= 0:
                                a.creator_alive = False
                        else:
                            a._at_event = False
                            target_org = None
                    else:
                        # consumer: 票价 gate
                        est_budget = (carry * a.budget_m
                                      + base_normal * event_mult)
                        if est_budget >= target_org.p_ticket:
                            target_org.org_capital += target_org.p_ticket
                            target_org.org_cycle_revenue += target_org.p_ticket
                            a._at_event = True
                            a._at_event_org_id = target_org.id
                            target_org.org_attendee_ip_counts[a.ip_id] = \
                                target_org.org_attendee_ip_counts.get(a.ip_id, 0) + 1
                        else:
                            a._at_event = False
                            target_org = None
                else:
                    a._at_event = False
            else:
                a._at_event = False

            # 内生收入分层 + 宏观名义收入趋势 + 真实冲击经济压力
            my_base = (base_normal
                       * getattr(a, "income_factor", 1.0)
                       * self._macro_nominal
                       * self._shock_budget_mult
                       * (event_mult if a._at_event else 1.0))
            if a._at_event and not a.creator_alive and target_org is not None:
                my_base -= target_org.p_ticket
            a.budget_m = carry * a.budget_m + max(0.0, my_base)

            if not a._at_event:
                a._at_event_org_id = None

    def _production_phase(self):
        cfg = self.cfg
        # 赶稿期 effort cap 上调
        if self._current_event_state == "rush":
            effort_mult = cfg["event_prep_effort_mult"]
        else:
            effort_mult = 1.0
        for a in self._ever_creators:
            if a.creator_alive:
                # 时间可用度先更新 (商业/生活占用动态), 再进生产决策
                a.update_time_availability(cfg, self.rng)
                a.decide_production(cfg, self.rng, effort_cap_mult=effort_mult,
                                    macro_cpi=self._macro_cpi)
            else:
                a.outputs_last_tick = {t: 0 for t in ASSET_TYPES}
            a.capital_L *= cfg["capital_decay"]

    def _broadcast_phase(self) -> int:
        """两阶段广播 + Matthew 效应:
          (1) 收集所有 (recipient, sender, base_boost) 触达事件
          (2) 对每个 recipient: 按声誉 + 注意力竞争分配实际记忆增量
                effective = base × signal_strength(sender) × 1/√K
              其中 K = recipient 本 tick 收到的广播总数
                    signal_strength = max(min_signal, rep/(rep + attn_thr))
          → 大圈子被多人触达, 但只有高声誉者真正进入印象;
            新人在大圈子里被 1/√K + 低 signal 双重稀释, 几乎听不见.
        """
        cfg = self.cfg
        if not cfg.get("broadcast_enabled", False):
            return 0

        n_bcasts = 0
        m0 = cfg["memory_initial"]
        decay_per_hop = cfg["diffusion_decay_per_hop"]
        ip_enabled = cfg.get("ip_enabled", False)
        cross_decay = cfg.get("cross_ip_broadcast_decay", 1.0)
        attn_thr = cfg.get("broadcast_attention_threshold", 30.0)
        min_signal = cfg.get("broadcast_min_signal_strength", 0.10)
        aftermath_mult = (cfg.get("post_crackdown_broadcast_decay", 1.0)
                          if self._in_aftermath() else 1.0)

        # ---- Phase 1: 收集所有触达事件 ----
        incoming: dict[int, list[tuple[int, float]]] = {}

        for a in self._alive_creators:
            if a._at_event:
                a.last_broadcast = None
                continue
            chosen = a.decide_broadcast(cfg, self.rng)
            if chosen is None:
                continue
            n_bcasts += 1

            if chosen.startswith("paid"):
                net = self.M_net
                hops = cfg["broadcast_reach_hops_M"]
            else:
                net = self.G_net
                hops = cfg["broadcast_reach_hops_G"]

            visited = {a.id}
            frontier = {a.id}
            decay = aftermath_mult
            for _ in range(hops):
                decay *= decay_per_hop
                next_front = set()
                for nid in frontier:
                    if nid not in net:
                        continue
                    for nb in net.neighbors(nid):
                        if nb in visited:
                            continue
                        visited.add(nb)
                        next_front.add(nb)
                        nb_agent = self.agents[nb]
                        if not nb_agent.active:
                            continue
                        local = decay
                        if ip_enabled and nb_agent.ip_id != a.ip_id:
                            local *= cross_decay
                        base_boost = m0 * local
                        incoming.setdefault(nb, []).append((a.id, base_boost))
                frontier = next_front

        # ---- Phase 2: 注意力竞争 + 声誉门控 + 官方 support 加成 ----
        boost_max = cfg.get("support_broadcast_boost_max", 0.0)
        for recipient_id, items in incoming.items():
            nb_agent = self.agents[recipient_id]
            K = len(items)
            comp_factor = 1.0 / math.sqrt(K)
            for sender_id, base_boost in items:
                sender = self.agents[sender_id]
                rep = sender.reputation
                signal_strength = max(min_signal,
                                      rep / (rep + attn_thr))
                # 官方 support_level > 0 → 同 IP 创作者 broadcast 放大
                sup = self._support_for_ip(sender.ip_id)
                if sup > 0 and boost_max > 0:
                    signal_strength *= (1.0 + boost_max * sup)
                effective = base_boost * signal_strength * comp_factor
                cur = nb_agent.memory.get(sender_id, 0.0)
                nb_agent.memory[sender_id] = max(cur, effective)

        return n_bcasts

    def _diffusion_phase(self):
        """基于消费者记忆 + 强关系构建候选; 活动 tick 例外允许随机邂逅."""
        cfg = self.cfg
        mem_thr = cfg["memory_threshold"]
        rel_thr = cfg["relationship_threshold"]
        max_signals = cfg["max_signals_per_tick"]
        eps = cfg["inventory_visibility_eps"]

        # 当前有库存可售的创作者
        paid_creators = {a.id for a in self._alive_creators
                         if (a.inventory_stock["paid_A"] > eps
                             or a.inventory_stock["paid_B"] > eps)}
        free_creators = {a.id for a in self._alive_creators
                         if (a.inventory_stock["free_A"] > eps
                             or a.inventory_stock["free_B"] > eps)}

        # 漫展逛摊位才允许随机邂逅; 没去的人 (含线上党) 严格按记忆
        is_event = (self._current_event_state == "event")
        encounter_count = cfg["event_random_encounter_count"]

        candidates_paid: dict[int, set[int]] = {}
        candidates_free: dict[int, set[int]] = {}

        for j in self._active:
            # 已知创作者集合 = memory > threshold ∪ 强关系
            known = {cid for cid, m in j.memory.items() if m > mem_thr}
            for cid, r in j.relationship.items():
                if r > rel_thr:
                    known.add(cid)
            known.discard(j.id)

            pset = known & paid_creators
            fset = known & free_creators

            # 漫展且本人去了 → 摊位邂逅; 其他情形不加 (线上消费走 phase 3)
            random_count = encounter_count if (is_event and j._at_event) else 0
            if random_count > 0:
                if paid_creators:
                    pool = list(paid_creators - {j.id} - pset)
                    if pool:
                        n = min(random_count, len(pool))
                        pick = self.py_rng.sample(pool, n)
                        for cid in pick:
                            pset.add(cid)
                            # 邂逅也建立微弱记忆
                            j.memory[cid] = max(
                                j.memory.get(cid, 0.0),
                                cfg["memory_initial"] * 0.6)
                if free_creators:
                    pool = list(free_creators - {j.id} - fset)
                    if pool:
                        n = min(random_count, len(pool))
                        pick = self.py_rng.sample(pool, n)
                        for cid in pick:
                            fset.add(cid)
                            j.memory[cid] = max(
                                j.memory.get(cid, 0.0),
                                cfg["memory_initial"] * 0.6)

            # 上限裁剪
            if len(pset) > max_signals:
                pset = set(self.py_rng.sample(list(pset), max_signals))
            if len(fset) > max_signals:
                fset = set(self.py_rng.sample(list(fset), max_signals))

            candidates_paid[j.id] = pset
            candidates_free[j.id] = fset

        return candidates_paid, candidates_free

    def _decay_memory_phase(self):
        """每 tick 衰减所有消费者记忆; 强关系自动保持记忆 (老粉不忘)."""
        cfg = self.cfg
        decay = cfg["memory_decay"]
        rel_thr = cfg["relationship_threshold"]
        floor = cfg["memory_threshold"]
        for a in self._active:
            new_mem = {}
            for cid, m in a.memory.items():
                m2 = m * decay
                # 强关系托底
                if a.relationship.get(cid, 0.0) > rel_thr:
                    m2 = max(m2, floor + 0.1)
                if m2 > 0.02:
                    new_mem[cid] = m2
            a.memory = new_mem

    def _consumption_phase(self, candidates_paid, candidates_free):
        """每个消费者的最简购买行动 (无 CES 公式):

          1. 关系自然衰减
          2. 新发现的创作者建立微弱关系 + 印象初始化
          3. 印象朝最新声誉信号漂移 (含全局怀疑度)
          4. 老粉承诺购买: 关系最强的人 → 想买的本能买就买, 钱不够就赊/冷淡
          5. 剩下的钱挑评分高的本/谷子 (按 熟悉×印象×契合×类型偏好) 顺序买
          6. 免费内容按 熟悉×契合 排序看, 注意力限制下取 top-K
          7. 关系/记忆成长 + 口碑安利 + 注意力更新

        DOJIN 命题 (CES 替代弹性、γ 不可压缩) 是否仍然成立, 由聚合结果检验.
        """
        cfg = self.cfg
        P_H = cfg["price_paid_A"]
        P_L = cfg["price_paid_B"]
        max_dist = math.sqrt(cfg["preference_dims"])
        threshold = cfg["relationship_threshold"]
        cooloff_rate = cfg["commitment_cooloff_rate"]
        ip_enabled = cfg.get("ip_enabled", False)
        cross_ip = cfg.get("cross_ip_content_penalty", 1.0)
        free_sincerity = cfg.get("free_sincerity_bonus", 0.0)
        skepticism = self.skepticism()
        sincerity_factor = max(0.0, 1.0 - skepticism)  # y↑ → 自由接触诚意打折
        # 顺序遭遇模式参数
        n_fam_event   = cfg["n_explore_familiar_event"]
        n_fam_online  = cfg["n_explore_familiar_online"]
        n_str_event   = cfg["n_stranger_event"]
        n_str_online  = cfg["n_stranger_online"]
        stranger_attn = cfg["stranger_attention_factor"]
        mem_init_stranger = cfg["memory_initial"] * 0.5

        n_breaks_total = 0
        self._cross_ip_revenue_tick = 0.0
        self._intra_ip_revenue_tick = 0.0
        supply = {a.id: {k: a.inventory_stock[k] for k in ASSET_TYPES}
                  for a in self._alive_creators}
        initial_stock = {cid: dict(s) for cid, s in supply.items()}

        # 预计算 creator 2D 内容坐标为标量 (content_position 本 phase 内不变):
        # 避免 _encounter / free 评分里每次 numpy 5µs 级减法+点积 (最热路径).
        cr_cx: dict[int, float] = {}
        cr_cy: dict[int, float] = {}
        for cid in supply:
            _cp = self.agents[cid].content_position
            cr_cx[cid] = float(_cp[0])
            cr_cy[cid] = float(_cp[1])

        # 全集: 有付费库存的活创作者 (供 stranger 抽样)
        all_paid_creators = [cid for cid, st in supply.items()
                             if st["paid_A"] > 0 or st["paid_B"] > 0]

        # 用于反馈聚合
        per_creator_consumed = {cid: {"paid_A": 0.0, "paid_B": 0.0,
                                       "free_A": 0.0, "free_B": 0.0,
                                       "revenue": 0.0, "consumers": set()}
                                for cid in supply}

        for j in self._active:
            # ---- 关系自然衰减 ----
            new_rel = {}
            for cid, r in j.relationship.items():
                dec = r * cfg["relationship_decay"]
                if dec > 0.01:
                    new_rel[cid] = dec
            j.relationship = new_rel

            # ---- 新发现初始化关系 (引导关系门控) ----
            for cid in candidates_paid[j.id] | candidates_free[j.id]:
                if cid not in j.relationship:
                    j.relationship[cid] = cfg["relationship_init_on_discover"]

            # ---- 印象朝信号漂 (含全局怀疑度) ----
            for cid in candidates_paid[j.id] | candidates_free[j.id]:
                signal = self.agents[cid].reputation
                j.update_belief(cid, signal, skepticism=skepticism)

            cons_A: dict[int, float] = {}
            cons_B: dict[int, float] = {}
            cross_ip_acc = 0.0
            intra_ip_acc = 0.0

            # 本 tick 模式: 漫展 (本人去了) / 平时线上
            at_event = j._at_event
            n_fam = n_fam_event if at_event else n_fam_online
            n_str = n_str_event if at_event else n_str_online

            # 顺序遭遇: 走到某摊位 → 决定停不停 → 决定买不买.
            # 返回 1 = 买了, -1 = 想买但卖光/买不起 (frustration), 0 = 没停
            # commit_w ∈ [0,1] 平滑取代之前的二元老粉/路人; 高 cw 忽略 appeal.
            py_random_enc = self.py_rng.random
            agents_local = self.agents
            _jp = j.preference
            jpx = float(_jp[0])
            jpy = float(_jp[1])
            j_ip_id = j.ip_id
            j_belief_rep = j.belief_rep
            # 价格弹性参数
            price_elast = cfg.get("price_elasticity", 0.6)
            P_ref_A = cfg["price_paid_A"]
            P_ref_B = cfg["price_paid_B"]
            def _encounter(cid, asset, base_stop_prob,
                           commit_w=0.0, is_stranger=False):
                """commit_w ∈ [0,1]: 0=纯路人 (查 fit), 1=死忠 (不挑).
                平滑插值, 取代之前 binary is_strong."""
                nonlocal cross_ip_acc, intra_ip_acc
                cr = agents_local[cid]
                if asset == "paid_A":
                    P = cr.price_paid_A
                    P_ref = P_ref_A
                else:
                    P = cr.price_paid_B
                    P_ref = P_ref_B
                cr_cross_ip = ip_enabled and cr.ip_id != j_ip_id
                # fit-based appeal (路人版); 纯标量距离, 替代 numpy 减法+点积
                _dx = jpx - cr_cx[cid]
                _dy = jpy - cr_cy[cid]
                dist = math.sqrt(_dx * _dx + _dy * _dy)
                fit = 0.05 if dist >= max_dist * 0.95 else (1.0 - dist / max_dist)
                if cr_cross_ip:
                    fit *= cross_ip
                impression = j_belief_rep.get(cid, cr.reputation)
                appeal = 0.5 + 0.5 * fit
                if impression > 0:
                    appeal *= 1.5 if impression > 5 else (1.0 + 0.1 * impression)
                # 平滑插值: 老粉 (cw→1) 忽略 appeal, 路人 (cw→0) 完全按 appeal
                appeal_eff = commit_w + (1.0 - commit_w) * appeal
                stop = base_stop_prob * appeal_eff
                # 价格敏感度也按 cw 衰减 (老粉对涨价相对宽容)
                if P > P_ref:
                    suppress = price_elast * (P / P_ref - 1.0) * (1.0 - 0.7 * commit_w)
                    stop *= max(0.1, 1.0 - suppress)
                if is_stranger:
                    stop *= stranger_attn
                if py_random_enc() >= stop:
                    return 0
                # 名义价格 = 实际价格 × CPI (通胀); 弹性 P/P_ref 用实际价格(相对)
                P_nom = P * self._macro_cpi
                if supply[cid][asset] < 1 or j.budget_m < P_nom:
                    return -1
                supply[cid][asset] -= 1
                j.budget_m -= P_nom
                if asset == "paid_A":
                    cons_A[cid] = cons_A.get(cid, 0.0) + 1
                else:
                    cons_B[cid] = cons_B.get(cid, 0.0) + 1
                if cr_cross_ip:
                    cross_ip_acc += P_nom
                else:
                    intra_ip_acc += P_nom
                return 1

            # ============== 1. 已识 creator 按 relationship 排序顺序访问 ==============
            # 不再用硬阈值切分 "老粉/熟悉"; commit_weight 决定老粉行为强度.
            # 高 r → cw 高 → 不挑 fit / 不挑价 (死忠涌现);
            # 低 r → cw 低 → 挑 fit + 价格 (路人).
            j_commit_scale = max(0.01, j.commit_scale)
            known_rels = sorted(
                ((cid, r) for cid, r in j.relationship.items() if r > 0),
                key=lambda kv: -kv[1])
            visited_known = set()      # 本 tick 已访问的有关系 creator (Phase 1 全集)
            visited_strong = set()     # 仅 cw > 0.5 (统计 commitment 占比 / 跳过 stranger)
            min_paid_price = min(P_H, P_L)
            for cid, r in known_rels:
                # 钱花完 → 后面排序更低的 r 也不可能买到 → 短路
                if j.budget_m < min_paid_price:
                    break
                cr = self.agents[cid]
                if not cr.creator_alive:
                    continue
                cw = r / (j_commit_scale + r)
                # 老粉用类型 strong 停留率, 路人用 weak; 平滑插值
                p_stop_A = cw * j.p_stop_A_strong + (1 - cw) * j.p_stop_A_weak
                p_stop_B = cw * j.p_stop_B_strong + (1 - cw) * j.p_stop_B_weak
                visited_known.add(cid)
                if cw > 0.5:
                    visited_strong.add(cid)
                a_res = _encounter(cid, "paid_A", p_stop_A,
                                   commit_w=cw) \
                        if supply[cid]["paid_A"] > 0 else 0
                b_res = _encounter(cid, "paid_B", p_stop_B,
                                   commit_w=cw) \
                        if supply[cid]["paid_B"] > 0 else 0
                # 想买没买着 → 关系冷淡 (cw 越高失望感越强)
                if a_res == -1 or b_res == -1:
                    cool = cooloff_rate * (0.1 + 0.3 * cw)
                    j.relationship[cid] *= max(0.0, 1.0 - cool)
                    n_breaks_total += 1
                # 老粉拜访留存率统计 (prop:commitment 代理)
                j.cum_strong_visit_total += 1
                if a_res == 1 or b_res == 1:
                    j.cum_strong_visit_bought += 1

            # ============== 2. 仅听说过 / 没有关系 (memory>thr, r=0) 的 ==============
            # 这些是"听说但没买过的", Phase 1 不覆盖 (Phase 1 仅 r>0)
            familiar = [cid for cid in candidates_paid[j.id]
                        if (cid not in visited_known
                            and self.agents[cid].creator_alive)]
            if familiar and n_fam > 0:
                k = min(n_fam, len(familiar))
                picks = self.py_rng.sample(familiar, k)
                for cid in picks:
                    if j.budget_m < min(P_H, P_L):
                        break
                    if supply[cid]["paid_A"] > 0:
                        _encounter(cid, "paid_A", j.p_stop_A_weak, commit_w=0.0)
                    if supply[cid]["paid_B"] > 0:
                        _encounter(cid, "paid_B", j.p_stop_B_weak, commit_w=0.0)

            # ============== 3. 陌生人 (event 大量 / online 少量) ==============
            if n_str > 0 and all_paid_creators:
                known = set(candidates_paid[j.id]) | set(candidates_free[j.id]) | {j.id} | visited_strong
                strangers = [cid for cid in all_paid_creators
                             if cid not in known]
                if strangers:
                    k = min(n_str, len(strangers))
                    picks = self.py_rng.sample(strangers, k)
                    for cid in picks:
                        # 路过 → 至少留个浅印象 (即使没买)
                        j.memory[cid] = max(j.memory.get(cid, 0.0),
                                            mem_init_stranger)
                        if cid not in j.relationship:
                            j.relationship[cid] = cfg["relationship_init_on_discover"]
                            j.update_belief(cid, self.agents[cid].reputation,
                                            skepticism=skepticism)
                        if j.budget_m < min(P_H, P_L):
                            continue
                        if supply[cid]["paid_A"] > 0:
                            _encounter(cid, "paid_A", j.p_stop_A_weak,
                                       commit_w=0.0, is_stranger=True)
                        if supply[cid]["paid_B"] > 0:
                            _encounter(cid, "paid_B", j.p_stop_B_weak,
                                       commit_w=0.0,
                                       is_stranger=True)

            self._cross_ip_revenue_tick += cross_ip_acc
            self._intra_ip_revenue_tick += intra_ip_acc

            # ============== 无料消费 ==============
            # 不消耗预算, 受注意力/最大信号数约束
            cons_free: dict[int, float] = {}
            free_cands = [cid for cid in candidates_free[j.id]
                          if (self.agents[cid].creator_alive
                              and (supply[cid]["free_A"] > 0
                                   or supply[cid]["free_B"] > 0)
                              and j.relationship.get(cid, 0) > threshold)]
            # 按内容契合 + 关系排序, 取 top
            if free_cands:
                ip_enabled = cfg.get("ip_enabled", False)
                cross_ip = cfg.get("cross_ip_content_penalty", 1.0)
                scored = []
                for cid in free_cands:
                    cr = self.agents[cid]
                    _dx = jpx - cr_cx[cid]
                    _dy = jpy - cr_cy[cid]
                    dist = math.sqrt(_dx * _dx + _dy * _dy)
                    fit = max(0.05, 1.0 - dist / max_dist)
                    if ip_enabled and cr.ip_id != j.ip_id:
                        fit *= cross_ip
                    score = (j.relationship[cid] ** 0.5) * fit
                    scored.append((score, cid))
                scored.sort(reverse=True)
                # 注意力可承受的免费消费上限
                cap = min(len(scored),
                          int(j.attention / 6) + 2,
                          cfg["max_signals_per_tick"])
                for _, cid in scored[:cap]:
                    # 优先吃 free_A 再吃 free_B
                    qty_total = 0.0
                    for ftype in FREE_TYPES:
                        if supply[cid][ftype] > 0:
                            take = min(1.0, supply[cid][ftype])
                            supply[cid][ftype] -= take
                            qty_total += take
                            per_creator_consumed[cid][ftype] += take
                    if qty_total > 0:
                        cons_free[cid] = cons_free.get(cid, 0.0) + qty_total
                        per_creator_consumed[cid]["consumers"].add(j.id)

            # ============== 写入消费记录 ==============
            j.consumed_paid_A_qty = cons_A
            j.consumed_paid_B_qty = cons_B
            j.consumed_free_qty = cons_free
            j.liked_last_tick = set(cons_A) | set(cons_B) | set(cons_free)
            # 累计量
            j.cum_paid_A_qty += sum(cons_A.values())
            j.cum_paid_B_qty += sum(cons_B.values())
            j.cum_free_qty   += sum(cons_free.values())

            # ---- 关系 & 记忆成长 + 口碑安利 ----
            mem_boost = cfg["memory_reinforce_per_consume"]
            wom_p = cfg["word_of_mouth_prob"]
            wom_s = cfg["word_of_mouth_strength"]
            g_neighbors = (list(self.G_net.neighbors(j.id))
                           if j.id in self.G_net else [])

            py_random = self.py_rng.random
            py_choice = self.py_rng.choice
            def _share(cid):
                if not g_neighbors or wom_p <= 0:
                    return
                if py_random() < wom_p:
                    nb = py_choice(g_neighbors)
                    nb_agent = self.agents[nb]
                    if nb_agent.active:
                        nb_agent.memory[cid] = max(
                            nb_agent.memory.get(cid, 0.0), wom_s)

            for cid, q in cons_A.items():
                cr_a = self.agents[cid]
                P_a = getattr(cr_a, "price_paid_A", P_H)
                j.relationship[cid] = j.relationship.get(cid, 0) + \
                    cfg["relationship_growth_paid"] * q
                j.memory[cid] = j.memory.get(cid, 0.0) + mem_boost * q
                per_creator_consumed[cid]["paid_A"] += q
                per_creator_consumed[cid]["revenue"] += q * P_a * self._macro_cpi
                per_creator_consumed[cid]["consumers"].add(j.id)
                _share(cid)
            for cid, q in cons_B.items():
                cr_b = self.agents[cid]
                P_b = getattr(cr_b, "price_paid_B", P_L)
                j.relationship[cid] = j.relationship.get(cid, 0) + \
                    cfg["relationship_growth_paid"] * q
                j.memory[cid] = j.memory.get(cid, 0.0) + mem_boost * q
                per_creator_consumed[cid]["paid_B"] += q
                per_creator_consumed[cid]["revenue"] += q * P_b * self._macro_cpi
                per_creator_consumed[cid]["consumers"].add(j.id)
                _share(cid)
            for cid, q in cons_free.items():
                # 收到免费内容 → 关系增长 + 诚意小礼物 (y 高时打折)
                j.relationship[cid] = (j.relationship.get(cid, 0)
                                       + cfg["relationship_growth_free"] * q
                                       + free_sincerity * sincerity_factor * q)
                j.memory[cid] = j.memory.get(cid, 0.0) + mem_boost * q
                _share(cid)

            # ---- 消费者注意力更新 ----
            n_total_consumed = len(cons_A) + len(cons_B) + len(cons_free)
            # 饱和度调节: 圈子越拥挤, 信息噪声越多, 衰减越快
            saturation = self._market_saturation
            decay_eff = cfg["attention_decay_per_tick"] * (
                1.0 + cfg.get("attention_decay_saturation_amp", 0.0) * saturation)
            j.update_attention(
                decay_eff,
                cfg["attention_boost_per_consume"],
                n_total_consumed,
                cap=cfg.get("attention_cap", 1e9))

        # 写回库存: 按比例从 batches 扣除已售部分
        for cid, stock in supply.items():
            cr = self.agents[cid]
            for k in ASSET_TYPES:
                consumed = initial_stock[cid][k] - stock[k]
                if consumed > 0.001:
                    cr.consume_inventory(k, consumed)

        # 暂存供 settlement
        self._per_creator_consumed = per_creator_consumed
        self._n_breaks_tick = n_breaks_total
        return per_creator_consumed

    def _settlement_phase(self, records):
        cfg = self.cfg
        alive_creator_ids = {a.id for a in self._scan if a.creator_alive}
        state = self._current_event_state

        # 信号污染 (lemon market): 计算本 tick 被奖励驱动的无料占比
        # 收过 gift reward (pending>0) 的创作者, 其无料带商业动机噪声
        pollution_factor = 1.0
        gift_reward = cfg.get("gift_external_reward", 0.0)
        if gift_reward > 0:
            gift_free = 0.0
            total_free = 0.0
            for cid in alive_creator_ids:
                a = self.agents[cid]
                f = a.outputs_last_tick.get("free_A", 0) + a.outputs_last_tick.get("free_B", 0)
                total_free += f
                if a._gift_reward_pending > 0:  # 本 tick 收过奖励
                    gift_free += f
            if total_free > 0:
                pollution_ratio = gift_free / total_free
                strength = cfg.get("gift_signal_pollution_strength", 1.0)
                # 无料声誉信号退化: 污染占比越高, 所有无料 γ 越低
                pollution_factor = max(0.0, 1.0 - strength * pollution_ratio)
            self._gift_pollution_factor = pollution_factor  # 诊断用

        for cid in alive_creator_ids:
            cr = self.agents[cid]
            agg = records.get(cid, {"paid_A": 0, "paid_B": 0,
                                    "free_A": 0, "free_B": 0,
                                    "revenue": 0.0, "consumers": set()})

            revenue = agg["revenue"]
            marginal_cost = (cr.outputs_last_tick["paid_A"] * cfg["mc_paid_A"]
                             + cr.outputs_last_tick["paid_B"] * cfg["mc_paid_B"]
                             ) * self._macro_cpi  # 名义成本随 CPI
            # 赠予外部奖励走 u_A 利润通道 (让声誉投资型把做无料当"赚钱")
            gift_pending = cr._gift_reward_pending
            cr._gift_reward_pending = 0.0
            profit = revenue - marginal_cost + gift_pending
            cr.capital_L += revenue
            cr.cum_sales_revenue += revenue   # 仅算销售, 不含 exogenous_income

            old_rep = cr.reputation
            # 无料声誉贡献受 lemon-market 污染折扣 (被商业动机无料拖累整体信任)
            gain = (agg["paid_A"] * cfg["rep_per_unit_paid_A"]
                    + agg["paid_B"] * cfg["rep_per_unit_paid_B"]
                    + agg["free_A"] * cfg["rep_per_unit_free_A"] * pollution_factor
                    + agg["free_B"] * cfg["rep_per_unit_free_B"] * pollution_factor)
            cr.reputation = cfg["rep_decay"] * cr.reputation + gain
            delta_rep = cr.reputation - old_rep

            social_units = int(agg["free_A"]) + int(agg["free_B"])
            expression_units = (cr.outputs_last_tick["free_A"]
                                + cr.outputs_last_tick["free_B"])
            # 赶稿期 u_D 加成 (兴奋于创作活动本身)
            if state == "rush":
                expression_units = expression_units + cfg["event_prep_expression_bonus"]
            anchor_count = len(agg["consumers"])

            effort_spent = sum(
                cr.outputs_last_tick[t] * cfg[f"effort_{t}"]
                for t in ASSET_TYPES)
            # 过度产出疲劳 (挪用闲暇过多 → 身心负效应 → 额外精力损耗)
            effort_spent += getattr(cr, "_fatigue_pending", 0.0)
            cr._fatigue_pending = 0.0
            # 倦怠期: 额外热情损耗 (活动后的空虚)
            if state == "lull":
                effort_spent += cfg["event_lull_passion_drain"]

            cr.update_passion(cfg, profit, delta_rep, social_units,
                              expression_units, anchor_count, effort_spent)
            cr.interactions = anchor_count
            # ch04 官方 support_level 传导: 负值 → 每 tick 扣 passion
            sup = self._support_for_ip(cr.ip_id)
            if sup < 0 and cr.creator_alive:
                drain = cfg.get("support_passion_drain_per_tick", 0.0) * (-sup)
                cr.passion = max(0.0, cr.passion - drain)
                if cr.passion <= 0:
                    cr.creator_alive = False
            if cr.creator_alive:
                cr.last_alive_tick = self.tick

        # 已退出创作但仍是创作者: 声誉加速衰减
        for a in self._ever_creators:
            if not a.creator_alive:
                a.reputation *= cfg["dead_creator_rep_decay"]

        # 动机内生漂移: 每 creator 独立掷骰, 决定本 tick 是否反思
        if cfg.get("motivation_drift_enabled", False):
            p_reflect = cfg.get("motivation_reflect_prob", 0.0)
            if p_reflect > 0:
                for cr in self._alive_creators:
                    if self.rng.random() < p_reflect:
                        cr.reflect(cfg)

    def _update_demand_ema(self, records):
        """根据本 tick 实际销量更新需求预期 (用于下次报童决策)."""
        cfg = self.cfg
        alpha = cfg.get("demand_ema_alpha", 0.3)
        for cid, agg in records.items():
            cr = self.agents[cid]
            if not cr.is_creator:
                continue
            for k in ASSET_TYPES:
                observed = float(agg.get(k, 0.0))
                cr.demand_ema[k] = (alpha * observed
                                    + (1 - alpha) * cr.demand_ema.get(k, 1.0))

