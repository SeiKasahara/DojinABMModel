import math
import numpy as np

from .base import ASSET_TYPES, PAID_TYPES, FREE_TYPES, sample_motivation_q

class CreatorMixin:
    """创作者行为: 生产/印量/广播/热情/反思/库存/被动回响."""
    __slots__ = ()

    def init_as_creator(self, passion: float, reputation: float,
                        capital: float, motivation_q: np.ndarray,
                        birth_tick: int):
        self.is_creator = True
        self.creator_alive = True
        self.passion = passion
        self.reputation = reputation
        self.capital_L = capital
        self.motivation_q = motivation_q.copy()
        self.motivation_anchor = motivation_q.copy()
        self.birth_tick = birth_tick
        self._compute_event_attendance_base()
        self._invalidate_content_cache()

    def become_creator(self, passion: float, capital: float,
                       motivation_q: np.ndarray, birth_tick: int):
        self.is_creator = True
        self.creator_alive = True
        self.passion = passion
        self.reputation = 0.0
        self.capital_L = capital
        self.motivation_q = motivation_q.copy()
        self.motivation_anchor = motivation_q.copy()
        self.birth_tick = birth_tick
        self._compute_event_attendance_base()
        self._invalidate_content_cache()

    def _compute_event_attendance_base(self):
        """从 q_i 推出参展基线倾向.
        高 q_A (想曝光) / q_B (想认识同好) / q_E (想见老朋友) → 想去
        高 q_D (纯表达) → 可以纯在 Pixiv 上, 没必要去
        """
        qA, qB, qD, qE = self.motivation_q
        self.event_attendance_base = float(np.clip(
            0.85 * qA + 0.70 * qB + 0.55 * qE + 0.15 * qD,
            0.0, 1.0))

    def _print_qty(self, asset: str, cfg: dict) -> int:
        """内生 newsvendor: per-creator margin_ema (适应缺货/清仓反馈) + q_A 信心.

        adaptive: 长期缺货 → margin↑ (服务水平拉高);
                 长期清仓 → margin↓ (止损).
        """
        est = max(0.5, self.demand_ema.get(asset, 1.0))
        qA = self.motivation_q[0]
        margin = self.print_margin_ema + cfg["print_qty_qA_coef"] * qA
        qty = int(round(est * (1.0 + margin)))
        return max(1, min(qty, cfg["print_qty_max"]))

    def update_print_margin(self, cfg: dict, stockout_signal: bool,
                            clearance_signal: bool):
        """每 tick 末调整 margin_ema. 仅信号方向影响, 不同步反馈."""
        up = cfg.get("print_margin_adjust_up", 0.05)
        down = cfg.get("print_margin_adjust_down", 0.03)
        floor = cfg.get("print_margin_floor", 0.05)
        ceil_ = cfg.get("print_margin_ceiling", 1.5)
        if stockout_signal and not clearance_signal:
            self.print_margin_ema = min(ceil_, self.print_margin_ema + up)
        elif clearance_signal and not stockout_signal:
            self.print_margin_ema = max(floor, self.print_margin_ema - down)

    def accumulate_signals(self, stockout_signal: bool, clearance_signal: bool):
        """每 tick 累积窗口信号 (用于半年期价格评审)."""
        if stockout_signal:
            self._stockout_window_count += 1
        if clearance_signal:
            self._clearance_window_count += 1

    def maybe_review_pricing(self, cfg: dict, current_tick: int,
                             rng: np.random.Generator) -> bool:
        """每 ~6 个月触发一次定价评审: 累积窗口信号决定涨/降.
        触发即重置窗口 + 下个评审日期.
        Returns True if reviewed.
        """
        if current_tick < self.next_price_review_tick:
            return False
        rate = cfg.get("price_adjust_rate", 0.05)
        floor_A = cfg.get("price_paid_A_floor", 1.0)
        ceil_A = cfg.get("price_paid_A_ceiling", 30.0)
        floor_B = cfg.get("price_paid_B_floor", 0.5)
        ceil_B = cfg.get("price_paid_B_ceiling", 15.0)
        # 窗口净缺货 vs 净清仓 — 跨期累积压力定方向
        diff = self._stockout_window_count - self._clearance_window_count
        if diff > 0:
            self.price_paid_A = min(ceil_A, self.price_paid_A * (1 + rate))
            self.price_paid_B = min(ceil_B, self.price_paid_B * (1 + rate))
        elif diff < 0:
            self.price_paid_A = max(floor_A, self.price_paid_A * (1 - rate))
            self.price_paid_B = max(floor_B, self.price_paid_B * (1 - rate))
        # 重置窗口 + 安排下一次评审
        self._stockout_window_count = 0
        self._clearance_window_count = 0
        period = cfg.get("price_review_period_ticks", 180)
        period_std = cfg.get("price_review_period_std", 30)
        self.next_price_review_tick = current_tick + int(rng.integers(
            max(1, period - period_std), period + period_std + 1))
        return True

    def _add_batch(self, asset: str, qty: float, mc: float):
        """新作入库 (一个 SKU 一个 batch, qty = 印量)."""
        self.inventory_batches[asset].append(
            {"qty": qty, "age": 0, "mc": mc})
        self.inventory_stock[asset] += qty

    def update_time_availability(self, cfg: dict, rng: np.random.Generator):
        """时间可用度动态 (ch02 §positive-exit 正面退坑 + 资源释放回坑).
        商业接稿/生活阶段占用 → 可用度骤降 → 同人产能受限 (正面退坑);
        占用结束 → mean-reverting 逐步恢复 → 资源释放回坑 (无需热情重建).
        职业党占用率高 (商业接稿频繁), 学生低.
        """
        if not self.creator_alive:
            return
        # 恢复: 向 1 逼近
        if self.time_availability < 1.0:
            self.time_availability = min(
                1.0, self.time_availability + cfg.get("time_recover_rate", 0.015))
        # 占用冲击 (概率跟收入分层挂钩)
        tier = getattr(self, "income_tier", "working")
        p_occ = cfg.get(f"time_occupy_prob_{tier}", 0.005)
        if rng.random() < p_occ:
            depth = rng.uniform(cfg.get("time_occupy_depth_min", 0.3),
                                cfg.get("time_occupy_depth_max", 0.8))
            self.time_availability *= (1.0 - depth)

    def decide_production(self, cfg: dict, rng: np.random.Generator,
                          effort_cap_mult: float = 1.0,
                          macro_cpi: float = 1.0) -> dict[str, int]:
        """根据 q_i / passion 选 4 类资产; 付费类按报童模型决定印量.

        - outputs 计的是 SKU 数 (创作了几件作品)
        - 每个付费 SKU 印 print_qty 份 (newsvendor), 全额扣 mc · qty 资本
        - 免费 SKU 印 1 份 (一张图就是一张图)
        """
        outputs = {a: 0 for a in ASSET_TYPES}
        if not self.creator_alive:
            return outputs

        # 精力预算 W_i (热情驱动)
        budget = min(self.passion * cfg["effort_budget_ratio"],
                     cfg["effort_budget_cap"] * effort_cap_mult)
        # 闲暇上限 T_i (ch02 第二约束): 基线禀赋 × 动态可用度
        leisure_cap = (cfg.get("time_budget_per_tick", 6.0)
                       * getattr(self, "time_factor", 1.0)
                       * getattr(self, "time_availability", 1.0)
                       * effort_cap_mult)
        # 挪用意愿: 实际投入 = 闲暇上限 × divert, divert 由热情决定 (热情高才愿牺牲闲暇)
        d_base = cfg.get("leisure_divert_base", 0.35)
        d_cap = cfg.get("leisure_divert_cap", 0.75)
        d_ref = cfg.get("leisure_divert_passion_ref", 120.0)
        divert = d_base + (d_cap - d_base) * min(1.0, self.passion / max(d_ref, 1.0))
        time_budget = leisure_cap * divert
        qA, qB, qD, qE = self.motivation_q
        # q 加权 × 个人产品偏好 (千人千面: 同样 q 不同人有不同 paid/free 偏好)
        pa = self.product_affinity
        # 赠予外部奖励: 让无料对声誉投资型(高 q_A)也有吸引力 (现在无料也"有钱赚")
        gift_reward = cfg.get("gift_external_reward", 0.0)
        gift_pull = (cfg.get("gift_reward_qA_pull", 3.0) * gift_reward * qA
                     if gift_reward > 0 else 0.0)
        weights = {
            "paid_A": (qA + 0.25 * qE) * pa[0],
            "paid_B": (0.4 * qA + 0.25 * qE) * pa[1],
            "free_A": (qB + 0.30 * qE + gift_pull) * pa[2],
            "free_B": (qD + 0.20 * qB + gift_pull) * pa[3],
        }
        total_w = sum(weights.values())
        if total_w <= 0:
            return outputs
        types = list(weights.keys())
        # 用 stdlib random.choices (纯 C, 不走 numpy ufunc 链)
        # rng 是 numpy 但是 random.choices 用 stdlib 的 random
        # 为保持 seed 一致性, 用 rng 抽一个 cumulative threshold
        probs_raw = [weights[t] for t in types]
        cum = []
        s = 0.0
        for p in probs_raw:
            s += p
            cum.append(s)

        max_iter = 12
        # Leontief 生产: 每件作品同时消耗精力 + 时间, 任一预算耗尽即停产
        while budget > 0 and time_budget > 0 and max_iter > 0:
            max_iter -= 1
            r = float(rng.random()) * s
            for i, threshold in enumerate(cum):
                if r < threshold:
                    chosen = types[i]
                    break
            else:
                chosen = types[-1]

            cost = cfg[f"effort_{chosen}"]
            time_cost = cfg.get(f"time_{chosen}", cost)
            # min(精力, 时间) 双约束: 任一不够都做不了这件
            if cost > budget or time_cost > time_budget:
                break

            budget -= cost
            time_budget -= time_cost
            outputs[chosen] += 1

            mc = cfg[f"mc_{chosen}"]
            if chosen in ("paid_A", "paid_B"):
                print_qty = self._print_qty(chosen, cfg)
            else:
                # 无料: 1 件 SKU (签绘=单件定制; 夹页=1 份/批)
                # 但仍要付印刷成本 (纸钱不是因免费就消失)
                print_qty = 1
                # 赠予外部奖励: 平台给做无料的人发钱 (走 u_A 利润通道)
                if gift_reward > 0:
                    self.capital_L += gift_reward
                    self._gift_reward_pending += gift_reward
                    self.cum_gift_reward += gift_reward
            # 名义印刷成本 = 实际成本 × CPI (成本通胀; 跟 revenue×CPI 抵消保加价率不变)
            cost = print_qty * mc * macro_cpi
            self.capital_L -= cost
            self.cum_printing_cost += cost
            self._add_batch(chosen, float(print_qty), mc)

        # 凸疲劳: 本 tick 挪用【绝对】时间越多越累 (身心负效应, 凸压制过度产出)
        # time_budget 初始 = leisure_cap × divert; 剩余 time_budget 是没用掉的
        time_used = leisure_cap * divert - time_budget
        excess = time_used - cfg.get("fatigue_free_hours", 3.0)
        if excess > 0:
            self._fatigue_pending = (cfg.get("fatigue_coef", 3.0)
                                     * excess ** cfg.get("fatigue_exp", 2.0))
        else:
            self._fatigue_pending = 0.0

        self.outputs_last_tick = outputs
        return outputs

    def consume_inventory(self, asset: str, qty: float) -> float:
        """从库存批次按比例扣 qty 件; 返回实际扣除量."""
        batches = self.inventory_batches[asset]
        total = sum(b["qty"] for b in batches)
        if total <= 0 or qty <= 0:
            return 0.0
        actual = min(qty, total)
        for b in batches:
            b["qty"] = max(0.0, b["qty"] - actual * (b["qty"] / total))
        self.inventory_batches[asset] = [
            b for b in batches if b["qty"] > 0.01]
        self.inventory_stock[asset] = max(
            0.0, self.inventory_stock[asset] - actual)
        return actual

    def age_and_clear_inventory(self, cfg: dict) -> tuple[float, float]:
        """库存批次老化 + 超期清仓.
        Returns (cleared_qty_total, passion_hit).
        """
        if not self.is_creator:
            return 0.0, 0.0
        window = cfg.get("clearance_window_ticks", 999)
        cleared_qty = 0.0
        for asset in ASSET_TYPES:
            kept = []
            for b in self.inventory_batches[asset]:
                b["age"] += 1
                if b["age"] > window:
                    cleared_qty += b["qty"]
                    self.inventory_stock[asset] = max(
                        0.0, self.inventory_stock[asset] - b["qty"])
                else:
                    kept.append(b)
            self.inventory_batches[asset] = kept
        # 精神打击 (滞销=自我怀疑), 经 u_A 通道按 q_A 加权
        hit = (cleared_qty * cfg["clearance_passion_hit_per_unit"]
               * self.motivation_q[0])
        return cleared_qty, hit

    def decide_broadcast(self, cfg: dict,
                         rng: np.random.Generator) -> str | None:
        """要 po 什么? 看心情 + 看库存 + 自己的偏好顺序, satisficing.

        (1) 没库存 → 不发
        (2) 心情 (passion) 低 → 大概率不想 po (心累)
        (3) 想 po 时, 按主导动机的偏好顺序遭遇库存, 第一个有货的就发出去:
            A 主导: 想宣传新本子   → paid_A → free_A → paid_B → free_B
            B 主导: 想认识同好     → free_A → free_B → paid_A → paid_B
            D 主导: 画完就发       → free_A → free_B → paid_A → paid_B
            E 主导: 偶尔精挑发     → free_A → paid_A → free_B → paid_B
        没有概率打分, 没有 sort. 顺着自己的偏好走, 第一个 acceptable 的就接受.
        """
        if not self.creator_alive or not cfg.get("broadcast_enabled", False):
            self.last_broadcast = None
            return None

        # 心情决定有没有想 po 的力气
        thr = cfg.get("broadcast_passion_threshold", 0.0)
        min_p = cfg.get("broadcast_min_prob", 1.0)
        if thr > 0:
            ratio = self.passion / max(thr, 1e-6)
            bcast_prob = max(min_p,
                             1.0 / (1.0 + np.exp(-2.0 * (ratio - 1.0))))
            if rng.random() > bcast_prob:
                self.last_broadcast = None
                return None

        # 按主导动机决定偏好顺序
        qA, qB, qD, qE = self.motivation_q
        dom = int(np.argmax([qA, qB, qD, qE]))
        if dom == 0:    # A 主导
            order = ("paid_A", "free_A", "paid_B", "free_B")
        elif dom == 1:  # B 主导
            order = ("free_A", "free_B", "paid_A", "paid_B")
        elif dom == 2:  # D 主导
            order = ("free_A", "free_B", "paid_A", "paid_B")
        else:           # E 主导
            order = ("free_A", "paid_A", "free_B", "paid_B")

        # satisficing: 沿顺序遭遇库存, 第一个有货的就发
        for asset in order:
            if self.inventory_stock.get(asset, 0.0) > 0.5:
                self.passion = max(0.0,
                                   self.passion - cfg["broadcast_effort_cost"])
                self.last_broadcast = asset
                return asset

        self.last_broadcast = None
        return None

    def _debt_signal(self, cfg: dict) -> float:
        """负债压力信号 (走 u_A 通道, q_A 加权后扣 passion).
        用 operating_margin (cum_sales - cum_printing) NOT capital_L,
        否则被 exogenous_income 抹平后异质性失效 (用户明确要求债务不被外部补充掩盖).
        """
        margin = self.cum_sales_revenue - self.cum_printing_cost
        if margin >= 0:
            return 0.0
        debt = -margin
        return -cfg["debt_passion_cost_factor"] * (
            debt ** cfg["debt_sensitivity_exp"])

    def update_passion(self, cfg: dict, profit: float, delta_rep: float,
                       social_units: int, expression_units: int,
                       anchor_count: int, effort_spent: float,
                       collapse_signal: float = 0.0):
        """这次做完心情怎么样.

        创作者不在脑子里求和 u_A+u_B+u_D+u_E; 但「这次有钱没」「有人喜欢没」
        「自己爽了没」「跟谁深化了关系」这四件事对不同人重要程度不同.
        q_i 就是这个差异权重. 我们把当期反应按这些权重转化为心情变化.

        副作用: 同时累积各通道 raw 反馈 EMA (供反思用; 不被 q_i 加权 →
        反映「如果我多投入这个方向应得多少」).
        """
        if not self.creator_alive:
            return
        qA, qB, qD, qE = self.motivation_q

        # 各通道 raw 信号 (假设 q_X=1 时的应得反馈)
        raw_A = (cfg["passion_per_profit"] * profit
                 + cfg["passion_per_rep_gain"] * delta_rep
                 + collapse_signal)
        raw_B = cfg["passion_per_social"] * social_units
        raw_D = cfg["passion_per_expression"] * max(0, expression_units)
        raw_E = cfg["passion_per_anchor"] * anchor_count

        mood = qA * raw_A + qB * raw_B + qD * raw_D + qE * raw_E

        # 负债压力: 任谁都头疼一点 (flat_share), q_A 加权额外敏感 (q_a_share)
        debt_sig = self._debt_signal(cfg)  # ≤ 0
        flat_share = cfg.get("debt_signal_flat_share", 0.3)
        q_a_share = cfg.get("debt_signal_qa_share", 0.7)
        debt_total = flat_share * debt_sig + q_a_share * qA * debt_sig

        self.passion += (mood
                         - effort_spent
                         - cfg["passion_signal_pollution"]
                         + debt_total)

        # raw EMA 更新 (供反思)
        a = cfg.get("motivation_raw_ema_alpha", 0.05)
        self.u_A_raw_ema = a * raw_A + (1 - a) * self.u_A_raw_ema
        self.u_B_raw_ema = a * raw_B + (1 - a) * self.u_B_raw_ema
        self.u_D_raw_ema = a * raw_D + (1 - a) * self.u_D_raw_ema
        self.u_E_raw_ema = a * raw_E + (1 - a) * self.u_E_raw_ema

        if self.passion <= 0:
            self.passion = 0.0
            self.creator_alive = False  # 停止生产; is_creator 仍为 True

    def reflect(self, cfg: dict):
        """周期性反思: 朝实际有反馈的通道漂移, 同时保留 anchor 内在底色.

        target = anchor × α + evidence × (1-α)
        evidence = softmax-like normalization of (raw_ema_k / norm_k)
        new_q = (1-rate) × current + rate × target, 再 floor 兜底.

        这是 q_i 内生异质漂移的核心: 每人的 evidence 由自己经验唯一决定,
        所以漂移方向必然异质. anchor 防止全员同质化; floor 防止任何通道消亡.
        """
        if not self.creator_alive:
            return
        raw = np.array([self.u_A_raw_ema, self.u_B_raw_ema,
                        self.u_D_raw_ema, self.u_E_raw_ema])
        norm = np.array([cfg["motivation_norm_A"], cfg["motivation_norm_B"],
                         cfg["motivation_norm_D"], cfg["motivation_norm_E"]])
        strength = np.maximum(0.0, raw / norm)
        # 加 baseline 0.1 让 raw=0 的通道也有微弱概率 (避免完全冻结)
        strength = strength + 0.1
        evidence = strength / strength.sum()

        anc_w = cfg.get("motivation_anchor_weight", 0.5)
        target = anc_w * self.motivation_anchor + (1 - anc_w) * evidence

        rate = cfg.get("motivation_drift_rate", 0.10)
        new_q = (1 - rate) * self.motivation_q + rate * target

        floor = cfg.get("motivation_floor", 0.02)
        new_q = np.maximum(new_q, floor)
        new_q = new_q / new_q.sum()
        self.motivation_q = new_q
        self.n_reflections += 1

        # 下游依赖 q_i 的派生量需重算
        self._compute_event_attendance_base()
        self._invalidate_content_cache()

    def passive_recovery(self, cfg: dict) -> bool:
        """退创创作者的被动回响: 老作品余音 r_rest ≥ 0, 慢回升.
        若 W 越过 return_threshold → 回坑 (creator_alive 复活).
        仍承担负债利息; 重债时无法回坑.
        Returns: 是否本 tick 回坑.
        """
        if not self.is_creator or self.creator_alive:
            return False
        rest_gain = cfg["passive_recovery_rate"] * max(0.0, self.reputation)
        # 被动回升时仍受负债拖累 (退创了但仍欠债)
        debt_sig = self._debt_signal(cfg)  # ≤ 0
        qA = float(self.motivation_q[0])
        flat = cfg.get("debt_signal_flat_share", 0.3)
        qa = cfg.get("debt_signal_qa_share", 0.7)
        debt_total = flat * debt_sig + qa * qA * debt_sig
        self.passion = max(0.0, self.passion + rest_gain + debt_total)
        if self.passion >= cfg["return_threshold"]:
            self.creator_alive = True
            return True
        return False

