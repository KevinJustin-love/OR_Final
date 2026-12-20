---
name: water-reuse-reporting
description: 从再生水独立验算和当次运行日志生成各场景的中文简报。A 场景由 LLM 生成，E 记录诊断和复验。
---

# 运行简报

## 读取证据

A 使用编排器随请求发送的 `verification` 和 `run_log`。引用项目内的 `outputs/A/verification.json` 和 `outputs/A/run_log.json`，只陈述其中可核对的结果。其余场景按各自目录读取同名文件。

| 需要说明的信息 | 字段或文件 |
| --- | --- |
| 判定和费用 | `solver_status` 与验算 `status`、`cost.withdrawal`、`cost.transfer`、`cost.shortfall`、`cost.total` |
| 供水方案 | `total_supply_m3`、`total_shortfall_m3`、`sources` 的供水与利用率、`users` 的满足率和水质实际值与上限 |
| 精度 | `max_water_violation_m3`、`max_quality_violation_mg_l`、`checks` 的对象和单位、`lp`、同模型目标差及 `optimality`（可取得时） |
| 计时与迭代 | `run_log.rounds[].methods` 的耗时中位数、计时样本、算法迭代或换基次数及 CG 回退，环境见 `run_log.environment` |
| 异常与诊断 | D1/D2 的 `verification.evidence`，E 的 `before/`、`diagnosis_evidence.json`、`diagnosis.json` 和 `after/` |

## 输出 `run_report.md`

按顺序写以下三个标题。标清 m³、mg/L、秒和输入数据的货币单位。中文正文不用加粗强调。

1. **场景与结论**。说明场景、实际调用的方法和结论。区分 `optimal`、`feasible_unproven`、`invalid_input`、`infeasible`、求解或验算失败。只取得可行性证据时写“可行，最优性未证实”。
2. **数值或失败证据**。A 列总供水、总缺水和费用分项，说明水源利用率、关键水质及算法比较。B 解释容量变化及其对方案和成本的影响。C 指出停用线路的验算结果。D1 定位出错字段，D2 写出不可行矛盾。E 并列首轮候选的业务超差与给定模型残差。
3. **处置与复验**。E 说明实际接受的补丁、前后证据路径和复验状态。其他场景概述已完成的复验或失败处置。若证据缺失，注明缺项并保留原状态。

A 的候选通过后由工作流调用真实模型生成简报。显式复跑若沿用历史模型响应，按日志标为 `reused=true`。当前求解耗时、验算与算法状态以当前运行产物为准。
