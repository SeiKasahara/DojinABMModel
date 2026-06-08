# 同人圈 DOJIN 经济学 Agent-Based Model。

## 运行

```bash
python -m abm_dojin_econ.run
```

或作为库使用：

```python
from abm_dojin_econ import DojinModel, CONFIG

model = DojinModel(CONFIG)
history = model.run()  
```

## 目录结构

```
abm_dojin_econ/
├─ config/            参数按主题解耦, 合并为扁平 CONFIG (引擎仍用 cfg["key"] 访问)
│  ├─ simulation.py     规模 / 种子 / 三角度量 / 可视化
│  ├─ consumer.py       消费者: 类型 / 预算 / 收入 / 注意力 / 印象 / 关系 / 探索
│  ├─ creator.py        创作者: 动机 q_i / 时间精力 / 价格报童 / 声誉热情 / 塌方 / 转化
│  ├─ ip.py             IP 圈层: 生灭 / 壁垒 / 迁移 / Bass 入坑 / 市场容量
│  ├─ networks.py       双层网络 M/G + 合作网 C + 广播 / 记忆 / 口碑
│  ├─ event_org.py      展会方 (ch09) + 活动脉冲
│  ├─ official.py       官方 IP 持有者 (ch04) + 自立门户
│  ├─ macro.py          宏观趋势 + 真实外生冲击 + 铁拳事件
│  ├─ studio.py         同人社团
│  └─ __init__.py       合并 + 重复键检测 → CONFIG
├─ agents/            Agent 类按身份拆 mixin
│  ├─ base.py           资产常量 + 动机向量采样
│  ├─ consumer.py       ConsumerMixin (注意力停时 + 印象贝叶斯)
│  ├─ creator.py        CreatorMixin (生产/印量/广播/热情/反思/库存)
│  ├─ event_org.py      EventOrgMixin (展会方决策)
│  ├─ official.py       OfficialMixin (官方决策)
│  └─ agent.py          具体 Agent (__slots__ + __init__ + content_position)
├─ model/             DojinModel 引擎按阶段拆 mixin
│  ├─ core.py           初始化 / step 编排 / 缓存 / 主循环
│  ├─ phases_market.py     预算 / 生产 / 广播 / 扩散 / 消费 / 结算
│  ├─ phases_lifecycle.py  塌方 / 回响 / 外生收入 / 清仓 / 生活事件 / 进出
│  ├─ phases_ip.py         官方运营 / IP 涌现与生死 / 迁移 / 漂移
│  ├─ phases_event_org.py  展会方相位 / 涌现 / 决策 / 结算
│  ├─ phases_macro.py      宏观趋势 / 真实冲击 / 铁拳
│  ├─ phases_collab.py     合作网 + 同人社团
│  ├─ phases_record.py     历史时序 + 快照
│  └─ __init__.py          组合各 mixin → DojinModel
└─ run.py             主程序
```

