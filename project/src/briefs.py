"""Render deterministic case briefs from checks without altering solver or LLM logs."""
import csv
import json
from pathlib import Path

from verification import verify

ROOT = Path(__file__).resolve().parents[1]
LABEL = {'optimal': '最优', 'feasible_unproven': '可行，最优性未证实',
         'verification_failed': '验算失败', 'invalid_candidate': '候选无效',
         'passed': '验算通过', 'repaired': '修复后通过', 'unresolved': '尚未修复',
         'unexpected_no_failure': '首轮未触发诊断', 'llm_failed': '模型调用失败',
         'invalid_input': '输入无效', 'infeasible': '不可行'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def lanes(directory):
    with (directory/'source_user_lanes.csv').open(encoding='utf-8-sig', newline='') as stream:
        return {(r['source_id'], r['user_id']) for r in csv.DictReader(stream)}


def value(x, fmt='.4f'):
    return '—' if x is None else format(x, fmt)


def result_table(rounds, log):
    lines = ['| 轮次 | 方法 | 验算 | 总费用 | 水量违规 m³ | 浓度违规 mg/L | LP 原始残差 | 求解中位数 s |',
             '|---|---|---|---:|---:|---:|---:|---:|']
    for index, (name, checks) in enumerate(rounds):
        timers = log['rounds'][index]['methods']
        for method, row in checks.items():
            fields = [name, method, LABEL.get(row['status'], row['status']),
                      value(row.get('cost', {}).get('total')),
                      value(row.get('max_water_violation_m3'), '.2e'),
                      value(row.get('max_quality_violation_mg_l'), '.3e'),
                      value(row.get('lp', {}).get('primal_residual'), '.2e'),
                      value(timers[method]['timing_median_s'], '.6f')]
            lines.append('| ' + ' | '.join(fields) + ' |')
    lines.extend(['', f"违规量为各项检查的最大超限量。求解时间取 {log['repeats']} 次运行的中位数，各轮的费用和残差取该轮第一次求解结果。"])
    return '\n'.join(lines)


def make_brief(case, log, checks, diagnosis=None, root=ROOT):
    status = log['status']
    summary = [f"场景 {case} · {LABEL.get(status, status)}（`{status}`）"]
    evidence, action = [], []
    if status == 'invalid_input':
        item = checks['evidence']
        evidence.append(f"在 `{item['file']}` 第 {item['record']} 行，字段 `{item['field']}` 的值为 "
                        f"`{item['value']}`。")
        if case == 'D1' and item['field'] == 'minimum_service_rate':
            with (root/'test_cases'/case/item['file']).open(encoding='utf-8-sig', newline='') as stream:
                user = list(csv.DictReader(stream))[item['record']-2]['user_id']
            evidence.append(f"{user} 的最低供水比例应在 [0, 1] 内。")
        action.append('读取输入时已停止，未调用求解器，未生成候选方案。请核对输入来源，保留原始测试文件。')
    elif status == 'infeasible':
        item = checks['evidence']
        evidence.append(f"{item['user_id']} 有 {item['incoming_lanes']} 条可用进水线路，最多可得 "
                        f"{item['maximum_supply_m3']:.2f} m³，最低要求为 {item['minimum_supply_m3']:.2f} m³。")
        action.append('输入格式有效，供水上界低于业务下界。求解前已确认矛盾，未生成候选方案。')
    elif case == 'E':
        rounds = [('首轮', checks['before'])]
        if 'after' in checks:
            rounds.append(('复验', checks['after']))
        evidence.append(result_table(rounds, log))
        for row in checks['before'].values():
            tds = row.get('checks', {}).get('tds')
            if tds and tds['value'] > row['tolerance']['concentration_mg_l']:
                uid = tds['object']
                q = next(u for u in row['users'] if u['user_id'] == uid)['quality']['tds']
                summary.append(f"首轮 {uid} 的 TDS 为 {q['actual']:.4f} mg/L，上限 {q['limit']:.2f} mg/L，"
                               f"超标 {tds['value']:.4f} mg/L。给定 LP 的残差只反映对所给方程的符合程度。")
                break
        if diagnosis:
            patches = diagnosis['patches']
            ids = '、'.join(sorted({p['row_id'] for p in patches}))
            action.append(f"按原始数据逐项核对后，对 `{ids}` 应用 {len(patches)} 项修改。")
            table = ['| 变量或右端项 | 修复前 | 修复后 |', '|---|---:|---:|']
            for p in patches:
                table.append(f"| {p.get('variable_id') or 'RHS'} | {p['old']:.8g} | {p['new']:.8g} |")
            action.append('\n'.join(table))
            action.append('原始数据和验收容差保持不变。修正依据见 [行差异](diagnosis_evidence.json) 和 [补丁](diagnosis.json)。'
                          '对照 [首轮验算](before/verification.json) 与 [复验](after/verification.json)。')
        if status == 'repaired':
            action.append('两种方法重新求解后，导出方案均通过独立验算。')
        elif status == 'unresolved':
            reason = ('补丁应用后仍未通过验算。' if 'after' in checks else
                      '诊断调用或补丁核验失败。' if log.get('diagnostic_errors') else '缺少足够的行差异证据。')
            action.append(reason + '保留首轮模型和候选，详见运行日志。')
        else:
            action.append('首轮通过，未对给定模型作修改。')
        if log.get('llm_calls'):
            call = log['llm_calls'][-1]
            origin = '复用已存响应' if call.get('reused') else '实际调用'
            action.append(f"诊断使用 `{call['model']}`（{origin}）。")
    elif status == 'llm_failed':
        evidence.append('求解和验算已经完成，报告模型调用失败，错误类型见运行日志。')
        action.append('保留数值结果，未生成模型简报。')
    else:
        evidence.append(result_table([('求解', checks)], log))
        if status != 'passed':
            action.append('本轮未通过，请先核对求解状态、候选文件和超限对象。')
        else:
            row = checks.get('highs_ds', checks.get('simplex'))
            costs = row['cost']
            summary.append(f"供水 {row['total_supply_m3']:.3f} m³，缺水 {row['total_shortfall_m3']:.3f} m³，"
                           f"总费用 {costs['total']:.4f}。")
            evidence.append(f"取水费 {costs['withdrawal']:.4f}，输水费 {costs['transfer']:.4f}，"
                            f"缺水罚金 {costs['shortfall']:.4f}，均按输入的货币单位计。")
            if case == 'B':
                capacity = sum(s['capacity_m3'] for s in row['sources'])
                demand = sum(u['demand_m3'] for u in row['users'])
                short = '、'.join(f"{u['user_id']} 缺 {u['shortfall_m3']:.3f} m³"
                                 for u in row['users'] if u['shortfall_m3'] > 1e-5)
                evidence.append(f"水源降容后总容量为 {capacity:.3f} m³，总需求为 {demand:.3f} m³，"
                                f"仅按总量计算也至少缺 {max(0, demand-capacity):.3f} m³。")
                if short:
                    action.append(f"按 HiGHS 对偶单纯形方案，{short}。各用户最低供水和混合水质均达标。")
            if case == 'C':
                closed = lanes(root/'data') - lanes(root/'test_cases/C')
                names = '、'.join(f'{s} → {u}' for s, u in sorted(closed))
                action.append(f"按更新后的线路表重建模型。停用线路 {names} 未出现在通过验算的 [候选表](solutions/simplex.csv) 中。")
            baseline = root/'outputs/A/solutions/simplex.csv'
            if case in ('B', 'C') and baseline.is_file():
                ref = verify(root/'data', baseline)
                if ref['passed']:
                    delta = costs['total'] - ref['cost']['total']
                    action.append(f"与 [场景 A 的单纯形方案](../A/solutions/simplex.csv) 相比，总费用变化 {delta:+.4f}，"
                                  f"其中输水费变化 {costs['transfer']-ref['cost']['transfer']:+.4f}，"
                                  f"缺水罚金变化 {costs['shortfall']-ref['cost']['shortfall']:+.4f}。")
    action.append('[完整验算](verification.json) · [运行日志](run_log.json)')
    return '\n\n'.join(['# 场景与结论', *summary, '# 数值或失败证据', *evidence, '# 处置与复验', *action]) + '\n'


def rebuild():
    for case in ('B', 'C', 'D1', 'D2', 'E'):
        out = ROOT/'outputs'/case
        log, checks = read(out/'run_log.json'), read(out/'verification.json')
        diagnosis = read(out/'diagnosis.json') if case == 'E' and 'after' in checks else None
        (out/'run_report.md').write_text(make_brief(case, log, checks, diagnosis), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    rebuild()
