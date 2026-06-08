"""Agent 共享基元: 资产类型常量 + 动机向量采样.

4 类资产 = 付费本子(paid_A)/付费谷子(paid_B)/无料高投入(free_A)/无料量产(free_B).
"""
import numpy as np

ASSET_TYPES = ("paid_A", "paid_B", "free_A", "free_B")
PAID_TYPES = ("paid_A", "paid_B")
FREE_TYPES = ("free_A", "free_B")


def sample_motivation_q(rng: np.random.Generator, cfg: dict) -> np.ndarray:
    """采样动机向量 q_i ∈ Δ⁴ (双峰分布 q_A + 可生存性下界).

    70.7% 不敏感型 (q_A 低), 15.9% 高度敏感型 (q_A 高), 其余中间型.
    并强制 q_B + q_D + q_E ≥ omega_floor (用爱发电下界).
    """
    r = rng.random()
    if r < cfg["frac_insensitive"]:
        q_A = rng.uniform(cfg["q_A_low_min"], cfg["q_A_low_max"])
    elif r < cfg["frac_insensitive"] + cfg["frac_sensitive"]:
        q_A = rng.uniform(cfg["q_A_high_min"], cfg["q_A_high_max"])
    else:
        q_A = rng.uniform(cfg["q_A_mid_min"], cfg["q_A_mid_max"])

    # 剩余权重分给 B/D/E
    remain = 1.0 - q_A
    # 强制非声誉通道总和不低于 ω_floor
    floor = cfg["omega_floor"]
    if remain < floor:
        # 重新规整 q_A 给非声誉通道留下 ω_floor
        q_A = 1.0 - floor
        remain = floor

    # Dirichlet 采样剩余三通道; α<1 让分布两极化 (千人千面: 有人极致社交,
    # 有人极致表达, 有人极致人际, 而不是温吞中庸)
    alpha = cfg.get("q_BDE_dirichlet_alpha", 1.0)
    raw = rng.dirichlet(np.full(3, alpha))
    q_B, q_D, q_E = raw * remain
    return np.array([q_A, q_B, q_D, q_E], dtype=np.float64)
