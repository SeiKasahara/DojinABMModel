# -*- coding: utf-8 -*-
"""模拟基础参数 + 不可能三角度量 + 可视化输出.

时间尺度: 1 tick ≈ 1 日; max_ticks=7300 → 20 年 (跨多代创作者 + IP 兴衰).
初始世界只有 consumer + official(持 IP 的商业实体); creator 从 consumer 涌现,
event_org 从有经验消费者涌现 (见 ip / official / event_org 配置).
"""

SIMULATION = {
    # ====== 模拟规模与种子 ======
    "num_agents": 80,                  # 初始 agent 数 (小市场, 贴近真实社团规模)
    "initial_creator_fraction": 0.0,   # tick 0 创作者占比 (0 = 全靠内生转化涌现)
    "max_ticks": 7300,                 # 20 年 (1 tick ≈ 1 日), 容纳 IP 与世代更替
    "preference_dims": 2,              # 偏好/内容坐标维数 (2D 便于可视化与距离计算)
    "random_seed": 42,                 # 固定种子 → 结果可复现

    # ====== 不可能三角 (B/G/E) 度量窗口 ======
    # E = 新人可进入性: 窗口内出生的创作者达到正声誉阈值的比例
    "newcomer_window": 60,             # 新创作者跟踪窗口 (~2 月, 观察能否成单)
    "newcomer_rep_threshold": 4.0,     # 视为"获得正声誉积累"的阈值

    # ====== 可视化 / 落盘 ======
    "snapshot_interval": 10,           # 每 N tick 存一次创作者/网络/偏好快照
    "output_dir": "output",            # 图与数据输出目录
    "figure_dpi": 150,                 # 出图分辨率
    "animation_fps": 4,                # 动画帧率 (若启用)
    "max_render_nodes": 500,           # 网络图最大渲染节点 (防大图卡死)
}
