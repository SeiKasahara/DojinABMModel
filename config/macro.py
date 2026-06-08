# -*- coding: utf-8 -*-
"""宏观经济趋势 + 真实外生冲击 + 铁拳事件 (政府文化管制).

宏观: 名义收入 (→ 名义预算/营收) 与 CPI (→ 名义价格/成本) 分离建模,
实际购买力 = 名义/CPI 涌现 (含通缩年). 关闭即纯内生.
真实冲击: 2000-2020 中国二次元/宏观事件, tick 0 = 2000-01-01, 365 tick = 1 年.
铁拳: 一次性大规模冲击 + 持续后遗症 (自我审查 + 平台收紧); 默认关闭以观察理想演化.
"""

MACRO = {
    # ====== 宏观经济趋势 (名义收入 + CPI 年度插值) ======
    "enable_macro_trend": True,
    # 城镇人均可支配收入名义指数 (2000=1.0; 2020≈7x)
    "macro_nominal_income_yearly": [
        1.00, 1.13, 1.28, 1.43, 1.59,   # 2000-2004
        1.67, 1.88, 2.18, 2.52, 2.78,   # 2005-2009
        3.04, 3.43, 3.81, 4.20, 4.58,   # 2010-2014
        4.97, 5.36, 5.79, 6.24, 6.66,   # 2015-2019
        6.98,                            # 2020
    ],
    # CPI 累计指数 (2000=1.0; 2020≈1.58x); 含 2002/2009 通缩 (指数回落)
    "macro_cpi_yearly": [
        1.000, 1.007, 0.999, 1.011, 1.051,   # 2000-2004 (2002 通缩)
        1.070, 1.086, 1.138, 1.205, 1.197,   # 2005-2009 (2008 高通胀, 2009 通缩)
        1.236, 1.303, 1.337, 1.372, 1.399,   # 2010-2014 (2011 高通胀)
        1.419, 1.448, 1.471, 1.502, 1.545,   # 2015-2019
        1.583,                                # 2020
    ],

    # ====== 真实外生冲击 (每条在 [start,end] 生效, 乘性叠加) ======
    "enable_real_shocks": True,
    "real_shocks": [
        # 2003 SARS: 漫展全停半年, 经济下降, 但居家时间多反而入坑加速
        {"name": "SARS_2003", "start": 1095, "end": 1290,
         "alpha_mult": 1.4,           # 居家上网入坑率 ↑
         "budget_mult": 0.85,         # 经济下行
         "event_force_skip": True},   # 漫展归零
        # 2008 全球金融危机 (中国受冲击较温和但仍可见)
        {"name": "Crisis_2008", "start": 2920, "end": 3285,
         "budget_mult": 0.78,
         "collapse_mult": 1.4,        # 信心崩塌易触发
         "exogenous_mult": 0.7},      # 兼职机会减少
        # 2008 奥运后文化开放 (二次元商业化前夜)
        {"name": "PostOlympic", "start": 3100, "end": 3650,
         "alpha_mult": 1.3},
        # 2010-2013 B 站雏形 + 微博崛起 (信息聚合升级)
        {"name": "PlatformRise", "start": 3650, "end": 4745,
         "alpha_mult": 1.4,
         "info_flow_mult": 1.6},
        # 2012 微博清查同人圈 (短期 6 个月)
        {"name": "Weibo_Crackdown_2012", "start": 4380, "end": 4560,
         "collapse_mult": 2.2,
         "alpha_mult": 0.55},
        # 2014-2015 二次元资本热 (大量公司投资 IP)
        {"name": "CapitalBoom_2014", "start": 5110, "end": 5840,
         "exogenous_mult": 1.6,       # 商单/直播渠道多
         "alpha_mult": 1.4},
        # 2015 B 站破圈 (大量年轻人涌入)
        {"name": "BilibiliBreakout", "start": 5475, "end": 5840,
         "alpha_mult": 2.8,           # 入坑爆发
         "info_flow_mult": 1.8},
        # 2017-2018 网文清理 + 同人圈监管
        {"name": "Regulation_2017", "start": 6205, "end": 6570,
         "collapse_mult": 2.0,
         "alpha_mult": 0.65,
         "exogenous_mult": 0.7},
        # 2019 米哈游崛起 / 原神前夜 (新 IP 强力官方进场)
        {"name": "miHoYo_Rise", "start": 6935, "end": 7150,
         "alpha_mult": 1.6,
         "force_new_ip_prob": 0.05},  # 加大外部 IP 进入概率
        # 2020 新冠 (sim 末尾, 仅捕捉初冲击)
        {"name": "Pandemic_2020", "start": 7250, "end": 7300,
         "event_force_skip": True,
         "budget_mult": 0.65,
         "info_flow_mult": 1.4},
    ],

    # ====== 铁拳事件 (默认关闭) ======
    "crackdown_enabled": False,
    "crackdown_tick": 1000,             # 触发时间
    # ---- 主事件 ----
    "crackdown_target_qA_threshold": 0.30,  # q_A > 此值的创作者被点名 (流量大易盯)
    "crackdown_target_ratio": 0.50,         # 被点名群体实际被打比例
    "crackdown_target_ips": [0],            # 整圈下架的 IP id 列表
    "crackdown_kill_paid_inventory": 0.70,  # 全市场付费库存销毁比例 (下架)
    "crackdown_kill_free_inventory": 0.20,  # 无料库存削减 (删帖)
    "crackdown_memory_purge_rate": 0.40,    # 消费者记忆 × 此值 (删帖让人忘)
    "crackdown_capital_freeze": 0.30,       # 资本冻结比例
    "crackdown_consumer_attention_hit": 25.0,  # 消费者注意力打击 (心灰意冷)
    # ---- 后遗症期 ----
    "post_crackdown_duration": 250,
    "post_crackdown_broadcast_decay": 0.40, # 广播扩散概率折扣 (平台收紧)
    "post_crackdown_paid_passion_drain": 1.5,  # 付费创作者每 tick 额外热情消耗
    "post_crackdown_entry_factor": 0.4,     # 新消费者进入速率折扣
    "post_crackdown_collapse_amplifier": 2.5,  # 塌方概率放大 (风声鹤唳)
    "post_crackdown_event_cancelled_window": 140,   # 头部 N tick 漫展完全停办
    "post_crackdown_event_demand_factor": 0.50,     # 恢复后预算倍增折扣
    "post_crackdown_event_effort_factor": 0.65,     # 恢复后赶稿强度折扣
}
