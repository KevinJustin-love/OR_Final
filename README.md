<div align="center">

# ReWater
### Can Language Models Plan Industrial Water Reuse?

[**Interactive project page**](https://kevinjustin-love.github.io/OR_Final/) &nbsp; · &nbsp; [**🤗 Hugging Face dataset**](https://huggingface.co/datasets/KevinJustin/rewater-or-bench) &nbsp; · &nbsp; [**Benchmark**](project/benchmark/) &nbsp; · &nbsp; [**中文说明**](project/README.md)

[![Interactive water allocation and reservoir planning](showcase/preview.png)](https://kevinjustin-love.github.io/OR_Final/)

</div>

**TL;DR**  We study how language models formulate water allocation problems and how independent checks catch mistakes. In 20 historical paired trials, 17 solver-assisted submissions passed compared with 12 closed-book submissions. Five of the six newly passing trials followed a truncated answer. The two conditions used separate model requests, so the results do not isolate a causal effect.

## Explore

- [Try the live demo](https://kevinjustin-love.github.io/OR_Final/#demo). Change the shared pipe limit, storage capacity and emergency penalty. Inspect delivery costs, water quality and the duality gap.
- [Inspect the workflow](https://kevinjustin-love.github.io/OR_Final/#method). Compare the schedules before and after a capacity cut. Explore 82 single-route outages and 85 fairness settings.
- [Trace the results](https://kevinjustin-love.github.io/OR_Final/#results). Select a paired trial or repair a reversed peak constraint.
- [Get the data](https://huggingface.co/datasets/KevinJustin/rewater-or-bench). The [local snapshot](dataset/) has seven Chinese prompts across four problems and 1,000 synthetic stress cases. Keep reference answers hidden during evaluation.

## Reproduce

Download [the offline page](docs/index.html) as a raw HTML file and open it in a browser. The interactive solver runs locally. The [replay kit](docs/ReWater-replay.zip) includes a Python reference and historical numerical records.

For the full code, run these commands with Python 3.13 in an activated environment.

```sh
cd project
python -m pip install -r requirements.txt
python src/audit_outputs.py
python -m unittest discover -s tests
python -m unittest discover -s benchmark/tests
python benchmark/run.py replay benchmark/runs/fixed-matrix-pilot
```

The [fixed-matrix pilot](project/benchmark/README.md) has three matched instances. The [historical results](project/benchmark/legacy/) have a separate evaluation protocol and incomplete original traces. Treat these as distinct experiments.

## Repository guide

| Directory | Contents |
| --- | --- |
| [project/src](project/src/) | LP formulation, two-phase simplex, primal–dual interior point, CG, HiGHS and independent checks |
| [project/skills](project/skills/) | Workflow, modeling, optimization, verification and explanation instructions |
| [project/outputs](project/outputs/) | Sanitized decisions, solver traces and validation evidence for six scenarios |
| [project/evidence](project/evidence/) | Sensitivity, outages, fairness and fault experiments |
| [showcase](showcase/) | Bilingual site source and browser tests |
| [docs](docs/) | Static GitHub Pages build |

Run `python showcase/build.py` from the repository root to rebuild the site. Browser tests use `npm --prefix showcase/tests install` and `npm --prefix showcase/tests test` with Chrome and Edge installed.

The public archive omits personal identifiers, private configuration, written reports and course handouts. Scenario A retains response metadata and a digest only. Fresh model calls require your own credentials. Original industrial water reuse data are attributed to ORAgentBench under the [included MIT license](project/LICENSE-ORAgentBench.txt).
