# -*- coding: utf-8 -*-
"""展会方参数 (ch09 平台型 agent) + 同人活动脉冲.

起源: 想做平台的同人爱好者 (自身有 q_i/passion/capital), 从有经验消费者中涌现.
决策: 每个漫展周期前 satisficing 调价 (奥地利学派素人版: aggressiveness + 累积 skill),
不跑 Pigou 公式. 多 org 并存, 声誉竞争 → 平台型不可能三角.
漫展周期由各 org 自主决定 (50-120 tick), 不是全局 setting.
"""

EVENT_ORG = {
    # ====== 启用与数量 ======
    "event_org_enabled": True,
    "n_event_orgs": 0,                  # 初始 org 数 (默认 0; 涌现产生)
    "max_event_orgs": 3,                # 涌现上限 (CP/IDO/萤火虫等)

    # ====== 涌现条件 (从有经验消费者中) ======
    "org_emergence_prob_per_tick": 0.002,
    "org_emergence_min_creators": 10,   # 市场要有足够内容支撑
    "org_emergence_min_age": 200,       # 创始人在圈 ≥ N tick (~6 月经验沉淀)
    "org_emergence_min_attention": 50,  # 仍然投入

    # ====== 负债容忍 + 破产 (奥地利学派: 允许试错, 失败有边界) ======
    "org_debt_tolerance": -5000,        # 素人办展通常先垫钱
    "org_bankruptcy_threshold": -15000, # 超此值永久破产撤离

    # ====== 素人决策: aggressiveness (Beta) + skill (累积式) ======
    "org_aggressiveness_beta_a": 2.5,   # Beta(a,b), a>b 偏激进
    "org_aggressiveness_beta_b": 2.0,
    "org_initial_skill": 0.0,           # 出道素人初始 0
    "org_skill_per_success": 0.05,      # 单次盈利 → skill+
    "org_skill_per_failure": -0.10,     # 单次亏损 → skill- (惩罚更重)
    "org_decision_noise_base": 0.40,    # 决策噪声基础 (素人), skill 高时减小
    "org_decision_noise_skill_decay": 0.5,   # noise = base×(1-skill×decay)

    # ====== 单次塌方 (奥地利"创造性破坏") ======
    "org_collapse_loss_ratio": 0.5,     # 单次亏损 > venue_cost×此值 → 塌方
    "org_collapse_rep_multiplier": 0.4, # 塌方扣声誉到 40%
    "org_collapse_passion_loss": 30.0,

    # ====== 周期错开 (None=各 org 随机抽 offset; list=显式指定) ======
    "org_cycle_offsets": None,

    # ====== IP 定位 (ch09 二维稀缺性的 IP 扩展) ======
    "org_comprehensive_prob": 0.3,      # 综合展概率 (其余为单 IP Only 展)
    "org_only_cross_ip_penalty": 0.15,  # only 展对非目标 IP score × 0.15

    # ====== 声誉竞争 (ch09 §8.2 平台型不可能三角反馈) ======
    "org_initial_reputation": 1.0,
    "org_rep_per_attendee":   0.005,    # 每参与者 → 声誉
    "org_rep_per_atmosphere": 0.05,     # 单位氛围 → 声誉
    "org_rep_decay_per_tick": 0.997,    # 平时缓慢衰减
    "org_choice_temp":        1.5,      # 选 org softmax 温度 (大→更随机)
    "org_price_penalty":      0.05,     # 单位价格 → 选择 score 折扣

    # ====== 初始资本 & 定价 (跟 mc/budget 量级匹配以 bootstrap) ======
    "org_initial_capital": 60.0,
    "org_initial_passion": 120.0,
    "org_p_ticket_init": 1.0,           # 入场费 (vs 漫展时 budget≈21)
    "org_p_booth_init":  1.5,           # 基础摊位费 (vs creator capital≈30)
    "org_p_ticket_min":  0.0,
    "org_p_ticket_max":  8.0,
    "org_p_booth_min":   0.3,
    "org_p_booth_max":   12.0,
    "org_anchor_theta_threshold": 30.0, # 锚定租户 (ch09 §6.3): 高 θ 享折扣
    "org_anchor_discount":        0.7,
    "org_price_adjust_step": 0.10,      # satisficing 调价幅度

    # ====== 成本 / 热情 / 退出 (5+ 年长期运营, 衰减要缓) ======
    "org_ops_cost_per_tick": 0.2,       # 平时成本 (~3%/tick of base_income)
    "org_event_venue_cost":  40.0,      # 单次办展场地成本
    "org_passion_per_profit": 0.05,
    "org_passion_per_atmosphere": 5.0,
    "org_passion_decay_per_tick": 0.05,
    "org_event_passion_cost":    5.0,

    # ====== 同人活动脉冲 (漫展周期相位) ======
    "event_enabled": True,
    "event_period_default": 70,         # fallback: org 禁用时全局周期 (~2.3 月)
    "org_event_period_min": 50,         # org 周期下限 (~1.7 月, 高频小展)
    "org_event_period_max": 120,        # org 周期上限 (~4 月, 大型年度展)
    "org_event_period_adjust": 5,       # 每次 satisficing 调整步长 (tick)
    "event_prep_window": 8,             # 赶稿期: effort cap + u_D 加成
    "event_post_lull": 5,               # 倦怠期: 额外热情损耗
    "event_demand_multiplier": 3.5,     # 活动当 tick 消费者预算倍增
    "event_prep_effort_mult": 1.6,      # 赶稿期精力上限倍数
    "event_prep_expression_bonus": 0.4, # 赶稿期 q_D 通道额外加成 (兴奋)
    "event_lull_passion_drain": 4.0,    # 倦怠期每 tick 额外热情损耗
}
