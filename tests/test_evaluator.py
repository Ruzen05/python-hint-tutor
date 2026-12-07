"""Tests for static AST safety guard and isolated subprocess evaluator."""

from __future__ import annotations

import pytest

from python_hint_tutor.services.curriculum import get_builtin_exercise
from python_hint_tutor.services.evaluator import (
    SafetyError,
    evaluate_submission,
    validate_code_safety,
)


@pytest.mark.parametrize(
    "dangerous_code",
    [
        "import os\ndef f(): return os.system('whoami')",
        "import subprocess\ndef f(): return subprocess.run(['echo', 'hi'])",
        "from pathlib import Path\ndef f(): return Path('x.txt').write_text('hack')",
        "def f(): return eval('1 + 1')",
        "def f(): exec('x = 1')",
        "def f():\n    with open('secret.txt', 'w') as fh:\n        fh.write('bad')\n",
        "def f(): return ().__class__.__bases__[0].__subclasses__()",
    ],
)
def test_ast_safety_blocks_dangerous_constructs(dangerous_code: str) -> None:
    with pytest.raises(SafetyError):
        validate_code_safety(dangerous_code)

    ex = get_builtin_exercise("loops") or get_builtin_exercise("loop_sum_multiples")
    assert ex is not None
    result = evaluate_submission(ex, dangerous_code)
    assert result.passed is False
    assert result.error_type == "SecurityError"


def test_evaluator_runs_passing_submission() -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None
    code = (
        "def sum_multiples(n: int) -> int:\n"
        "    return sum(i for i in range(1, n + 1) if i % 3 == 0 or i % 5 == 0)\n"
    )
    result = evaluate_submission(ex, code)
    assert result.passed is True
    assert result.error_type is None
    assert result.failed_case is None


def test_evaluator_reports_failing_assertion_and_runtime_errors() -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None

    off_by_one = (
        "def sum_multiples(n: int) -> int:\n"
        "    return sum(i for i in range(1, n) if i % 3 == 0 or i % 5 == 0)\n"
    )
    fail_res = evaluate_submission(ex, off_by_one)
    assert fail_res.passed is False
    assert fail_res.error_type == "AssertionError"
    assert fail_res.failed_case is not None
    assert "sum_multiples" in fail_res.failed_case

    syntax_bad = "def sum_multiples(n)\n    return 0\n"
    syn_res = evaluate_submission(ex, syntax_bad)
    assert syn_res.passed is False
    assert syn_res.error_type == "SyntaxError"


def test_evaluator_times_out_infinite_loop() -> None:
    ex = get_builtin_exercise("loop_sum_multiples")
    assert ex is not None
    infinite = "def sum_multiples(n: int) -> int:\n    while True:\n        pass\n"
    res = evaluate_submission(ex, infinite, timeout=0.6)
    assert res.passed is False
    assert res.error_type == "TimeoutError"
