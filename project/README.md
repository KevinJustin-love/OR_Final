# ReWater · 工业再生水分配

[交互主页](https://kevinjustin-love.github.io/OR_Final/) · [Hugging Face 数据集](https://huggingface.co/datasets/KevinJustin/rewater-or-bench) · [评测说明](benchmark/README.md)

## 先看结果
| 问题 | 结果入口 | 复算依据 |
| --- | --- | --- |
| 降容后水流向哪里 | [A、B 供水网络](../showcase/figures/allocation_network.png) | [A 流量](outputs/A/solutions/highs_ds.csv)、[B 流量](outputs/B/solutions/highs_ds.csv) |
| 哪条管线停运影响最大 | [增费最高的六条线路](../showcase/figures/lane_outages.png) | [全部 82 次停运](evidence/lane_outages.csv)、[场景 C](outputs/C/verification.json) |
| 减轻个别用户缺水要多花多少钱 | [成本与公平性](../showcase/figures/fairness_frontier.png) | [85 档上限及各用户缺水量](evidence/fairness_frontier.csv) |
| 两个算法都求到最优，为什么还要验算 | [E 的修复前后对照](outputs/E/verification.json) | [约束行差异](outputs/E/diagnosis_evidence.json)、[8 组故障重建](evidence/fault_replay.json) |

## 安装

需要 Python 3.13（本次 3.13.12）。所有命令都在 `project/` 目录运行。

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
~~~

Windows PowerShell 中使用 `.venv\Scripts\Activate.ps1` 激活环境。在线实验可参考 llm_config.example.json 配置兼容 Responses API 的服务和模型，密钥仅通过环境变量传入。

## 离线核验

在 project 目录中用 Python 3.13 安装 requirements.txt 后，运行以下命令。

~~~bash
python src/audit_outputs.py
python -m unittest discover -s tests
python -m unittest discover -s benchmark/tests
python benchmark/run.py replay benchmark/runs/fixed-matrix-pilot
~~~

公开版仅保留实验代码、输入、脱敏数值记录和评测材料。自动生成的场景简报仅保留摘要哈希。A 场景原始模型的文字输出未公开，离线核验只检查其元数据。重跑 A 需要新模型连接。B、C、D1、D2 不需要模型凭证。请在工作副本运行，新实验会写入 outputs。
