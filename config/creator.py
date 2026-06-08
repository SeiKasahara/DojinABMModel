# -*- coding: utf-8 -*-
"""创作者参数: 动机 q_i + 漂移 + 时间/精力双约束 + 价格/报童 + 声誉/热情 + 塌方 + 转化.

动机 q_i ∈ Δ⁴ = [q_A 声誉投资, q_B 社交, q_D 纯表达, q_E 人际定点].
退坑只看热情 W_i (允许负债); 时间 T_i 与精力 W_i 双约束 Leontief 生产.
"""

CREATOR = {
    # ====== 动机 q_i ∈ Δ⁴ (双峰分布) ======
    # 70.7% 对反馈不敏感(q_A 低), 15.9% 高度敏感(q_A 高), 其余中间型
    "frac_insensitive": 0.65,           # q_A 低桶 (给中间桶腾位)
    "frac_sensitive":   0.20,           # q_A 高桶
    "q_A_low_min":  0.00,
    "q_A_low_max":  0.22,
    "q_A_high_min": 0.55,
    "q_A_high_max": 0.95,               # 允许更极端的商业化作者
    "q_A_mid_min":  0.22,
    "q_A_mid_max":  0.55,
    # B/D/E 浓度 (Dirichlet α=1=uniform): 比例任意但不极端单选
    "q_BDE_dirichlet_alpha": 1.0,
    "product_affinity_alpha": 1.0,      # 产品组合(paidA/paidB/freeA/freeB)偏好浓度
    # 可生存性下界 ω_floor: q_B+q_D+q_E ≥ floor (用爱发电动机须能抗信号污染)
    "omega_floor": 0.05,

    # ====== 动机内生漂移 (经验驱动 + anchor 锚定) ======
    # target = anchor×α + evidence×(1-α); anchor 防同质化, floor 防通道消亡
    "motivation_drift_enabled": True,
    "motivation_reflect_prob": 0.017,   # ~每 60 tick(2 月)反思一次
    "motivation_drift_rate": 0.10,      # 每次反思朝 target 移动比例 (跨年慢演化)
    "motivation_anchor_weight": 0.50,   # target 中 anchor 占比 (保留个性)
    "motivation_floor": 0.02,           # 每通道最低保留
    "motivation_raw_ema_alpha": 0.05,   # raw 反馈 EMA 平滑 (~20 tick 记忆)
    # 各通道 raw 信号规一化常数 (典型量级, 用于跨通道比较)
    "motivation_norm_A": 3.0,           # 利润 + Δθ 典型量级
    "motivation_norm_B": 2.5,           # social_units 加权
    "motivation_norm_D": 1.5,           # expression_units 加权
    "motivation_norm_E": 5.0,           # anchor_count 加权

    # ====== 创作者状态初始化 ======
    "initial_passion_min": 70.0,
    "initial_passion_max": 130.0,
    "initial_reputation_min": 0.0,
    "initial_reputation_max": 8.0,
    "initial_capital_min": 6.0,
    "initial_capital_max": 30.0,

    # ====== 时间禀赋 T_i (ch02 投资组合, 与收入【反向】) ======
    # 学生闲暇多(1.4x), 在职中(1.0x), 职业党少(0.7x); 实际投入由挪用意愿+疲劳调
    "time_factor_student":       1.40,
    "time_factor_student_std":   0.30,
    "time_factor_working":       1.00,
    "time_factor_working_std":   0.25,
    "time_factor_professional":      0.70,
    "time_factor_professional_std":  0.15,
    "time_budget_per_tick":  6.0,       # 中位在职每 tick 时间预算 (Leontief 第二约束)
    # 各资产耗时 (A 类耗时 >> B 类; 无料/付费同工序同耗时)
    "time_paid_A": 3.0,
    "time_paid_B": 1.2,
    "time_free_A": 2.5,
    "time_free_B": 0.8,
    # 闲暇挪用意愿: 实际投入 = 闲暇上限 × divert; divert 由热情决定 (有上限要吃饭睡觉)
    "leisure_divert_base": 0.35,        # 热情=0 也挪 35% 闲暇
    "leisure_divert_cap":  0.75,        # 热情满档最多挪 75%
    "leisure_divert_passion_ref": 120.0,
    # 凸疲劳: 挪用【绝对】时间越多越累 (身心负效应, 凸压制过度产出)
    "fatigue_coef":      5.0,
    "fatigue_free_hours": 2.5,          # 此投入以下不累 (中位投入健康)
    "fatigue_exp":       2.0,           # 凸 (超出部分平方惩罚)
    # 时间可用度动态 (正面退坑 + 资源释放回坑): 商业接稿/生活占用 → 产能受限 → 恢复
    "time_recover_rate":   0.015,       # 每 tick 恢复 (~67 tick≈2 月)
    "time_occupy_prob_student":      0.002,  # 学生占用率低
    "time_occupy_prob_working":      0.005,
    "time_occupy_prob_professional": 0.008,  # 职业党高 (商业接稿频繁)
    "time_occupy_depth_min": 0.3,       # 单次占用使可用度降 30%-80%
    "time_occupy_depth_max": 0.8,

    # ====== 精力消耗 E_i(a) ======
    "effort_paid_A": 3.0,
    "effort_paid_B": 1.5,
    "effort_free_A": 1.0,
    "effort_free_B": 0.6,
    "effort_budget_ratio": 0.30,        # 每 tick 可投入精力 = passion × ratio
    "effort_budget_cap": 9.0,           # 单 tick 精力上限

    # ====== 价格 (homogeneous within class, per-creator 内生 markup) ======
    "price_paid_A": 6.0,                # 本子单价 (初始, 后续按市场内生)
    "price_paid_B": 3.0,                # 谷子单价
    "price_initial_std": 0.30,          # 初始价格 lognormal σ (声望/页数差异大)
    "price_elasticity": 0.6,            # _encounter stop 概率的价格弹性
    "price_review_period_ticks": 180,   # 半年评审一次 (对齐真实重定价节奏)
    "price_review_period_std":   30,    # ±30 tick (个体节奏差异)
    "price_adjust_rate": 0.05,          # 单次评审最大幅度
    "price_paid_A_floor": 1.0,
    "price_paid_A_ceiling": 30.0,
    "price_paid_B_floor": 0.5,
    "price_paid_B_ceiling": 15.0,

    # ====== 报童印量 (adaptive newsvendor) ======
    "demand_ema_alpha": 0.4,            # 上次销量 EMA 平滑
    "print_qty_base_margin": 0.20,      # demand_ema 上加的基础余量
    "print_qty_qA_coef": 0.5,           # q_A 高 → 胆子大额外加印
    "print_qty_max": 25,                # 单次预印上限
    "print_margin_adjust_up": 0.05,     # 缺货 → margin↑ (服务水平拉高)
    "print_margin_adjust_down": 0.03,   # 清仓 → margin↓ (止损)
    "print_margin_floor": 0.05,
    "print_margin_ceiling": 1.50,
    "clearance_window_ticks": 12,       # 库存超此 tick 未售 → 清仓
    "clearance_passion_hit_per_unit": 0.4,  # 清仓单位精神打击 (经 u_A 按 q_A 加权)

    # ====== 资本与负债 (允许负债, 退坑只看热情) ======
    # 无料也有物理印刷成本 (签绘/夹页/试阅本: 纸钱不因免费消失)
    "mc_paid_A": 1.8,                   # 本子印刷成本
    "mc_paid_B": 0.6,                   # 谷子成本
    "mc_free_A": 0.5,                   # 限定签绘 / 定制原画 (单件高)
    "mc_free_B": 0.1,                   # 夹页 / Pixiv 公开图 (量产小卡)
    "capital_decay": 0.98,
    # 负债非线性敏感: debt_cost = factor·|L|^exp (exp>1 → 越债越敏感)
    "debt_passion_cost_factor": 0.05,
    "debt_sensitivity_exp": 1.4,
    # 债务压力分配: 任谁都头疼一点 + q_A 加权额外敏感 (用 operating_margin 非 capital_L)
    "debt_signal_flat_share": 0.30,
    "debt_signal_qa_share": 0.70,
    # 外生补贴清债 (打工/家人/灵感), 按 income_tier 异质, 不抹平本质亏损
    "exogenous_income_prob": 0.06,
    "exogenous_income_min": 3.0,
    "exogenous_income_max": 14.0,

    # ====== 声誉演化 θ_i ======
    # θ(t+1) = ρ_decay·θ + Σ γ_j·qty; γ 排序: free_A > paid_A > free_B > paid_B
    "rep_decay": 0.95,
    "rep_per_unit_free_A": 1.2,         # γ 最强 (高投入赠予, 0 利润噪声)
    "rep_per_unit_paid_A": 1.0,         # 次之 (高投入但有利润动机)
    "rep_per_unit_free_B": 0.5,         # 第三 (低投入赠予)
    "rep_per_unit_paid_B": 0.3,         # 最弱 (低投入且有利润)
    "dead_creator_rep_decay": 0.8,      # 退创后声誉加速衰减

    # ====== 热情 W_i 更新 (按 q_i 通道分解) ======
    # W(t+1) = W + u_A + u_B + u_D + u_E - effort - pollution - debt_cost
    "passion_signal_pollution": 0.10,   # 背景污染 (刷评论/看负反馈永在成本)
    "passion_per_profit": 0.30,         # u_A: 利润
    "passion_per_rep_gain": 1.0,        # u_A: Δθ
    "passion_per_social": 0.9,          # u_B: 社交单位
    "passion_per_expression": 1.0,      # u_D: 表达单位 (产出本身=满足, 恒非负)
    "passion_per_anchor": 1.3,          # u_E: 人际定点
    # 退创后被动回响: 老作品余音 → 慢回升; 越过阈值回坑
    "passive_recovery_rate": 0.08,      # r_rest = rate·max(0,θ)
    "return_threshold": 25.0,           # 热情回升至此则 creator_alive 恢复

    # ====== 塌方事件 p_collapse (反抢劫效应由机制自然涌现) ======
    "p_collapse": 0.0015,               # 创作者塌方率 ~40%/年
    "collapse_rep_retain": 0.20,        # 声誉削减到 20%
    "collapse_passion_hit": 25.0,
    "collapse_contagion_hops": 2,       # 沿 M 网络传染跳数
    "collapse_contagion_passion": 6.0,
    "collapse_contagion_rep_factor": 0.85,

    # ====== 消费者 → 创作者 转化 (内生涌现) ======
    "creator_conversion_prob_per_tick": 0.0008,
    "creator_conversion_age_factor": 0.00002,   # 在圈越久越可能转创作
    "creator_conversion_min_attention": 30.0,
    "new_creator_passion_min": 50.0,
    "new_creator_passion_max": 90.0,
    "new_creator_capital_min": 4.0,
    "new_creator_capital_max": 12.0,

    # ====== 作品库存 / 长尾 ======
    # 主清理由报童 clearance_window 完成; inventory_decay 仅做轻微光环褪色
    "inventory_decay": 0.985,
    "inventory_visibility_eps": 0.5,    # 库存 > 此值仍可被发现

    # ====== 赠予外部奖励实验 (cs-external-incentive 验证) ======
    # 平台对发布无料给货币奖励 y>0 → 吸引高 q_A 也做无料 → 信号污染 → 长期未必增
    "gift_external_reward": 0.0,        # 每件无料货币奖励 (0=baseline)
    "gift_reward_qA_pull": 3.0,         # 奖励对高 q_A 做无料的吸引强度
    "gift_signal_pollution_strength": 0.7,  # 0=无污染, 1=满污染 (0.7=留 30% 信号)

    # ====== 创作者参展 (倾向由 q_i 决定, 实际去否 = base × 热情因子) ======
    "creator_passion_attend_threshold": 60.0,  # 热情远低于此几乎不想去
    "creator_event_passion_cost": 8.0,         # 一次摆摊耗 8 点热情
}
