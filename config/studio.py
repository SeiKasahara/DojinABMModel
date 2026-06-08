# -*- coding: utf-8 -*-
"""同人社团参数: 重复合作 N+ 次的 dyad 升格为持久组织.

studio = 重复合作积累的"品牌"复利. 成员从社团 brand 分红 (声誉/热情),
brand 衰减或成员凋零则解散. 是 C_net 之上的更高阶组织涌现.
"""

STUDIO = {
    "studio_enabled": True,
    "studio_form_threshold": 3,         # C_net edge weight 达此触发组团
    "studio_initial_brand": 3.0,        # 组建瞬间种子 brand (= 之前累积合作复利)
    "studio_brand_per_collab": 1.0,     # 成员每次合作给品牌的贡献
    "studio_brand_per_tick_decay": 0.999,   # 品牌自然衰减
    "studio_member_rep_share": 0.02,    # 成员每 tick 从 brand 获取的声誉
    "studio_member_passion_share": 0.05,# 成员每 tick 从 brand 获取的热情
    "studio_max_members": 5,            # 持久组织规模上限
    "studio_dissolve_brand_threshold": 1.0,  # brand 低于此值 → 解散
}
