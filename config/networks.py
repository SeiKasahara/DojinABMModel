# -*- coding: utf-8 -*-
"""网络与传播参数: 双层网络 M/G + 创作者合作网 C + 主动广播 + 记忆 + 口碑.

M 网络 (市场, BA 无标度): 付费内容扩散; G 网络 (无料, Jackson-Rogers 朋友圈): 无料扩散.
广播经注意力竞争 + 声誉门控 → 大圈子的 Matthew 效应 (新人在大圈子里几乎听不见).
"""

NETWORKS = {
    # ====== 市场网络 M (BA 优先连接, 无标度) ======
    "M_BA_m": 2,                        # 新节点连接边数
    "p_tri_market": 0.20,              # 推荐算法三元闭包概率
    "new_consumer_M_edges": 2,         # 新消费者入网 M 边数 (按度+声誉优先连接)

    # ====== 无料网络 G (Jackson-Rogers 朋友圈) ======
    "G_initial_k": 4,                  # 初始平均度
    "G_s_rand": 0.30,                  # 随机遇见概率
    "p_reciprocity": 0.65,            # 互惠回路概率
    "new_consumer_G_edges": 3,         # 新消费者入网 G 边数

    # ====== 信号扩散 + Matthew 效应 ======
    # 一个 tick 内 K 个 broadcast 抵同一 recipient → 1/sqrt(K) 摊薄;
    # 声誉门控 signal_strength = rep/(rep+thr): rep=0→~min, rep=500→0.94
    "max_signals_per_tick": 14,
    "diffusion_decay_per_hop": 0.5,
    "broadcast_attention_threshold": 30.0,  # 声誉门控半饱和点
    "broadcast_min_signal_strength": 0.10,  # 新人最低触达 (被淹没但非零)

    # ====== 主动广播 + 消费者记忆 ======
    # 创作者每 tick 主动选 1 件广播; 沿 M(付费)/G(无料) 扩散; 不在记忆中无法被消费
    "broadcast_enabled": True,
    "broadcast_effort_cost": 0.3,       # 广播耗精力 (po图/写宣发)
    "broadcast_passion_threshold": 35.0,# 此值以下广播概率开始衰减 (心累)
    "broadcast_min_prob": 0.12,         # 极度低落时仍偶发广播
    "broadcast_reach_hops_M": 2,        # 付费扩散跳数 (原 po + 1 转发)
    "broadcast_reach_hops_G": 3,        # 无料扩散更远 (更易转发)
    "memory_initial": 1.0,              # 收到广播后初始记忆强度
    "memory_decay": 0.93,               # 每 tick 记忆衰减 (慢忘)
    "memory_threshold": 0.12,           # 记忆 > 此值才"知道这位创作者"
    "memory_reinforce_per_consume": 0.8,# 消费后记忆强化
    "event_random_encounter_count": 8,  # 活动 tick 允许的随机邂逅数
    "word_of_mouth_prob": 0.25,         # 消费后向 G 邻居安利概率
    "word_of_mouth_strength": 0.4,      # 安利建立的记忆强度

    # ====== 创作者合作网络 C (联动/合志/二创) ======
    "collab_enabled": True,
    "lambda_collab_per_tick": 1.2,      # 每 tick 期望合作对数 (Poisson)
    "collab_dist_coef": 4.0,            # 内容距离衰减 (大 → 只跟相近合作)
    "collab_preferential_factor": 1.5,  # 已有合作边的偏好乘数
    "collab_passion_boost": 6.0,        # 合作单次热情加成 (经 q_E 通道)
    "collab_rep_boost": 1.0,            # 合作单次双方声誉加成
    "collab_edge_decay": 0.97,          # 合作边权每 tick 衰减
    "collab_min_weight": 0.3,           # 边权低于此值则移除
}
