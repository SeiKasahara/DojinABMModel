# -*- coding: utf-8 -*-
"""IP 圈层参数: 多峰偏好 = IP / 生灭 / 壁垒 / 迁移 / Bass 入坑 / 市场容量.

偏好坐标多峰 ≡ IP 圈层 (dict-based, 可生灭, ip_id 单调递增不重用).
IP 由官方持有: 官方破产 → 孤儿期 → 无替代/无 creator 维持则消亡.
新 IP 不从消费者演化, 主路径是外部商业实体进入 (见 official 配置).
"""

IP = {
    # ====== IP 数量与坐标 ======
    "preference_n_initial_modes": 5,    # 初始 IP 数 (后续可生灭)
    "max_n_ips": 10,                    # 上限 (防失控)
    "preference_mode_std": 0.10,        # 吸引子噪声: 越小 → 圈层越聚集

    # ====== IP 生死 (官方破产后) ======
    "ip_orphan_grace_ticks": 365,       # 官方退出后 1 年内可被替代
    "ip_death_min_creator_output": 1,   # 此值以下视为无内容供给 → 可死
    "ip_orphan_replace_prob_mult": 3.0, # 孤儿 IP 顶替倍率 (相对外部新进入)

    # ====== 新 IP 涌现 (外部实体, semi-emergent) ======
    "ip_external_entry_prob_per_tick": 0.0008,  # 每 tick 基础率
    "ip_external_entry_K_threshold": 200,       # 平均 K 高于此才有新 IP 想进

    # ====== 创作者圈跳 (跟热度走) ======
    # 高 q_A 商业化作者在原 IP 凉透时跳坑; 低 q_A 爱好者守圈
    "creator_jump_prob_base": 0.001,    # 满足触发条件后的基础概率
    "creator_jump_K_threshold": 0.4,    # 原 IP K/avg < 此值 → 视为"圈凉"
    "creator_jump_qA_min": 0.40,        # 低于此值不跳 (爱好者)

    # ====== IP 圈层壁垒 (跨 IP 大幅折扣) ======
    "ip_enabled": True,
    "cross_ip_content_penalty": 0.45,   # 跨 IP content_fit 乘数 (<1)
    "cross_ip_broadcast_decay": 0.30,   # 跨 IP 广播到达记忆乘数

    # ====== 个体 IP 迁移 + 代际忠诚 ======
    "ip_migration_prob": 0.0015,        # 个体每 tick 迁移概率
    "ip_migration_K_weight": True,      # 倾向往高 K (热门 IP) 迁移
    # loyalty = 1/(1+age/tau): tau=365 → 1 年降到 0.5, 5 年降到 0.16
    "ip_loyalty_tau_ticks": 365,
    "ip_loyalty_floor": 0.10,           # 衰减下限 (永留 10% 跳圈意愿)

    # ====== 每个IP市场容量 ======
    # 每 IP 出生抽卡， niche_breadth ~ LogNormal (固有题材覆盖宽度), M_i 固有不变.
    # rate_i = (α + β·N_i) × (K_i/K_base)^γ × max(0, 1-N_i/M_i)
    # "作品不可能常青" 由 K_i 自然衰减体现 (K↓ → rate↓ 即使 N_i<<M_i)
    "ip_M_floor":        50,             # 任何题材的底部潜在受众
    "ip_M_amp":          300,            # niche_breadth 系数
    "ip_niche_lognorm_mean":  0.0,       # LogNormal mean (log 空间) → exp(0)=1 中位
    "ip_niche_lognorm_std":   0.7,       # spread 大 (题材热度差异)
    "ip_K_gamma":        1.0,            # K^γ 调制指数
    "bass_K_baseline": 50.0,             # K=此值时 K 修正项 = 1
    "bass_innovation": 0.05,             # 自发关注率 α (与 N 无关)
    "bass_imitation_per_active": 0.0015, # 口碑传染率 β (每已入圈人口贡献)
    "lambda_entry_consumer": 0.3,        # baseline 创新者率 (旧兼容注入)
    "ip_competition_decay_amp": 0.001,   # IP 间注意力竞争: K 相对位置对衰减的振幅

    # ====== 偏好模式漂移 (IP 内容微变) ======
    # 整模式生灭由 emergence/death 负责; 此处仅坐标随机游走
    "preference_drift_enabled": True,
    "preference_mode_drift_std": 0.008,
}
