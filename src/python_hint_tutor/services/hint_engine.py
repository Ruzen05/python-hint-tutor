"""3-tier Socratic Hint Engine with AST diagnostics, LLM rewriter, and anti-leak guardrail."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any

import httpx

from python_hint_tutor.config import Settings
from python_hint_tutor.models import EvaluationResult, Exercise, HintResult, HintTier

_PLACEHOLDER_MARKERS = ("___", "...", "TODO", "<your", "<fill", "pass  #")


@dataclass(slots=True)
class _Diagnosis:
    issue_code: str
    summary: str
    line_no: int | None
    concept_note: str
    nudge: str
    guided: str
    scaffold: str


def _first_concept_line(exercise: Exercise, index: int = 0) -> str:
    notes = [line.strip() for line in exercise.concept_notes.splitlines() if line.strip()]
    if not notes:
        return "Break the problem into input validation, core transformation, and return value."
    return notes[min(index, len(notes) - 1)]


def _extract_def_node(tree: ast.Module, function_name: str) -> ast.FunctionDef | None:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            return node
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            return node
    return None


def _is_stub_body(fn: ast.FunctionDef) -> bool:
    stmts = fn.body
    if stmts and isinstance(stmts[0], ast.Expr) and isinstance(stmts[0].value, ast.Constant):
        if isinstance(stmts[0].value.value, str):
            stmts = stmts[1:]
    if not stmts:
        return True
    if len(stmts) == 1:
        only = stmts[0]
        if isinstance(only, ast.Pass):
            return True
        if isinstance(only, ast.Expr) and isinstance(only.value, ast.Constant):
            if only.value.value is Ellipsis:
                return True
    return False


def _has_return_with_value(fn: ast.FunctionDef) -> bool:
    for node in ast.walk(fn):
        if isinstance(node, ast.Return) and node.value is not None:
            return True
    return False


def _uses_print_without_return(fn: ast.FunctionDef) -> int | None:
    if _has_return_with_value(fn):
        return None
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "print"
        ):
            return node.lineno
    return None


def _find_early_loop_return(fn: ast.FunctionDef) -> int | None:
    """Detect an unconditional ``return`` directly inside a loop body."""
    for node in ast.walk(fn):
        if isinstance(node, (ast.For, ast.While)):
            for stmt in node.body:
                if isinstance(stmt, ast.Return):
                    return stmt.lineno
    return None


def _find_list_mutation_in_loop(fn: ast.FunctionDef) -> int | None:
    mutating_methods = {"remove", "pop", "append", "insert", "clear"}
    for node in ast.walk(fn):
        if isinstance(node, ast.For) and isinstance(node.iter, ast.Name):
            iter_name = node.iter.id
            for inner in ast.walk(node):
                if (
                    isinstance(inner, ast.Call)
                    and isinstance(inner.func, ast.Attribute)
                    and isinstance(inner.func.value, ast.Name)
                    and inner.func.value.id == iter_name
                    and inner.func.attr in mutating_methods
                ):
                    return inner.lineno
    return None


def _find_missing_recursion_base_case(fn: ast.FunctionDef) -> int | None:
    calls_self = [
        node
        for node in ast.walk(fn)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == fn.name
    ]
    if not calls_self:
        return None
    has_if = any(isinstance(node, ast.If) for node in fn.body)
    if not has_if:
        return calls_self[0].lineno
    return None


def _find_range_off_by_one(fn: ast.FunctionDef) -> int | None:
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "range"
            and len(node.args) == 2
            and isinstance(node.args[1], ast.Name)
        ):
            return node.lineno
    return None


def _build_generic_scaffold(exercise: Exercise) -> str:
    fn_name = exercise.function_name
    scaffolds: dict[str, str] = {
        "variables_types": (
            f"def {fn_name}(...):\n"
            "    # 1. Convert string/numeric inputs with float(...) or int(...)\n"
            "    # 2. Compute result = ___\n"
            "    # 3. Return formatted/rounded result: return ___"
        ),
        "conditionals": (
            f"def {fn_name}(...):\n"
            "    if ___:  # check most specific / highest-priority condition first\n"
            "        return ___\n"
            "    elif ___:\n"
            "        return ___\n"
            "    else:\n"
            "        return ___"
        ),
        "loops": (
            f"def {fn_name}(...):\n"
            "    total = 0  # accumulator before the loop\n"
            "    for item in ___:\n"
            "        if ___:\n"
            "            total += ___\n"
            "    return total  # aligned with 'for', not inside it"
        ),
        "lists_dicts": (
            f"def {fn_name}(...):\n"
            "    result = ___  # fresh list or dict\n"
            "    for item in ___:\n"
            "        # update result without mutating input\n"
            "        ___\n"
            "    return result"
        ),
        "functions": (
            f"def {fn_name}(...):\n"
            "    # Step 1: handle lower/upper bounds or first transformation\n"
            "    intermediate = ___\n"
            "    # Step 2: compute final value and return it\n"
            "    return ___"
        ),
        "recursion": (
            f"def {fn_name}(...):\n"
            "    # 1. Guard invalid inputs if required\n"
            "    if ___:  # base case: stop recursing\n"
            "        return ___\n"
            f"    return ___  # combine current step with {fn_name}(smaller_input)"
        ),
        "exceptions": (
            f"def {fn_name}(...):\n"
            "    try:\n"
            "        # attempt risky operation (division or int(...) parse)\n"
            "        value = ___\n"
            "    except ___:  # catch specific exception type(s)\n"
            "        return ___  # or continue inside a loop\n"
            "    return value"
        ),
        "comprehensions": (
            f"def {fn_name}(...):\n"
            "    # List: [transform(x) for x in items if condition(x)]\n"
            "    # Dict: {k_expr: v_expr for k, v in mapping.items() if cond}\n"
            "    return ___"
        ),
    }
    return scaffolds.get(
        exercise.topic,
        f"def {fn_name}(...):\n    # 1. Prepare accumulator or state\n    # 2. Process inputs\n    return ___",
    )


def _diagnose_syntax_error(
    exercise: Exercise, code: str, evaluation: EvaluationResult
) -> _Diagnosis:
    msg = evaluation.error_message or "Invalid Python syntax."
    snippet = (evaluation.failed_case or "").strip()
    line_match = re.search(r"line (\d+)", msg)
    line_no = int(line_match.group(1)) if line_match else None

    if evaluation.error_type == "IndentationError":
        return _Diagnosis(
            issue_code="indentation_error",
            summary=f"Indentation error near line {line_no or '?'}",
            line_no=line_no,
            concept_note="Python uses consistent 4-space indentation to group statements inside blocks.",
            nudge="Check how your lines line up inside the function or loop—does Python expect an indented or dedented block here?",
            guided=(
                f"Line {line_no or '?'} has an unexpected indentation level (`{msg}`). "
                "Every block after a colon (`def`, `if`, `for`, `try`) must indent consistently by 4 spaces."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if (
        snippet.endswith((")", "]"))
        or any(
            snippet.startswith(kw)
            for kw in ("def ", "if ", "elif ", "else", "for ", "while ", "try", "except")
        )
        and not snippet.endswith(":")
    ):
        return _Diagnosis(
            issue_code="missing_colon_or_syntax",
            summary=f"Syntax issue near line {line_no or '?'} (possibly missing ':' or mismatched delimiter)",
            line_no=line_no,
            concept_note="Compound statements (`def`, `if`, `for`, `try`, `except`) must end with a colon `:`.",
            nudge="Look closely at the end of the flagged line (and the line just above it)—did you close all brackets and add a colon?",
            guided=(
                f"Python raised `SyntaxError` on line {line_no or '?'}: `{msg}`. "
                "Check whether a header statement is missing a trailing `:` or a parenthesis/quote from the previous line is unclosed."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    return _Diagnosis(
        issue_code="syntax_error",
        summary=f"SyntaxError near line {line_no or '?'}",
        line_no=line_no,
        concept_note="Python parses the entire file into an AST before running; fix the first syntax error from top to bottom.",
        nudge="Read the line mentioned in the error and the line immediately above it—what punctuation or keyword looks out of place?",
        guided=(
            f"Line {line_no or '?'} could not be parsed (`{msg}`). "
            "Common causes are `=` instead of `==` in conditions, missing `:`, or unclosed quotes/parentheses."
        ),
        scaffold=_build_generic_scaffold(exercise),
    )


def analyze_submission(
    exercise: Exercise,
    code: str,
    evaluation: EvaluationResult,
) -> _Diagnosis:
    """Analyze learner code and evaluation result to produce a structured Socratic diagnosis."""
    if evaluation.passed:
        return _Diagnosis(
            issue_code="already_passing",
            summary="All tests pass",
            line_no=None,
            concept_note=_first_concept_line(exercise, 0),
            nudge="Your solution already passes all test cases! Can you think of any edge case or readability improvement?",
            guided="All assertions passed. Double-check variable names, docstrings, and time/space clarity.",
            scaffold="No scaffold needed—your implementation already satisfies every test case.",
        )

    if evaluation.error_type == "SecurityError":
        return _Diagnosis(
            issue_code="security_blocked",
            summary="Sandbox blocked restricted module or call",
            line_no=None,
            concept_note="All exercises in this tutor are solved with pure in-memory Python—no files, OS commands, or `eval`.",
            nudge="Why did your solution reach for an OS, file, or dynamic execution helper? How can you solve this purely with Python data structures?",
            guided=(
                f"The static AST safety guard rejected part of your code: {evaluation.error_message} "
                "Remove restricted imports/calls and compute the result directly in memory."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if evaluation.error_type in {"SyntaxError", "IndentationError"}:
        return _diagnose_syntax_error(exercise, code, evaluation)

    # Syntactically valid AST analysis
    tree: ast.Module | None = None
    try:
        tree = ast.parse(code)
    except SyntaxError:
        tree = None

    fn = _extract_def_node(tree, exercise.function_name) if tree is not None else None

    if fn is None and evaluation.error_type in {"NameError", "EmptySubmission", None}:
        return _Diagnosis(
            issue_code="missing_function",
            summary=f"Expected function `{exercise.function_name}` not found",
            line_no=1,
            concept_note=f"The test suite imports and calls `{exercise.function_name}(...)` by exact name.",
            nudge=f"Have you defined the function `{exercise.function_name}` with the exact spelling from the starter code?",
            guided=(
                f"The runner could not find `def {exercise.function_name}(...)`. "
                "Keep the starter function signature intact and put your logic inside its body."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if fn is not None and _is_stub_body(fn):
        return _Diagnosis(
            issue_code="starter_stub",
            summary="Function body still contains only `pass` / stub",
            line_no=fn.lineno,
            concept_note=_first_concept_line(exercise, 0),
            nudge="What inputs does your function receive, and what type of value should it return?",
            guided=(
                f"`{exercise.function_name}` currently has no implementation beyond `pass`. "
                f"Start here: {_first_concept_line(exercise, 0)}"
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    # Check runtime error types first when specific
    err = evaluation.error_type or ""

    if err == "TimeoutError":
        return _Diagnosis(
            issue_code="timeout",
            summary="Execution timed out (likely infinite loop or runaway recursion)",
            line_no=fn.lineno if fn else None,
            concept_note="Every `while` loop and recursive call must strictly advance toward a stopping condition.",
            nudge="Which condition is supposed to stop your loop or recursion, and is it guaranteed to become true?",
            guided=(
                "Your code exceeded the sandbox time limit. Check loop counters (`while` updates) or "
                "recursive arguments to confirm each step shrinks toward the base case."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "RecursionError":
        return _Diagnosis(
            issue_code="recursion_error",
            summary="Maximum recursion depth exceeded",
            line_no=fn.lineno if fn else None,
            concept_note="Recursion requires a reachable base case AND a recursive call on a smaller subproblem.",
            nudge="When your function calls itself, what stops it from calling itself forever?",
            guided=(
                "A `RecursionError` means the base case was either missing, placed after the recursive call, "
                "or never reached because the argument did not move closer to the base value."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "KeyError":
        return _Diagnosis(
            issue_code="key_error",
            summary=f"Missing dictionary key ({evaluation.error_message})",
            line_no=None,
            concept_note="Direct `d[key]` lookup raises `KeyError` when `key` is not yet in `d`.",
            nudge="What happens the very first time you look up a key that has not been stored in the dictionary yet?",
            guided=(
                f"`KeyError: {evaluation.error_message}` occurred because a key was accessed before being inserted. "
                "Use `counts.get(key, 0)` or check `if key in counts:` before reading."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "IndexError":
        return _Diagnosis(
            issue_code="index_error",
            summary=f"Sequence index out of range ({evaluation.error_message})",
            line_no=None,
            concept_note="Valid indices for a sequence of length `L` run from `0` to `L - 1`.",
            nudge="Could your index reach `len(items)` or access an empty sequence?",
            guided=(
                f"`IndexError` ({evaluation.error_message}) means an index went past the valid `0 .. len-1` bounds. "
                "Prefer iterating directly (`for x in items:`) or check boundary indices."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "TypeError":
        return _Diagnosis(
            issue_code="type_error",
            summary=f"Type mismatch ({evaluation.error_message})",
            line_no=None,
            concept_note="Python does not implicitly add strings and numbers or let you index/call mismatched types.",
            nudge="Check the types of the variables in your failing operation—are any of them still `str` or `None`?",
            guided=(
                f"`TypeError: {evaluation.error_message}`. Verify you converted inputs (e.g., `float(...)`/`int(...)`) "
                "or handled invalid types in `try / except TypeError` if required by the prompt."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "ValueError":
        return _Diagnosis(
            issue_code="value_error",
            summary=f"Unhandled ValueError ({evaluation.error_message})",
            line_no=None,
            concept_note="Conversions like `int('abc')` raise `ValueError`; wrap unsafe conversions in `try / except ValueError`.",
            nudge="What happens when an input cannot be converted or fails validation?",
            guided=(
                f"`ValueError: {evaluation.error_message}` escaped your function. "
                "Wrap the conversion in `try / except ValueError:` if invalid inputs should be skipped, "
                "or check whether the exercise expects you to raise `ValueError` explicitly."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    if err == "ZeroDivisionError":
        return _Diagnosis(
            issue_code="zero_division",
            summary="Division by zero occurred",
            line_no=None,
            concept_note="Guard divisors against `0` or wrap division in `try / except ZeroDivisionError:`.",
            nudge="What should your function do when the denominator is `0`?",
            guided=(
                "A `ZeroDivisionError` occurred during division. Place the division inside a `try:` block "
                "and catch `ZeroDivisionError` (or check `if b == 0:` before dividing)."
            ),
            scaffold=_build_generic_scaffold(exercise),
        )

    # AST structural bug detectors (when AssertionError or wrong output occurred)
    if fn is not None:
        print_line = _uses_print_without_return(fn)
        if print_line is not None:
            return _Diagnosis(
                issue_code="print_instead_of_return",
                summary=f"Uses `print()` on line {print_line} instead of `return`",
                line_no=print_line,
                concept_note="`print()` displays text to the console and returns `None`; callers need `return` to receive a value.",
                nudge="Are you sending the answer back to the caller, or only printing it to the screen?",
                guided=(
                    f"Line {print_line} calls `print(...)`, and `{exercise.function_name}` never returns a value "
                    "(so Python returns `None`). Replace `print(...)` with `return ...`."
                ),
                scaffold=_build_generic_scaffold(exercise),
            )

        if not _has_return_with_value(fn):
            return _Diagnosis(
                issue_code="missing_return",
                summary=f"`{exercise.function_name}` never returns a value",
                line_no=fn.lineno,
                concept_note="A Python function without a `return <value>` statement implicitly returns `None`.",
                nudge="Check every path through your function—what value is actually returned to the caller?",
                guided=(
                    f"`{exercise.function_name}` (defined on line {fn.lineno}) has no `return` with a value, "
                    "so tests receive `None`. Add `return <result>` at the end of your logic."
                ),
                scaffold=_build_generic_scaffold(exercise),
            )

        early_line = _find_early_loop_return(fn)
        if early_line is not None:
            return _Diagnosis(
                issue_code="early_loop_return",
                summary=f"`return` inside loop on line {early_line} exits on the first iteration",
                line_no=early_line,
                concept_note="Placing an unconditional `return` inside a `for`/`while` loop stops the loop after item #1.",
                nudge="Does your loop finish inspecting every item before returning, or does it exit early?",
                guided=(
                    f"Look at line {early_line}: `return` is indented inside the loop body, so the function stops "
                    "after the very first iteration. Dedent `return` so it aligns with `for` (runs after the loop)."
                ),
                scaffold=_build_generic_scaffold(exercise),
            )

        mut_line = _find_list_mutation_in_loop(fn)
        if mut_line is not None:
            return _Diagnosis(
                issue_code="mutate_while_iterating",
                summary=f"Mutating iterated list on line {mut_line}",
                line_no=mut_line,
                concept_note="Modifying a list while iterating over it shifts indices and causes elements to be skipped.",
                nudge="What happens to the loop's position if you add or remove elements from the same list you are looping over?",
                guided=(
                    f"Line {mut_line} mutates the list you are currently iterating over. "
                    "Instead, create a new empty list and `.append()` matching items into it."
                ),
                scaffold=_build_generic_scaffold(exercise),
            )

        if exercise.topic == "recursion":
            rec_line = _find_missing_recursion_base_case(fn)
            if rec_line is not None:
                return _Diagnosis(
                    issue_code="missing_base_case",
                    summary=f"Recursive call on line {rec_line} has no top-level base case `if`",
                    line_no=rec_line,
                    concept_note="A recursive function must check its stopping condition (`if`) before calling itself.",
                    nudge="Before calling the function recursively, what simple input can you answer immediately?",
                    guided=(
                        f"Line {rec_line} makes a recursive call without a visible base-case `if` guard at the top "
                        "of the function. Add an `if` check for the smallest/invalid input first."
                    ),
                    scaffold=_build_generic_scaffold(exercise),
                )

        if exercise.topic == "loops":
            range_line = _find_range_off_by_one(fn)
            if range_line is not None:
                return _Diagnosis(
                    issue_code="range_off_by_one",
                    summary=f"`range(..., n)` on line {range_line} may exclude the upper bound",
                    line_no=range_line,
                    concept_note="`range(start, stop)` generates numbers up to `stop - 1` (the stop bound is exclusive).",
                    nudge="Check the upper bound of your `range(...)`—is the last number `n` supposed to be included?",
                    guided=(
                        f"On line {range_line}, `range(..., n)` stops before `n`. "
                        "If the problem is inclusive of `n`, use `range(..., n + 1)`."
                    ),
                    scaffold=_build_generic_scaffold(exercise),
                )

    # Generic AssertionError fallback with failed_case context
    failed = (
        evaluation.failed_case or evaluation.error_message or "Output did not match expected test."
    )
    return _Diagnosis(
        issue_code="assertion_failed",
        summary=f"Test assertion failed: {failed}",
        line_no=fn.lineno if fn else None,
        concept_note=_first_concept_line(exercise, 1),
        nudge=(
            f"One test failed (`{failed}`). Trace your function step by step on that exact input—"
            "where does your intermediate value diverge from what you expected?"
        ),
        guided=(
            f"Failing case: `{failed}`. Review the boundary conditions and ordering of operations. "
            f"Key concept: {_first_concept_line(exercise, 1)}"
        ),
        scaffold=_build_generic_scaffold(exercise),
    )


def enforce_socratic_guardrail(
    hint_text: str,
    exercise: Exercise,
    tier: HintTier,
) -> tuple[str, bool]:
    """Ensure a hint never leaks a complete copy-paste solution implementation.

    Detects fenced Python code blocks or multi-line ``def <function_name>`` blocks
    that contain concrete ``return`` logic without Socratic placeholders.
    """
    triggered = False

    def _looks_like_complete_solution(block: str) -> bool:
        has_placeholders = any(marker in block for marker in _PLACEHOLDER_MARKERS)
        if has_placeholders:
            return False

        # Check if block parses as valid Python defining a non-trivial function with return
        cleaned = block.strip()
        if not cleaned:
            return False
        try:
            mod = ast.parse(cleaned)
        except SyntaxError:
            # Heuristic fallback for partial multi-line code leaks
            lines = [
                ln.strip()
                for ln in cleaned.splitlines()
                if ln.strip() and not ln.strip().startswith("#")
            ]
            has_def = any(ln.startswith("def ") for ln in lines)
            has_return = any(ln.startswith("return ") for ln in lines)
            return has_def and has_return and len(lines) >= 2

        for node in mod.body:
            if isinstance(node, ast.FunctionDef):
                if _has_return_with_value(node) and not _is_stub_body(node):
                    # Any concrete body with return and at least 2 statements or a loop/if/comprehension
                    concrete_nodes = [
                        n
                        for n in ast.walk(node)
                        if isinstance(
                            n,
                            (
                                ast.For,
                                ast.While,
                                ast.If,
                                ast.Try,
                                ast.ListComp,
                                ast.DictComp,
                                ast.Assign,
                                ast.AugAssign,
                                ast.BinOp,
                                ast.Call,
                            ),
                        )
                    ]
                    if concrete_nodes or len(node.body) >= 1:
                        return True
        return False

    # 1. Inspect fenced code blocks ```...```
    fenced_pattern = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)

    def _replace_fenced(match: re.Match[str]) -> str:
        nonlocal triggered
        code_body = match.group(1)
        if _looks_like_complete_solution(code_body):
            triggered = True
            return f"```python\n{_build_generic_scaffold(exercise)}\n```"
        return match.group(0)

    sanitized = fenced_pattern.sub(_replace_fenced, hint_text)

    # 2. Inspect unfenced multi-line `def <fn>:` blocks if nothing was fenced
    if not triggered and f"def {exercise.function_name}" in sanitized:
        lines = sanitized.splitlines()
        out_lines: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            if re.match(rf"^\s*def\s+{re.escape(exercise.function_name)}\s*\(", line):
                block_lines = [line]
                j = i + 1
                while j < len(lines) and (lines[j].startswith((" ", "\t")) or not lines[j].strip()):
                    block_lines.append(lines[j])
                    j += 1
                candidate = "\n".join(block_lines)
                if _looks_like_complete_solution(candidate):
                    triggered = True
                    if tier == HintTier.SCAFFOLD:
                        out_lines.append(_build_generic_scaffold(exercise))
                    else:
                        out_lines.append(
                            "[Solution code redacted — trace the steps conceptually before writing the body.]"
                        )
                    i = j
                    continue
            out_lines.append(line)
            i += 1
        sanitized = "\n".join(out_lines)

    # 3. For Tier 1 (nudge), strip any fenced blocks altogether so Tier 1 stays conceptual
    if tier == HintTier.NUDGE and "```" in sanitized:
        triggered = True
        sanitized = fenced_pattern.sub(
            "[Code snippet omitted in Tier 1 nudge — try tracing the logic first!]",
            sanitized,
        )

    if triggered:
        sanitized = (
            sanitized.strip()
            + "\n\n(Socratic guardrail: full implementation withheld so you can write the final logic yourself.)"
        )

    return sanitized.strip(), triggered


class HintEngine:
    """Generates 3-tier Socratic hints using AST diagnostics and optional LLM rewriting."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._http_client = http_client

    async def generate_hint(
        self,
        exercise: Exercise,
        code: str,
        evaluation: EvaluationResult,
        level: int = 1,
    ) -> HintResult:
        """Produce a Socratic hint at Tier 1 (nudge), 2 (guided), or 3 (scaffold)."""
        tier = HintTier(max(1, min(3, level)))
        diagnosis = analyze_submission(exercise, code, evaluation)

        heuristic_text = {
            HintTier.NUDGE: diagnosis.nudge,
            HintTier.GUIDED: diagnosis.guided,
            HintTier.SCAFFOLD: diagnosis.scaffold,
        }[tier]

        hint_text = heuristic_text
        source: str = "heuristic"

        if self.settings.llm_provider != "none" and not evaluation.passed:
            rewritten = await self._rewrite_with_llm(
                exercise=exercise,
                code=code,
                evaluation=evaluation,
                diagnosis=diagnosis,
                tier=tier,
            )
            if rewritten:
                hint_text = rewritten
                source = "llm"

        safe_text, guardrail_triggered = enforce_socratic_guardrail(hint_text, exercise, tier)

        return HintResult(
            exercise_id=exercise.id,
            tier=int(tier),
            tier_name=tier.label,  # type: ignore[arg-type]
            hint_text=safe_text,
            concept_note=diagnosis.concept_note,
            detected_issue=diagnosis.summary,
            source=source,  # type: ignore[arg-type]
            guardrail_triggered=guardrail_triggered,
        )

    async def _rewrite_with_llm(
        self,
        exercise: Exercise,
        code: str,
        evaluation: EvaluationResult,
        diagnosis: _Diagnosis,
        tier: HintTier,
    ) -> str | None:
        """Optionally rewrite the diagnostic context into a Socratic hint via Ollama/Gemini/OpenAI."""
        provider = self.settings.llm_provider
        if provider in {"openai", "gemini"} and not self.settings.llm_api_key:
            return None

        tier_instruction = {
            HintTier.NUDGE: (
                "Tier 1 (Nudge): Ask ONE brief Socratic question pointing toward the failing area. "
                "Do NOT include any code."
            ),
            HintTier.GUIDED: (
                "Tier 2 (Guided): Pinpoint the exact line or bug pattern and explain the Python concept "
                "behind it. Do NOT write the solved function."
            ),
            HintTier.SCAFFOLD: (
                "Tier 3 (Scaffold): Provide a short pseudocode or fill-in-the-blank skeleton using `___` "
                "placeholders. NEVER provide a complete working solution."
            ),
        }[tier]

        system_prompt = (
            "You are a Socratic Python tutor. Help the learner discover the fix themselves. "
            "Never output a complete, runnable solution implementation. "
            f"{tier_instruction}"
        )
        user_prompt = (
            f"Exercise: {exercise.title}\n"
            f"Prompt: {exercise.prompt}\n"
            f"Target function: {exercise.function_name}\n"
            f"Error: {evaluation.error_type}: {evaluation.error_message}\n"
            f"Failed case: {evaluation.failed_case}\n"
            f"Static diagnosis: {diagnosis.summary}\n"
            f"Learner code:\n```python\n{code}\n```"
        )

        try:
            if self._http_client is not None:
                return await self._dispatch_llm(
                    self._http_client, provider, system_prompt, user_prompt
                )
            async with httpx.AsyncClient(timeout=self.settings.llm_timeout) as client:
                return await self._dispatch_llm(client, provider, system_prompt, user_prompt)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return None

    async def _dispatch_llm(
        self,
        client: httpx.AsyncClient,
        provider: str,
        system_prompt: str,
        user_prompt: str,
    ) -> str | None:
        base_url = self.settings.llm_base_url.rstrip("/")
        model = self.settings.llm_model

        if provider == "ollama":
            resp = await client.post(
                f"{base_url}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            content = data.get("message", {}).get("content", "")
            return content.strip() or None

        if provider == "openai":
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.llm_api_key}"},
                json={
                    "model": model,
                    "temperature": 0.3,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices", [])
            if not choices:
                return None
            content = choices[0].get("message", {}).get("content", "")
            return content.strip() or None

        if provider == "gemini":
            resp = await client.post(
                f"{base_url}/models/{model}:generateContent",
                params={"key": self.settings.llm_api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(str(p.get("text", "")) for p in parts).strip()
            return text or None

        return None
