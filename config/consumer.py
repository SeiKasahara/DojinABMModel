# -*- coding: utf-8 -*-
"""消费者参数: 类型/停留概率 + 预算与收入分层 + 注意力 + 印象 + 关系 + 探索流量.

核心机制: 顺序遭遇 satisficing (走到摊位→决定停不停→买不买) + 承诺购买 (老粉)
+ 关系门控 + 印象贝叶斯漂移. DOJIN 命题 (CES 替代弹性、γ 不可压缩) 由聚合结果检验.
"""

CONSUMER = {
    # ====== 跨类替代弹性 (理论参照, 由聚合结果检验) ======
    # σ_T = 1/(1-ρ_T); ρ_T<0 → σ_T<1 → A(本子)/B(谷子) 互补
    "rho_T": -0.5,                      # 顶层 CES: A/B 跨类
    "rho_H": 0.5,                       # 层内 CES (同类不同作者): σ_H=2 → 替代品
    "rho_L": 0.5,

    # ====== 消费者类型分布 (异质性强) ======
    # 类型 → 4 个停留概率: (老粉 vs 路人) × (A 本子 vs B 谷子).
    # 遭遇时再乘 fit(内容契合) 与 impression(印象分) 作为犹豫量.
    "frac_type_A": 0.5,                 # A_priority 型占比
    # (A_priority 型: 老粉本子必停, 谷子看心情; 路人主要看本子)
    "p_stop_A_strong_A_type": 0.90,     # 老粉本子: 必停
    "p_stop_B_strong_A_type": 0.25,     # 老粉谷子: 看心情
    "p_stop_A_weak_A_type":   0.45,     # 路过熟悉摊位看本子
    "p_stop_B_weak_A_type":   0.10,     # 路过熟悉摊位看谷子
    # (balanced 型: 两类大致对称)
    "p_stop_A_strong_B_type": 0.65,
    "p_stop_B_strong_B_type": 0.55,
    "p_stop_A_weak_B_type":   0.30,
    "p_stop_B_weak_B_type":   0.30,
    "p_stop_noise_std": 0.08,           # 每人 p_stop 上加噪声 (个体异质)

    # ====== 消费者预算 m ======
    "base_income_per_tick": 6.0,        # 中位"在职"基准, 实际 = base × income_factor
    "recession_income_factor": 1.0,     # < 1 → 衰退/债务模式 (试 0.5 观察死亡螺旋)
    "budget_carry_factor": 0.0,         # 0=不结余; 0~1=部分结余到下 tick

    # ====== 收入分层 (中国城镇可支配 + 同人占可支配 5-15%) ======
    # 在职 ~4500 RMB/月 (factor≈1), 学生 ~1500 (≈0.3), 高薪 ~12000 (≈2.4)
    "income_frac_student":       0.55,
    "income_frac_working":       0.35,
    "income_frac_professional":  0.10,
    "income_factor_student":     0.30,
    "income_factor_student_std": 0.10,
    "income_factor_working":     1.00,
    "income_factor_working_std": 0.25,
    "income_factor_professional":     2.40,
    "income_factor_professional_std": 0.60,

    # ====== 印象 & 怀疑度 (贝叶斯学习) ======
    # 学习率 = (1 - α_Bayes) · (1 - skepticism); 信息富有者(W_j 大)学得快
    "info_wealth_min": 0.1,             # 闲暇/搜寻时间 W_j 下界
    "info_wealth_max": 0.9,
    "alpha_bayes_base": 0.75,           # 先验权重基线 (劣等品: W_j↑ → α↓)
    # 外部激励 y>0 → 大家都为补贴 po → 全局怀疑度抬升 → 信号被打折
    "external_incentive_y": 0.0,        # 0 = baseline (无平台补贴)
    "skepticism_y_coef": 0.5,           # skepticism = clip(y·coef, 0, 0.9)
    "free_sincerity_bonus": 0.05,       # 自由接触诚意分 (y 高时打折)

    # ====== 关系矩阵 r_ij (门控 + 承诺涌现) ======
    "relationship_threshold": 0.05,     # r < 此值视为无关系 (门控关闭)
    # commitment 不用硬阈值: commit_weight = r/(commit_scale+r) ∈ [0,1] 平滑涌现
    "commit_scale_median": 0.30,        # LogNormal 中位 (易上头 vs 慢热异质)
    "commit_scale_lognorm_std": 0.6,
    "relationship_decay": 0.93,         # 1 周不接触老粉关系剩 ~60%
    "relationship_growth_paid": 0.25,   # 购买后关系增长
    "relationship_growth_free": 0.12,   # 收到无料后关系增长
    "relationship_init_on_discover": 0.06,  # 新发现创作者的初始关系
    "commitment_cooloff_rate": 0.20,    # 老粉想买没买着 → 关系冷淡幅度

    # ====== 漫展参与异质性 (消费者侧) ======
    # 每人 event_goer_prob ~ Beta(0.6,0.6) U 型: 多数人要么纯线上要么常去
    "event_goer_alpha": 0.6,
    "event_goer_beta":  0.6,

    # ====== 探索流量 (顺序遭遇模式) ======
    # 漫展模式 (仅当 tick 去了的人): 大量摊位 + 陌生面孔; 线上模式: 慢刷时间线
    "n_explore_familiar_event":  15,    # 漫展逛多少熟悉摊位
    "n_explore_familiar_online":  4,    # 平时刷多少熟悉创作者
    "n_stranger_event":           8,    # 漫展走过多少完全陌生摊位
    "n_stranger_online":          1,    # 平时偶尔被推荐的陌生人
    "stranger_attention_factor": 0.4,   # 陌生人 stop_prob 折扣

    # ====== 注意力 (退坑机制) ======
    "initial_attention_min": 60.0,
    "initial_attention_max": 150.0,
    "attention_decay_per_tick": 1.0,    # 基础衰减 (2-5 月不活跃就退坑)
    "attention_decay_saturation_amp": 0.6,  # 圈子拥挤(N/M 高)→ 噪声多 → 衰减加快
    "attention_boost_per_consume": 0.20,    # 每消费一件回血
    "attention_cap": 200.0,             # 上限 (再爱也饱和)
    "life_event_quit_prob": 0.0008,     # 生活事件随机退坑 (~25%/年)

    # ====== 新消费者注意力 (入坑初值) ======
    "new_consumer_attention_min": 50.0,
    "new_consumer_attention_max": 130.0,
}
