"""抽样核对的判定逻辑：逐字段比对、整体出租率/应收比对、问题分类。

设计要点：
- 抽样用固定种子（自写 LCG，不依赖 random.Random 的跨版本稳定性），保证"同种子必同样本"；
- 不一致的判定是"逐字段比对"，不是"整条字符串比"——后者会因字段顺序或
  无关列的变化误报；
- 整体比对是"迁移前 vs 迁移后"的两个聚合指标（出租率、应收总额），差异 > 0.5% 才列明细；
- 问题分类是显式枚举，无法归类的进"其他"，不允许出现无信息的"问题：无"。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import (CONTRACT_DIFF_KEYS, LEASE_DIFF_KEYS, OVERALL_KEYS, DIFF_THRESHOLD,
                     Contract, Lease)


# ---- 确定性抽样（自写 LCG，跨 Python 版本恒定） ----

class Lcg:
    """32 位整数线性同余，参数取自 glibc/Numerical Recipes 常用组合。

    只用整数运算，任何 Python 3.x 下结果一致，保证"同种子必同样本"。
    """

    def __init__(self, seed: int):
        self.state = seed & 0xFFFFFFFF or 1

    def next(self) -> int:
        self.state = (1103515245 * self.state + 12345) & 0xFFFFFFFF
        return self.state


def sample_indices(total: int, count: int, seed: int) -> list[int]:
    """从 [0,total) 里确定性抽取 count 个不重复下标。

    若 count >= total，返回全部；否则用 LCG 生成候选并拒绝已选中的
    （Fisher-Yates 风格），保证可复现且不重复。
    """
    if count >= total:
        return list(range(total))
    rng = Lcg(seed)
    pool = list(range(total))
    chosen: list[int] = []
    for _ in range(count):
        j = rng.next() % len(pool)
        chosen.append(pool.pop(j))
    return sorted(chosen)


# ---- 问题分类 ----

PROBLEM_CATEGORIES = ("字段错位", "时间截断", "关联错位", "丢失", "重复", "金额偏差", "其他")


def classify_problem(kind: str, key: str, expected: Any, actual: Any) -> str:
    """根据差异特征归因（显式、可测试）。

    - 期望有值、实际为空/缺 → 丢失
    - 时间字段且两侧互为前缀（截断）→ 时间截断
    - amount 字段且两侧都不等 → 金额偏差（迁移最容易出错的字段，单列出来）
    - 以 _no/_id 结尾的关联键且两侧都非空但不相等 → 关联错位
    - 同编号出现多于一次 → 重复（由调用方在出现次数>1 时给出）
    - 其余 → 字段错位
    """
    if expected is None or (isinstance(expected, str) and not expected.strip()):
        return "丢失"
    if actual is None or (isinstance(actual, str) and not actual.strip()):
        return "丢失"
    es, as_ = str(expected), str(actual)
    low = key.lower()
    if "date" in low or low.endswith("_at") or "start" in low or "end" in low:
        if as_.startswith(es) and len(as_) != len(es):
            return "时间截断"
        if es.startswith(as_) and len(es) != len(as_):
            return "时间截断"
    if key == "amount":
        return "金额偏差"
    if low.endswith("_no") or low.endswith("_id") or low == "contract_no":
        return "关联错位"
    return "字段错位"


# ---- 逐字段比对 ----

@dataclass
class DiffItem:
    record_kind: str      # contract / lease
    record_id: str        # 合同编号 / 租约ID
    field: str
    expected: Any
    actual: Any
    category: str


def diff_record(kind: str, rec_id: str, diff_keys, expected, actual) -> list[DiffItem]:
    """逐字段比对一条记录（期望 vs 实际），只比 diff_keys 白名单。"""
    out: list[DiffItem] = []
    if expected is None or actual is None:
        return out
    for k in diff_keys:
        ev = getattr(expected, k, None)
        av = getattr(actual, k, None)
        if ev != av:
            out.append(DiffItem(
                record_kind=kind, record_id=str(rec_id), field=k,
                expected=ev, actual=av, category=classify_problem(kind, k, ev, av)))
    return out


# ---- 整体比对（出租率、应收总额） ----

@dataclass
class OverallDiff:
    key: str                  # occupancy_rate / receivable_total
    before: float
    after: float
    diff_pct: float           # 相对差 (after-before)/before
    exceeds_threshold: bool


def overall_diff(before: dict[str, float], after: dict[str, float]) -> list[OverallDiff]:
    """比对两个聚合指标（出租率、应收总额），返回差异及是否超阈值。

    出租率用相对差；应收总额同样用相对差（金额量纲一致即可比）。
    """
    out: list[OverallDiff] = []
    for k in OVERALL_KEYS:
        b = float(before.get(k, 0.0))
        a = float(after.get(k, 0.0))
        pct = (a - b) / b if b else (0.0 if a == 0 else float("inf"))
        out.append(OverallDiff(
            key=k, before=b, after=a, diff_pct=pct,
            exceeds_threshold=abs(pct) > DIFF_THRESHOLD))
    return out
