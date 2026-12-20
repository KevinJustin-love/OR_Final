---
language:
- zh
size_categories:
- 1K<n<10K
tags:
- synthetic
- operations-research
- linear-programming
- optimization
configs:
- config_name: reservation
  default: true
  data_files:
  - split: test
    path: reservation.jsonl
  - split: stress
    path: stress.jsonl
- config_name: identification
  data_files:
  - split: test
    path: identification.jsonl
---

# Synthetic water allocation problems in Chinese

Use these problems to assess whether a solver can identify a hidden network constraint, formulate a two-stage linear program or recover an optimal dispatch. Inputs are synthetic. Every row includes a reference answer. **Show only the prompt to the respondent.** No model responses or performance measurements are included.

| Configuration | Split | Rows | What a row represents |
|---|---|---:|---|
| identification | test | 1 | I, a minimum-cost experiment with a proof |
| reservation | test | 6 | One of three instances under one of two instructions |
| reservation | stress | 1,000 | One generated three-scenario instance with a solver reference |

There are four original mathematical problems across seven prompts. JD has two scenarios. JT has three and changes the presentation order. JP adds a shared pipe limit of 15% to JT. The six reservation prompts form three matched pairs. Compare the two modes within each pair. Treating all six as independent samples would double-count the instances.

## Reading a row

Each UTF-8 JSON Lines record contains a case label, a mode, a Chinese prompt, a reference and Chinese grading guidance. The two configurations have different schemas.

* **Identification.** Mode C requires a closed-book numerical answer followed by a proof. The reference gives the original shipments from A and B, their joint cost, the minimum experiment fee and all minimizing triples in increasing order of t. Costs in each pair follow the order 甲, 乙. The separate proof field derives the two cost functions and exhausts both signs of their difference. Check the base result for 15 points and the complete experiments with fee for 25 points using absolute tolerance 1e-6. Review the formulas for 25 points and the global optimality and completeness argument for 35 points.
* **Reservation.** In C, the respondent submits the model, objective value and complete decision vector without tools. In M, the respondent submits only the model without tools. An external solver then solves that submitted model. Both rows retain the same full reference for grading. The stress split uses mode solver for numerical verification alone.

The reservation instance lists sources in decision order, shops, pollutants, source quality, shop limits, reservation prices, retention rates, storage capacity, delivery prices, a risk coefficient and scenarios. Each scenario gives a label, probability, demands and available supplies. A null pipe_fraction means no shared pipe limit. Water volumes are in hundreds of tonnes and concentrations in mg/L.

The reference model minimizes the dot product of c and x over nonnegative continuous variables. Each eq or le row stores a right-hand side rhs and parallel arrays indices and coefficients. To reconstruct the prompt format, start with rhs and append each zero-based index followed by its coefficient. Keeping integer indices separate preserves their types. The first two decisions reserve water before the scenario is known. The third bounds emergency use across all scenarios. Each scenario then contributes six flows in source order and within source in shop order. The reference value sums one reservation charge, expected delivery charges and the risk coefficient times peak emergency use.

## Scoring and verification

Require the exact output keys given in the prompt. Check objective coefficients in original units. Divide each constraint, including its right-hand side, by the largest absolute coefficient on the left. Match equalities and inequalities separately, one to one, with absolute tolerance 1e-6 for these rows and the objective coefficients. Equality signs may be reversed. Missing or extra rows fail this structural check, which can reject mathematically equivalent reformulations.

Check nonnegativity, capacity, supplies, demand balances, actual mixed concentrations, any pipe limit and the worst-case emergency quantity within 1e-5. The reported objective, cost recomputed from physical flows and reference optimum must agree pairwise within 1e-4. Use the submitted solution for C and the external solution for M. Accept any feasible optimum. Different optimal flow patterns may exist.

The identification solution was checked by enumerating dual vertices and optimizing over the resulting regions. Reservation references use a formulation that eliminates emergency flows through demand balances. A second solve retains all flows and checks the serialized model against the physical constraints. Both methods share a numerical solver backend.

## Sampling and limits

The stress split contains all 1,000 consecutive base draws with seed 912307 and one-based draw numbers. Both fields are zero on the fixed test pairs. A single Python Mersenne Twister stream supplies inclusive uniform integer draws. For each instance, perturb each coordinate of (80,40,30,90), (40,80,90,30) and (60,60,48,48) in order by an integer from −6 to 6. Each tuple gives two demands followed by two supplies. Next draw three weights from 20 to 50 and divide each by their sum. Draw capacity from 38 to 52, then two retention percentages from 92 to 98 and 86 to 94 respectively. Keep JD's prices, quality, limits and risk coefficient. No shared pipe limit applies.

These draws test numerical consistency within one narrow problem family. They share structure with the test cases. They provide no evidence of model performance, generalization to other networks or suitability for operating real water systems. There is no training split. Avoid using labeled rows for both training and evaluation.

## 中文使用说明

本数据集包含 4 道原始合成题、7 条中文测试指令，以及 1,000 道用于求解器压力验证的合成题。评测时只提供 prompt 字段。I 要求闭卷回答数值并证明全局最优且没有遗漏。JD、JT、JP 各有一对指令。C 要求闭卷提交模型和完整数值解，M 只提交模型，再由外部求解器求解所交模型。JP 在 JT 上增加 15% 的共用管线限制。

参考解中的稀疏约束分别保存右端值、变量编号和系数，按题面格式交替排列编号与系数即可还原。按 grading 中的误差要求检查模型、可行性和费用，允许最优流量不唯一。压力集仅收录无共用管线限制的基准实例及参考解，未用于语言模型作答评测。合成数据仅供方法研究与教学练习，不能据此判断实际供水系统的运行效果。
