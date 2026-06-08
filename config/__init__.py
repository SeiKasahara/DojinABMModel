# -*- coding: utf-8 -*-
"""
子模块:
  simulation  规模/种子/三角度量/可视化
  consumer    消费者: 类型/预算/收入/注意力/印象/关系/探索
  creator     创作者: 动机/时间精力/价格报童/声誉热情/塌方/转化
  ip          IP 圈层: 生灭/壁垒/迁移/Bass 入坑/市场容量
  networks    双层网络 M/G + 合作网 C + 广播/记忆/口碑
  event_org   展会方 (ch09) + 活动脉冲
  official    官方 IP 持有者 (ch04) + 自立门户
  macro       宏观趋势 + 真实外生冲击 + 铁拳
  studio      同人社团
"""
from .simulation import SIMULATION
from .consumer import CONSUMER
from .creator import CREATOR
from .ip import IP
from .networks import NETWORKS
from .event_org import EVENT_ORG
from .official import OFFICIAL
from .macro import MACRO
from .studio import STUDIO

_GROUPS = {
    "simulation": SIMULATION,
    "consumer": CONSUMER,
    "creator": CREATOR,
    "ip": IP,
    "networks": NETWORKS,
    "event_org": EVENT_ORG,
    "official": OFFICIAL,
    "macro": MACRO,
    "studio": STUDIO,
}


def _build_config() -> dict:
    """合并所有子配置, 检测跨模块重复键."""
    merged: dict = {}
    owner: dict = {}
    for group_name, group in _GROUPS.items():
        for key, val in group.items():
            if key in merged:
                raise ValueError(
                    f"配置键 '{key}' 在 [{owner[key]}] 与 [{group_name}] 中重复定义")
            merged[key] = val
            owner[key] = group_name
    return merged


CONFIG = _build_config()

__all__ = ["CONFIG"]
