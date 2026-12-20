---
name: water-reuse-workflow
description: 通过统一入口运行工业再生水课程场景 A、B、C、D1、D2、E。编排建模、求解、独立验算、真实模型调用和故障处理。
---

# 再生水分配工作流

## 从项目根目录启动

在已配置的 Python 环境运行 `python src/run_workflow.py --case <场景> --repeats 3`，场景可取 `A`、`B`、`C`、`D1`、`D2`、`E` 或 `all`。环境安装和模型配置见 [项目 README](../../README.md)。A 报告和 E 诊断通过 `--llm-config` 或 `--local-codex-profile` 接入模型。凭证留在运行环境，提交材料只保留请求证据和响应。

## 送入各步骤的输入

| 场景 | 输入 | 动作 |
| --- | --- | --- |
| A | `data/` | 构模并运行 `ipm`、`simplex`、`highs_ipm`、`highs_ds`、`cg` |
| B | `test_cases/B/` | 用已给定的降容数据构模，运行 A 的前四种方法 |
| C | `test_cases/C/` | 按更新的线路表重建模型，运行 `simplex`，检查停用线路 |
| D1 | `test_cases/D1/` | 求解前定位非法字段，记录 `invalid_input` |
| D2 | `test_cases/D2/` | 求解前记录无来水而最低供水为正的矛盾，记录 `infeasible` |
| E | `test_cases/E/model.json` 与 `data/` | 给定 LP 原样送入 `simplex` 和 `highs_ds`，按首轮独立验算结果决定是否诊断 |

[建模 Skill](../modeling/SKILL.md) 和 [算法 Skill](../solvers/SKILL.md) 指导 `src/model.py` 与 `src/solvers.py` 的编写与核对。运行时 `src/run_workflow.py` 读取规则并记录路径与哈希，随后调用这些程序。候选 CSV 送入 `src/verification.py` 按 [验算 Skill](../verification/SKILL.md) 独立重算。D1、D2 不产生候选。

A 全部候选通过业务验算后，把 [报告 Skill](../reporting/SKILL.md) 和本次证据发给 LLM。E 发生实际业务违规且有足够证据时，把验算 Skill 和逐项差异发给 LLM，最多两次。修正后重跑两种方法并复验，失败保留现场。B、C、D1、D2 可由模板写简报。求解失败按实际原因记录。仅离线复跑时，先确认所需的 A/E 响应缓存齐备，再加 `--reuse-llm`，并按日志保留原调用来源。

## 交付记录

- `outputs/<case>/` 保留 `run_log.json`、`verification.json` 和 `run_report.md`。有求解的场景保留实际 `model.json`、每种方法的完整首轮向量和算法轨迹、各次候选 CSV。E 的求解和验算分放 `before/` 和 `after/`。
- 运行日志记录命令、输入哈希、求解及验算时间、方法状态、Skill 加载和模型调用。A/E 的请求记录要保留实际发送的 Skill 正文及证据，响应记录保留返回的模型 ID、输出和时间。
- 复跑会更新对应场景目录。需要保留旧证据时先复制该场景目录。历史调用以当次请求正文、日志和响应为准。复用记录应带 `reused=true`。
