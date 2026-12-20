# 调研来源与证据范围

访问日期：2026-12-09。课程结果以 outputs/ 为准，新增决策实验见 evidence/，历史模型评测见 benchmark/legacy/。下列文献用于说明方法和资料来源。

1. 课堂讲义《第04讲_单纯形法》《第15讲_共轭梯度法》《第16讲_罚函数方法》。本项目教学实现的直接依据；讲义未公开分发。
2. SciPy 官方 linprog(method='highs-ipm') 文档：
   https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs-ipm.html
   支持：显式选择内点法、presolve、精度参数、crossover_nit 的含义与对偶字段。
3. SciPy 官方 linprog(method='highs-ds') 文档：
   https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs-ds.html
   支持：高性能对偶修正单纯形、边权策略、迭代计数和 marginals 符号。
   访问时在线文档标为 1.18.0，本地实际 SciPy 为 1.18.1；本地 API 和版本以运行日志为准。
4. Huangfu, Q., Hall, J. A. J. Parallelizing the dual revised simplex method.
   Mathematical Programming Computation 10, 119–142 (2018)。用于比较对偶修正单纯形与课程的表上实现。
   https://doi.org/10.1007/s12532-017-0130-5
5. Lu, H., Xie, Z., Wu, Y., et al. OptMATH: A Scalable Bidirectional Data Synthesis Framework for Optimization Modeling (2025)。扩展题参考了实例生成和正向核对的做法。
   https://arxiv.org/abs/2502.11102
6. Yang, Z., Wang, Y., Huang, Y., et al. OptiBench Meets ReSocratic: Measure and Improve LLMs for Optimization Modeling (ICLR 2025)。扩展题的判分参考了对求解输出的检查方式。
   https://arxiv.org/abs/2407.09887
7. Kassis, T., Agarwal, V., He, Y., Patel, D., Brueckner, A. M. (2026).
   Scientific Agent Skills: A Library of Procedural Knowledge for Research Agents.
   https://doi.org/10.48550/arXiv.2609.00065
   arXiv 页面核验了作者、年份和标题；初版写作参考 scientific-writing。2026-12-18 的图表检查参考 scientific-visualization，并复核了上述论文题录。
