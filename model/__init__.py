"""DOJIN 经济学 ABM 演化引擎 (组合各阶段 mixin)."""
from .core import CoreMixin
from .phases_market import MarketPhasesMixin
from .phases_lifecycle import LifecyclePhasesMixin
from .phases_ip import IPPhasesMixin
from .phases_event_org import EventOrgPhasesMixin
from .phases_macro import MacroPhasesMixin
from .phases_collab import CollabPhasesMixin
from .phases_record import RecordMixin


class DojinModel(
        CoreMixin,
        MarketPhasesMixin,
        LifecyclePhasesMixin,
        IPPhasesMixin,
        EventOrgPhasesMixin,
        MacroPhasesMixin,
        CollabPhasesMixin,
        RecordMixin,
):
    """同人圈 ABM 主模型.

    每 tick 演化循环 (step 编排):
      预算 -> 生产 -> 广播/扩散 -> 消费 -> 结算 -> 塌方
      -> 进出 -> IP/官方/展会方/合作 -> 漂移 -> 记录
    """


__all__ = ["DojinModel"]
