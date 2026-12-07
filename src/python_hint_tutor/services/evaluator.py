"""Static AST safety guard and isolated subprocess test runner for learner code."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from python_hint_tutor.models import EvaluationResult, Exercise

BLOCKED_MODULES: frozenset[str] = frozenset(
    {
        "builtins",
        "ctypes",
        "glob",
        "http",
        "httpx",
        "importlib",
        "marshal",
        "multiprocessing",
        "os",
        "pathlib",
        "pickle",
        "pty",
        "requests",
        "shutil",
        "signal",
        "socket",
        "subprocess",
        "sys",
        "tempfile",
        "threading",
        "urllib",
    }
)

BLOCKED_CALLS: frozenset[str] = frozenset(
    {
        "__import__",
        "breakpoint",
        "compile",
        "delattr",
        "eval",
        "exec",
        "getattr",
        "globals",
        "input",
        "locals",
        "open",
        "setattr",
        "vars",
    }
)

BLOCKED_ATTRS: frozenset[str] = frozenset(
    {
        "Popen",
        "__bases__",
        "__builtins__",
        "__class__",
        "__code__",
        "__globals__",
        "__import__",
        "__mro__",
        "__subclasses__",
        "call",
        "check_call",
        "check_output",
        "fork",
        "popen",
        "remove",
        "rmdir",
        "run",
        "spawn",
        "system",
        "unlink",
        "write_bytes",
        "write_text",
    }
)

RESULT_SENTINEL = "__PYTUTOR_RESULT__:"

_HARNESS_TEMPLATE = """import json
import sys
import traceback

_LEARNER_CODE = {learner_code!r}
_TESTS_CODE = {tests_code!r}

_result = {{
    "passed": False,
    "error_type": None,
    "error_message": None,
    "failed_case": None,
}}

_namespace = {{"__name__": "__main__"}}

try:
    exec(compile(_LEARNER_CODE, "<submission>", "exec"), _namespace)
    exec(compile(_TESTS_CODE, "<tests>", "exec"), _namespace)
    _result["passed"] = True
except AssertionError as exc:
    _result["error_type"] = "AssertionError"
    _msg = str(exc) or "Test assertion failed"
    _result["error_message"] = _msg
    _result["failed_case"] = _msg
except Exception as exc:
    _result["error_type"] = type(exc).__name__
    _result["error_message"] = str(exc) or type(exc).__name__
    tb_lines = traceback.format_exc().strip().splitlines()
    if tb_lines:
        _result["failed_case"] = tb_lines[-1]

sys.__stdout__.write("{sentinel}" + json.dumps(_result) + "\\n")
sys.__stdout__.flush()
"""


class SafetyError(ValueError):
    """Raised when learner code violates static AST safety rules."""


def validate_code_safety(code: str) -> None:
    """Inspect learner AST and reject dangerous imports, calls, and dunder escapes.

    Raises:
        SyntaxError: If the learner code cannot be parsed by Python's AST.
        SafetyError: If disallowed modules, builtins, or attributes are referenced.
    """
    tree = ast.parse(code, filename="<submission>", mode="exec")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_MODULES:
                    raise SafetyError(
                        f"Blocked import '{alias.name}' on line {node.lineno}: "
                        "system, network, and filesystem modules are disabled in the sandbox."
                    )

        elif isinstance(node, ast.ImportFrom):
            module_name = node.module or ""
            root = module_name.split(".")[0]
            if root in BLOCKED_MODULES:
                raise SafetyError(
                    f"Blocked import from '{module_name}' on line {node.lineno}: "
                    "system, network, and filesystem modules are disabled in the sandbox."
                )

        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALLS:
                raise SafetyError(
                    f"Blocked builtin call '{node.func.id}()' on line {node.lineno}: "
                    "dynamic execution and file I/O are disabled in the sandbox."
                )
            if isinstance(node.func, ast.Attribute) and node.func.attr in BLOCKED_ATTRS:
                raise SafetyError(
                    f"Blocked attribute call '.{node.func.attr}()' on line {node.lineno}: "
                    "process execution and file mutation are disabled in the sandbox."
                )

        elif isinstance(node, ast.Attribute) and node.attr in BLOCKED_ATTRS:
            raise SafetyError(
                f"Blocked attribute access '.{node.attr}' on line {node.lineno}: "
                "restricted runtime/system attributes are disabled in the sandbox."
            )


def evaluate_submission(
    exercise: Exercise,
    code: str,
    timeout: float = 3.0,
) -> EvaluationResult:
    """Safely evaluate learner code against an exercise's test suite in an isolated subprocess."""
    start = time.perf_counter()

    if not code.strip():
        return EvaluationResult(
            passed=False,
            error_type="EmptySubmission",
            error_message="No code submitted yet. Implement the function and try again.",
            duration_ms=0.0,
        )

    try:
        validate_code_safety(code)
    except SyntaxError as exc:
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        line_info = f"line {exc.lineno}" if exc.lineno else "unknown line"
        return EvaluationResult(
            passed=False,
            error_type=type(exc).__name__,
            error_message=f"{exc.msg} ({line_info})",
            failed_case=exc.text.strip() if exc.text else None,
            duration_ms=elapsed,
        )
    except SafetyError as exc:
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        return EvaluationResult(
            passed=False,
            error_type="SecurityError",
            error_message=str(exc),
            duration_ms=elapsed,
        )

    harness_source = _HARNESS_TEMPLATE.format(
        learner_code=code,
        tests_code=exercise.tests_code,
        sentinel=RESULT_SENTINEL,
    )

    with tempfile.TemporaryDirectory(prefix="pytutor_eval_") as tmp_dir:
        runner_path = Path(tmp_dir) / "runner.py"
        runner_path.write_text(harness_source, encoding="utf-8")

        try:
            completed = subprocess.run(
                [sys.executable, "-I", str(runner_path)],
                shell=False,
                timeout=timeout,
                capture_output=True,
                text=True,
                cwd=tmp_dir,
            )
        except subprocess.TimeoutExpired:
            elapsed = round((time.perf_counter() - start) * 1000, 2)
            return EvaluationResult(
                passed=False,
                error_type="TimeoutError",
                error_message=(
                    f"Execution timed out after {timeout:.1f}s. "
                    "Check for an infinite loop or missing recursion base case."
                ),
                duration_ms=elapsed,
            )

    elapsed = round((time.perf_counter() - start) * 1000, 2)
    user_stdout_lines: list[str] = []
    parsed_result: dict[str, object] | None = None

    for line in completed.stdout.splitlines():
        if line.startswith(RESULT_SENTINEL):
            payload = line[len(RESULT_SENTINEL) :]
            try:
                parsed_result = json.loads(payload)
            except json.JSONDecodeError:
                parsed_result = None
        else:
            user_stdout_lines.append(line)

    user_stdout = "\n".join(user_stdout_lines).strip()

    if parsed_result is None:
        stderr = completed.stderr.strip()
        return EvaluationResult(
            passed=False,
            error_type="RuntimeError",
            error_message=stderr or f"Runner exited with code {completed.returncode}.",
            stdout=user_stdout,
            duration_ms=elapsed,
        )

    return EvaluationResult(
        passed=bool(parsed_result.get("passed", False)),
        error_type=parsed_result.get("error_type") if not parsed_result.get("passed") else None,  # type: ignore[arg-type]
        error_message=parsed_result.get("error_message")
        if not parsed_result.get("passed")
        else None,  # type: ignore[arg-type]
        failed_case=parsed_result.get("failed_case") if not parsed_result.get("passed") else None,  # type: ignore[arg-type]
        stdout=user_stdout,
        duration_ms=elapsed,
    )
