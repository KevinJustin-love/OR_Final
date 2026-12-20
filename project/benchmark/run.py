"""Record and replay a paired comparison on fixed water-allocation models."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

import scipy

from cases import business_check, load_cases, reference_model
from grader import grade_model, grade_solution, solve_matrix


HERE = Path(__file__).resolve().parent
MODEL_FLAGS = (
    '--json', '--ephemeral', '--ignore-user-config', '--ignore-rules',
    '--disable', 'shell_tool', '--disable', 'unified_exec', '--disable', 'multi_agent_v2',
    '-c', 'web_search="disabled"', '-c', 'model_reasoning_effort="low"',
    '--sandbox', 'read-only', '--skip-git-repo-check', '--color', 'never',
)


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + '\n'


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.write_text(dump(value), encoding='utf-8', newline='\n')


def formulation_prompt(case):
    return case['prompt'].rstrip() + '''

只建模。所有变量非负，目标是最小化。即使模型不可行，也要提交表达原业务的矩阵。
只返回一个 JSON 对象，键为 variable_ids、c、A_ub、b_ub、A_eq、b_eq。
variable_ids 给出列对应的变量编号；c 是目标费用系数。A_ub x <= b_ub，A_eq x = b_eq。
没有某类约束时用空数组。请勿输出额外文字或使用工具。
'''


def solution_prompt(matrix):
    return '''以下 JSON 是一份已经固定的线性规划。请只解这份矩阵，所有变量非负。
目标是最小化 c*x，A_ub x <= b_ub，A_eq x = b_eq。请勿改动模型或使用工具。
只返回 JSON。如果有最优解，用 {"status":"optimal","objective":数值,"x":{"变量编号":数值}} 给出所有变量。
如果不可行，返回 {"status":"infeasible","objective":null,"x":null}。如果无界，将 status 写为 unbounded。

''' + json.dumps(matrix, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')) + '\n'


def record_answer(directory, prompt, executable, config):
    directory.mkdir()
    (directory / 'prompt.txt').write_text(prompt, encoding='utf-8', newline='\n')
    started_at = datetime.now(timezone.utc).isoformat()
    started = perf_counter()
    text = ''
    usage = None
    tools = []
    exit_code = None
    with TemporaryDirectory(prefix='rewater-model-') as empty:
        command = [executable, 'exec', *MODEL_FLAGS, '--model', config['model'], '-C', empty, '-']
        try:
            process = subprocess.run(command, input=prompt, capture_output=True, encoding='utf-8',
                                     errors='replace', cwd=empty, timeout=config['timeout_s'])
        except subprocess.TimeoutExpired as error:
            stream = error.stdout or b''
            if isinstance(stream, bytes):
                stream = stream.decode('utf-8', errors='replace')
            stop_reason = 'timeout'
        else:
            stream = process.stdout
            exit_code = process.returncode
            stop_reason = 'provider_error' if exit_code else 'no_answer'

    for line in stream.splitlines():
        if not line.startswith('{'):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            if stop_reason != 'timeout':
                stop_reason = 'provider_error'
            continue
        kind = event.get('type')
        if kind == 'turn.completed':
            usage = event.get('usage')
            if stop_reason == 'no_answer':
                stop_reason = 'completed'
        if kind == 'turn.failed' and stop_reason != 'timeout':
            description = str(event.get('error', '')).lower()
            stop_reason = 'truncated' if any(word in description for word in ('max_output_tokens', 'output limit')) else 'provider_error'
        if kind == 'item.completed':
            item = event['item']
            item_type = item['type']
            if item_type == 'agent_message':
                text = item.get('text', '')
            if item_type in {'command_execution', 'file_change', 'web_search', 'mcp_tool_call', 'collab_tool_call', 'dynamic_tool_call'}:
                tools.append(item_type)

    if tools:
        stop_reason = 'tools_used'
    if stop_reason == 'completed' and not text.strip():
        stop_reason = 'no_answer'
    save(directory / 'response.json', {
        'model_requested': config['model'], 'request_sha256': digest(prompt),
        'started_utc': started_at, 'elapsed_s': round(perf_counter() - started, 3),
        'stop_reason': stop_reason, 'exit_code': exit_code, 'usage': usage, 'tools': tools,
        'response_sha256': digest(text), 'text': text,
    })


def read_answer(directory, prompt):
    saved_prompt = (directory / 'prompt.txt').read_text(encoding='utf-8')
    answer = read(directory / 'response.json')
    if (saved_prompt != prompt or digest(saved_prompt) != answer['request_sha256']
            or digest(answer['text']) != answer['response_sha256']):
        raise ValueError(f'{directory}: prompt or answer does not match its recorded content')
    return answer


def score_trial(case, directory, *, replay):
    first = read_answer(directory / 'formulation', formulation_prompt(case))
    model_score = grade_model(case, first['text'], stop_reason=first['stop_reason'])
    matrix = model_score.pop('model')
    result = {'case_id': case['id'], 'formulation': model_score, 'comparison': None}
    if matrix is None or not model_score['answer_complete']:
        return result

    frozen_matrix = (directory / 'matrix.json').read_text(encoding='utf-8')
    if frozen_matrix != dump(matrix):
        raise ValueError(f'{directory}: comparison matrix differs from the archived answer')
    response = read_answer(directory / 'model_solve', solution_prompt(matrix))
    optimizer = solve_matrix(matrix) if replay else read(directory / 'program_solution.json')
    result['comparison'] = {
        'matrix_sha256': digest(frozen_matrix),
        'model': grade_solution(case, response['text'], model=matrix, stop_reason=response['stop_reason']),
        'program': grade_solution(case, optimizer, model=matrix),
    }
    return result


def execute_trial(case, directory, executable, config):
    directory.mkdir(parents=True)
    prompt = formulation_prompt(case)
    record_answer(directory / 'formulation', prompt, executable, config)
    response = read_answer(directory / 'formulation', prompt)
    model_score = grade_model(case, response['text'], stop_reason=response['stop_reason'])
    matrix = model_score['model']
    if matrix is not None and model_score['answer_complete']:
        save(directory / 'matrix.json', matrix)
        save(directory / 'program_solution.json', solve_matrix(matrix))
        record_answer(directory / 'model_solve', solution_prompt(matrix), executable, config)
    result = score_trial(case, directory, replay=False)
    save(directory / 'scores.json', result)
    return result


def summarize(results):
    paired = [result['comparison'] for result in results if result['comparison'] is not None]
    outcomes = [(pair['model']['passed'], pair['program']['passed']) for pair in paired]
    return {
        'formulation_attempts': len(results),
        'format_valid': sum(r['formulation']['format_valid'] for r in results),
        'strict_model_passes': sum(r['formulation']['strict_model_pass'] for r in results),
        'equivalent_models': sum(bool(r['formulation']['mathematically_equivalent']) for r in results),
        'fixed_matrix_pairs': len(paired),
        'model_solution_passes': sum(model for model, _ in outcomes),
        'program_solution_passes': sum(program for _, program in outcomes),
        'program_only_passes': outcomes.count((False, True)),
        'model_only_passes': outcomes.count((True, False)),
    }


def run(args):
    executable = shutil.which('codex')
    if executable is None:
        raise SystemExit('Install the Codex CLI and sign in before running a live benchmark.')
    cli_version = subprocess.check_output([executable, '--version'], text=True, timeout=15).strip()
    cases = load_cases()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    snapshot = (HERE / 'cases.json').read_text(encoding='utf-8')
    (output / 'cases.json').write_text(snapshot, encoding='utf-8', newline='\n')
    trials = [{'case_id': case_id, 'path': f'trials/{case_id}/{repeat:02d}'}
              for case_id in cases for repeat in range(1, args.repeats + 1)]
    random.Random(args.seed).shuffle(trials)
    config = {
        'protocol': 'rewater-fixed-matrix-v1', 'model': args.model, 'reasoning': 'low',
        'codex': cli_version, 'timeout_s': args.timeout, 'output_budget': 'Codex CLI default for both stages',
        'codex_flags': list(MODEL_FLAGS), 'scipy': scipy.__version__, 'repeats': args.repeats,
        'workers': args.workers, 'trial_order_seed': args.seed, 'trials': trials,
        'case_snapshot_sha256': digest(snapshot),
        'source_hashes': {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest()
                          for name in ('run.py', 'cases.py', 'grader.py')},
    }
    save(output / 'manifest.json', config)

    def work(trial):
        result = execute_trial(cases[trial['case_id']], output / trial['path'], executable, config)
        print(f"{trial['path']}: {result['formulation']['answer_status']}", flush=True)
        return result

    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        results = list(workers.map(work, trials))
    summary = summarize(results)
    save(output / 'summary.json', summary)
    print(dump(summary), end='')
    if not summary['fixed_matrix_pairs']:
        raise SystemExit('No fixed-matrix pairs were produced. The attempted requests remain in the run directory.')


def replay(directory, details):
    config = read(directory / 'manifest.json')
    snapshot = (directory / 'cases.json').read_text(encoding='utf-8')
    if digest(snapshot) != config['case_snapshot_sha256']:
        raise ValueError('The case snapshot differs from the recorded case data.')
    cases = {case['id']: case for case in json.loads(snapshot)}
    results = [score_trial(cases[trial['case_id']], directory / trial['path'], replay=True)
               for trial in config['trials']]
    summary = summarize(results)
    if summary != read(directory / 'summary.json'):
        raise SystemExit('The replay differs from the archived summary.')
    print(dump({'summary': summary, 'trials': results} if details else summary), end='')


def check_cases():
    for case_id,case in load_cases().items():
        reference = solve_matrix(reference_model(case))
        if not grade_solution(case, reference)['passed']:
            raise ValueError(f'{case_id}: does not match its declared reference result')
        if reference['x'] is not None and not business_check(case, reference['x'])['passed']:
            raise ValueError(f'{case_id}: reference solution failed the independent business check')
        print(case_id, reference['status'], reference['objective'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    live = commands.add_parser('run', help='run live paired trials and save their complete evidence')
    live.add_argument('--model', required=True)
    live.add_argument('--output', type=Path, required=True)
    live.add_argument('--repeats', type=int, default=2)
    live.add_argument('--seed', type=int, default=1215)
    live.add_argument('--workers', type=int, default=2)
    live.add_argument('--timeout', type=int, default=90)
    offline = commands.add_parser('replay', help='regrade saved answers without model calls')
    offline.add_argument('directory', type=Path)
    offline.add_argument('--details', action='store_true', help='include each newly computed grading record')
    commands.add_parser('check-cases', help='verify each case and its reference answer')
    args = parser.parse_args()
    if args.command == 'run':
        if min(args.repeats, args.workers, args.timeout) < 1:
            parser.error('repeats, workers, and timeout must be positive')
        run(args)
    elif args.command == 'replay':
        replay(args.directory, args.details)
    else:
        check_cases()


if __name__ == '__main__':
    main()
