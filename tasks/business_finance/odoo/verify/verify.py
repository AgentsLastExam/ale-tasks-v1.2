"""Run the unmodified v1.1 database evaluator in the task VM."""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

from ale_verify import CheckResult, Verification
from local_session import LocalSession, metadata
from v11_common import evaluate_variant_task, eval_work_dir, win_join


def main():
    cfg = SimpleNamespace(metadata=metadata())
    score, = asyncio.run(evaluate_variant_task(cfg, LocalSession()))
    report_path = Path(win_join(eval_work_dir(cfg.metadata['variant_name']), 'autograde_report.json'))
    report = json.loads(report_path.read_text(encoding='utf-8'))
    verification = Verification()
    verification.check('v1_1_sql_score', CheckResult(float(score), raw_value=report))
    verification.aggregate('overall', inputs=['v1_1_sql_score'])
    verification.write()


if __name__ == '__main__':
    main()
