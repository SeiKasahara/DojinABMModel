# -*- coding: utf-8 -*-
"""官方 IP 持有者参数 (ch04 双边市场第三方) + 创作者自立门户路径.

每个 IP 一个 official (起源为商业实体, q_i 偏 q_A 主导).
关键决策 support_level ∈ [-1,+1]: >0 扶持 (返图/补贴), =0 放任 (东方模式), <0 打压 (DMCA).
商业再投资正循环: 营收 → capital → 再投资内容 → release 脉冲 → K↑ → 营收↑ (IP 马太引擎).
"""

OFFICIAL = {
    # ====== 启用与画像 ======
    "official_enabled": True,
    "n_officials_per_ip": 1,
    "official_q_A_mean": 0.55,          # 比 creator(~0.20) 商业化得多
    "official_q_A_std":  0.20,          # 但也有少数 q_D 主导的原生爱好者

    # ====== 初始资本与热度 ======
    "official_initial_capital": 500.0,
    "official_initial_K": 5.0,          # 起步很冷 (跟现实新 IP 一致)
    "official_K_decay": 0.998,          # 自然衰减 (~0.2%/tick, 跨季 ~22%)
    "official_K_per_creator_output": 0.008,  # 创作者输出反哺 K (同人主做留存非拉新)

    # ====== release 脉冲 + 商业再投资正循环 (IP 马太主引擎) ======
    "official_K_release_pulse": 30.0,   # 官方发布【基准】热度脉冲 (再投资=0 时)
    "official_release_interval_min": 80,   # 最短发布间隔 (~3 月)
    "official_release_interval_max": 240,  # 最长 (~8 月)
    "official_reinvest_beta_a": 2.0,    # 投资风格 Beta(a,b): 激进=投入比例高/赌大IP
    "official_reinvest_beta_b": 2.0,
    "official_reinvest_ratio_max": 0.45,# 满激进时每次发布投入 capital 比例上限
    "official_reinvest_ref": 1200.0,    # 投资参考额 (脉冲增益基准)
    "official_reinvest_pulse_gain": 40.0,   # 投资=ref 时额外脉冲 (基准 30 之上)
    "official_reinvest_pulse_exp": 0.6, # 脉冲对投资的弹性 (凹: 边际递减)
    # 内容成功度随机 (投钱不保证爆款): quality~LogNormal(E=1), 用脚投票
    "official_release_quality_sigma": 0.55,
    "official_release_freq_capital_factor": 0.00008,  # capital 高 → 发布更频繁

    # ====== 运营成本 / 营收 / 退出 ======
    "official_ops_cost_per_tick": 1.5,  # 公司运营成本
    "official_bankruptcy_threshold": -2000,  # 投资赌错耗尽 → 退出
    "official_decision_interval": 120,  # 每季评估一次
    "official_revenue_per_consumer": 0.3,    # 每 IP-aligned 消费者每 tick 贡献
    # 营收对 K 【饱和】(预算有限, 切断爆炸正反馈)
    "official_revenue_K_bonus": 2.0,    # K 满时营收最多 (1+bonus)=3 倍
    "official_revenue_K_half": 250.0,   # 半饱和点

    # ====== 对同人的传导 (support_level → 创作者) ======
    "support_passion_drain_per_tick": 0.4,  # support=-1 时该 IP creator 每 tick 扣
    "support_broadcast_boost_max": 0.6,     # support=+1 时 broadcast signal ×(1+0.6)
    "official_baseline_support_at_qA0":  0.5,   # q_A=0 → +0.5 (爱好者型扶持)
    "official_baseline_support_at_qA1": -0.6,   # q_A=1 → -0.6 (纯商业打压)

    # ====== 创作者自立门户 (稀路径 B, 类似京阿尼起源, 触发极少) ======
    "creator_to_official_min_rep": 200,
    "creator_to_official_min_capital": 5000,
    "creator_to_official_min_qA": 0.50,
    "creator_to_official_prob_per_tick": 0.00005,  # 命中所有阈值后的触发率
}
