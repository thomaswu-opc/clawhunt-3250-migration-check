"""迁移前后数据模型：合同、租约。

迁移核对的本质是"迁移值 vs 期望值"的逐字段比对，两侧字段用 dataclass 显式声明，
避免位置参数错位；不一致的判定集中在 DIFF_KEYS_ 常量里，一处改、全部跟随。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Contract:
    """历史合同：核对 合同编号 / 甲乙方 / 金额 / 起止日期 / 租约状态。"""

    contract_no: str          # 合同编号（主键）
    party_a: str              # 甲方
    party_b: str              # 乙方
    amount: float             # 合同金额
    start_date: str           # 起始日期
    end_date: str             # 终止日期
    contract_type: str        # 合同类型（用于覆盖"不同合同类型"的 AC-1）
    lease_status: str         # 租约状态


@dataclass
class Lease:
    """历史租约：核对 付款节点 / 关联工位 / 租约状态。"""

    lease_id: str             # 租约ID
    contract_no: str          # 关联合同编号（关联键）
    payment_node: str         # 付款节点
    workspace_ids: str        # 关联工位（逗号分隔或单值）
    lease_status: str         # 租约状态


# 逐条比对时使用的字段白名单。迁移可能引入新列或改列名，但核对只认这些
# "业务语义"字段——新增/重命名不进核对集，避免误报。
CONTRACT_DIFF_KEYS = ("contract_no", "party_a", "party_b", "amount",
                      "start_date", "end_date", "lease_status")
LEASE_DIFF_KEYS = ("payment_node", "workspace_ids", "lease_status")

# 整体比对的两个聚合指标（AC-2）：出租率、应收总额
OVERALL_KEYS = ("occupancy_rate", "receivable_total")

# 出租率 / 应收差异的告警阈值（超过则列明细，AC-2/AC-3）
DIFF_THRESHOLD = 0.005  # 0.5%
