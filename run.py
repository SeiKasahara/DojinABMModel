# -*- coding: utf-8 -*-
"""主程序: 运行模拟并打印状态.
"""
import time

from .config import CONFIG
from .model import DojinModel


def main(cfg: dict | None = None):
    cfg = (cfg or CONFIG).copy()

    print("=" * 64)
    print("  DOJIN 经济学 Agent-Based Model 模拟器")
    print("=" * 64)
    print(f"  总 Agent    : {cfg['num_agents']}")
    print(f"  最大步数    : {cfg['max_ticks']}")
    print(f"  随机种子    : {cfg['random_seed']}")
    print()

    print("[1/2] 初始化模型...")
    model = DojinModel(cfg)

    print(f"[2/2] 运行模拟 ({cfg['max_ticks']} ticks)...")
    t0 = time.time()
    history = model.run()
    print(f"  模拟耗时: {time.time() - t0:.1f}s")

    _print_summary(model, history, cfg)
    return model, history


def _print_summary(model, history, cfg):
    """末态摘要: 人口结构 + 不可能三角 + 动机混合."""
    final_active = sum(1 for a in model.agents if a.active)
    final_creators = sum(1 for a in model.agents if a.creator_alive)
    total_recruited = sum(history["new_consumers_tick"])
    total_converted = sum(history["new_creators_tick"])
    crisis_events = history.get("crisis_events", [])

    def last(key):
        v = history.get(key)
        return v[-1] if v else 0

    print()
    print("=" * 64)
    print("  模拟完成")
    print(f"  总步数      : {model.tick}")
    print(f"  活跃 Agent  : {final_active} / {len(model.agents)}"
          f"  (初始 {cfg['num_agents']} + 新增 {total_recruited})")
    print(f"  活跃创作者  : {final_creators}")
    print(f"  累计新转化  : {total_converted}")
    print(f"  塌方次数    : {len(crisis_events)}")
    print(f"  最终平均声誉: {last('avg_reputation'):.2f}")
    print(f"  最终平均资本: {last('avg_capital'):.2f}")
    print("  ----- 不可能三角 (末态) -----")
    print(f"    B 商业繁荣 (利润): {last('B_commercial'):.2f}")
    print(f"    G 无料供给率     : {last('G_free_supply'):.2f}")
    print(f"    E 新人可进入性   : {last('E_newcomer_access'):.2%}")
    print("  ----- 动机混合 (末态均值) -----")
    print(f"    q_A 声誉投资: {last('avg_q_A'):.3f}   q_B 社交连接: {last('avg_q_B'):.3f}")
    print(f"    q_D 纯表达  : {last('avg_q_D'):.3f}   q_E 人际定点: {last('avg_q_E'):.3f}")
    print("=" * 64)


if __name__ == "__main__":
    main()
