# -*- coding: utf-8 -*-
"""abm_dojin_econ — 同人圈 DOJIN 经济学 Agent-Based Model.

整理自 simulation/ 单文件原型, 拆分为:
  config/   按主题解耦的参数 (合并为扁平 CONFIG, 每参数就近标注设计理念)
  agents/   Agent 类 (按身份拆 mixin: 消费者/创作者/展会方/官方)
  model/    DojinModel 引擎 (按阶段拆 mixin: 市场/生命周期/IP/展会方/宏观/合作/记录)
  run.py    主程序 (运行 + 打印状态)

快速开始:
    from abm_dojin_econ import DojinModel, CONFIG
    model = DojinModel(CONFIG)
    history = model.run()
"""
from .config import CONFIG
from .model import DojinModel
from .agents import Agent

__all__ = ["DojinModel", "Agent", "CONFIG"]
