# #3250 历史数据迁移抽样核对：合同与租约

ClawHunt #3250：Stage iv 联调试运行 · 历史数据迁移后的抽样核对（合同与租约）。

## 三条验收标准（AC）

| AC | 内容 | 本实现 |
|---|---|---|
| 1 | 样本 40 份并覆盖不同合同类型 | `sample_indices()` 用固定种子自写 LCG 抽 40 份，`sample_types` 统计覆盖类型数 |
| 2 | 整体出租率与应收总额的比对结果写明差异百分比 | `overall_diff()` 比对 occupancy_rate / receivable_total，输出 `diff_pct`，超 0.5% 置 `exceeds_threshold` |
| 3 | 差异明细能定位到具体合同 | `diff_details.csv` 每行含 `record_id`（合同编号/租约ID）+ `field` + 迁移前后值 |

## 核对字段（逐字段比对，非整串）

- **合同**：contract_no、party_a、party_b、amount、start_date、end_date、lease_status
- **租约**：payment_node、workspace_ids、lease_status
- 字段白名单在 `migration_check/models.py` 的 `CONTRACT_DIFF_KEYS` / `LEASE_DIFF_KEYS`，一处改、全部跟随。

## 运行

```bash
# 迁移结果不可用时，用内置脱敏样本先行验证核对逻辑
python run_check.py --mock --seed 20261126

# 有迁移结果时（脱敏/虚构数据）
python run_check.py --contracts <contracts.csv> --leases <leases.csv> --seed 20261126
```

输出到 `out/`：
- `check_records.csv`：抽样 40 份合同的核对记录
- `diff_details.csv`：差异明细（定位到具体合同/租约）
- `overall_comparison.txt`：整体出租率/应收总额比对 + 差异百分比 + 是否超阈值
- `summary.json`：样本数、类型覆盖、核对条数、差异分类统计、阈值

## 测试

```bash
python -m unittest discover -s tests -t . -v
```

13 用例全绿，覆盖三条 AC 的正例与反例（种子可复现、类型覆盖、超/未超阈值、差异定位、金额/日期/丢失分类）。
