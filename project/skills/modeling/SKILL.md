---
name: water-reuse-modeling
description: 从工业再生水场景的原始数据构建标准型线性规划。编写或核对 src/model.py 时使用，包括输入检查、变量编号和混合水质线性化。
---

# 工业再生水建模

## 输入与前置检查

使用总控选定的场景目录。水量为 m³，浓度为 mg/L，单价按每 m³ 计。

| 文件 | 主键与建模字段 |
| --- | --- |
| `reuse_sources.csv` | `source_id`，`available_m3`、`base_cost_per_m3`，以及 `tds_mg_l`、`nitrogen_mg_l`、`hardness_mg_l` |
| `water_users.csv` | `user_id`，`demand_m3`、`minimum_service_rate`，以及对应的 `max_tds_mg_l`、`max_nitrogen_mg_l`、`max_hardness_mg_l`。`process_area` 说明用途 |
| `source_user_lanes.csv` | `(source_id, user_id)`，`lane_capacity_m3`、`transfer_cost_per_m3` |
| `config.json` | 验收容差 `feasibility_tolerance` 与缺水单价 `shortfall_penalty_per_m3`。`solver_mip_gap` 不用于连续 LP |

在建模前核对必需字段、主键非空且唯一、线路两端编号存在、数值有限。容量、需求、费用和浓度须非负，供水比例须在 `[0,1]` 内，验收容差须为正。输入无效时记录文件、行号、字段和值。合法输入中若有用户无正容量来水线路且最低供水量为正，记录其最大可能供水量 0、最低供水量和矛盾，判为不可行。

## 写出标准型

按线路表顺序建立非负流量 `x(s,u)`，ID 为 `flow:<source>:<user>`。按用户表顺序建立非负缺水量 `z(u)`，ID 为 `shortfall:<user>`。流量目标系数为取水单价加线路输水单价，缺水目标系数用配置值。

| 行类型与 ID | 业务约束 |
| --- | --- |
| `source_cap:<source>` | 水源总出水 ≤ 可用量 |
| `lane_cap:<source>:<user>` | 线路流量 ≤ 线路容量 |
| `balance:<user>` | 用户总来水 + 缺水 = 需求 |
| `minservice:<user>` | 缺水 ≤ `(1 - minimum_service_rate) × demand_m3` |
| `quality:<user>:<indicator>` | 对每项指标，`sum((源浓度 - 用户上限) × 对应线路流量) ≤ 0` |

正供水时，将体积加权浓度约束两边乘以总来水量得到上表线性式。零供水时该线性式成立，实际浓度记为不适用，最低供水约束仍须检查。

各不等式左端加系数为 1 的非负松弛变量 `slack:<row-id>`。在流量、缺水列后按约束顺序追加松弛列。输出 `min cᵀx, Ax=b, x≥0` 对应的 `model.json`，用 `variables` 和 `constraints` 的顺序映射矩阵列和行，稀疏系数以变量 ID 为键。规模由输入决定。场景 E 首轮按 [教师模型接口](../../test_cases/E/说明.md) 原样导入，保留原行和列顺序。
