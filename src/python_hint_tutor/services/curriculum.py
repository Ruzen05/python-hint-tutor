"""Built-in curated Python curriculum across 8 foundational topics."""

from __future__ import annotations

from python_hint_tutor.models import CORE_TOPICS, Exercise

EXERCISES: list[Exercise] = [
    # ------------------------------------------------------------------
    # 1. variables_types
    # ------------------------------------------------------------------
    Exercise(
        id="var_parse_total",
        topic="variables_types",
        title="Cast & Sum Receipt Strings",
        difficulty="beginner",
        function_name="receipt_total",
        prompt=(
            "Write a function `receipt_total(price_str, tax_str, quantity)` that takes "
            "string representations of a unit price and tax amount (e.g., `'12.50'`, `'1.25'`) "
            "plus an integer or numeric-string `quantity`, and returns the total rounded to 2 decimal places."
        ),
        starter_code=(
            "def receipt_total(price_str: str, tax_str: str, quantity: int | str) -> float:\n"
            '    """Return (price + tax) * quantity rounded to 2 decimals."""\n'
            "    # Convert each input to the right numeric type before computing\n"
            "    pass\n"
        ),
        concept_notes=(
            "1. Values from forms or CSVs arrive as `str` — adding two strings concatenates them instead of doing math.\n"
            "2. Use `float(...)` for decimal prices and `int(...)` (or `float(...)`) for quantities.\n"
            "3. Use `round(value, 2)` to avoid binary floating-point tails like `27.500000000000004`."
        ),
        tests_code=(
            "_r = receipt_total('12.50', '1.25', 2)\n"
            "assert _r == 27.5, f\"receipt_total('12.50', '1.25', 2) expected 27.5, got {_r!r}\"\n"
            "_r = receipt_total('9.99', '0.80', '3')\n"
            "assert _r == 32.37, f\"receipt_total('9.99', '0.80', '3') expected 32.37, got {_r!r}\"\n"
            "_r = receipt_total('0', '0', 5)\n"
            "assert _r == 0.0, f\"receipt_total('0', '0', 5) expected 0.0, got {_r!r}\"\n"
        ),
    ),
    Exercise(
        id="var_celsius_to_fahrenheit",
        topic="variables_types",
        title="Temperature Formatter",
        difficulty="beginner",
        function_name="format_fahrenheit",
        prompt=(
            "Write `format_fahrenheit(celsius)` that converts a numeric Celsius temperature "
            "(int, float, or numeric string) into Fahrenheit using `F = C * 9 / 5 + 32` and returns "
            "a string formatted to 1 decimal place followed by `'°F'` (e.g., `'98.6°F'`)."
        ),
        starter_code=(
            "def format_fahrenheit(celsius: int | float | str) -> str:\n"
            '    """Convert Celsius to Fahrenheit string with 1 decimal place."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Convert `celsius` with `float(celsius)` so strings and ints work uniformly.\n"
            "2. Operator precedence runs `*` and `/` left-to-right before `+`.\n"
            "3. Format with an f-string: `f'{fahrenheit:.1f}°F'`."
        ),
        tests_code=(
            "_r = format_fahrenheit(0)\n"
            "assert _r == '32.0°F', f\"format_fahrenheit(0) expected '32.0°F', got {_r!r}\"\n"
            "_r = format_fahrenheit('37')\n"
            "assert _r == '98.6°F', f\"format_fahrenheit('37') expected '98.6°F', got {_r!r}\"\n"
            "_r = format_fahrenheit(-40)\n"
            "assert _r == '-40.0°F', f\"format_fahrenheit(-40) expected '-40.0°F', got {_r!r}\"\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 2. conditionals
    # ------------------------------------------------------------------
    Exercise(
        id="cond_shipping_tier",
        topic="conditionals",
        title="Tiered Shipping Calculator",
        difficulty="beginner",
        function_name="shipping_cost",
        prompt=(
            "Write `shipping_cost(order_total, is_member)` returning the shipping fee:\n"
            "- Free (`0.0`) if `is_member` is True OR `order_total >= 50`.\n"
            "- `4.99` if `25 <= order_total < 50`.\n"
            "- `7.99` if `order_total < 25`."
        ),
        starter_code=(
            "def shipping_cost(order_total: float, is_member: bool) -> float:\n"
            '    """Return shipping fee based on order total and membership."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Check highest-priority or broadest free-shipping rule first (`is_member or order_total >= 50`).\n"
            "2. Boundary conditions matter: `order_total == 50` is free, `order_total == 25` is `4.99`.\n"
            "3. Avoid overlapping `if` blocks that overwrite earlier results — use `if / elif / else`."
        ),
        tests_code=(
            "_r = shipping_cost(10, True)\n"
            "assert _r == 0.0, f'shipping_cost(10, True) expected 0.0, got {_r!r}'\n"
            "_r = shipping_cost(50, False)\n"
            "assert _r == 0.0, f'shipping_cost(50, False) expected 0.0, got {_r!r}'\n"
            "_r = shipping_cost(25, False)\n"
            "assert _r == 4.99, f'shipping_cost(25, False) expected 4.99, got {_r!r}'\n"
            "_r = shipping_cost(24.99, False)\n"
            "assert _r == 7.99, f'shipping_cost(24.99, False) expected 7.99, got {_r!r}'\n"
        ),
    ),
    Exercise(
        id="cond_leap_year",
        topic="conditionals",
        title="Gregorian Leap Year",
        difficulty="beginner",
        function_name="is_leap_year",
        prompt=(
            "Write `is_leap_year(year)` returning `True` if `year` is a leap year and `False` otherwise. "
            "A year is a leap year if divisible by 4, EXCEPT years divisible by 100 are not leap years "
            "unless they are also divisible by 400."
        ),
        starter_code=(
            "def is_leap_year(year: int) -> bool:\n"
            '    """Return True if year is a Gregorian leap year."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Use `%` (modulo) to test divisibility: `year % 4 == 0`.\n"
            "2. Handle the most specific rule (`% 400 == 0`) or structure nested/boolean conditions carefully.\n"
            "3. Test century years like `1900` (False) and `2000` (True)."
        ),
        tests_code=(
            "assert is_leap_year(2024) is True, 'is_leap_year(2024) expected True'\n"
            "assert is_leap_year(1900) is False, 'is_leap_year(1900) expected False'\n"
            "assert is_leap_year(2000) is True, 'is_leap_year(2000) expected True'\n"
            "assert is_leap_year(2023) is False, 'is_leap_year(2023) expected False'\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 3. loops
    # ------------------------------------------------------------------
    Exercise(
        id="loop_sum_multiples",
        topic="loops",
        title="Sum Multiples Up To N",
        difficulty="beginner",
        function_name="sum_multiples",
        prompt=(
            "Write `sum_multiples(n)` returning the sum of all integers from `1` through `n` (inclusive) "
            "that are divisible by `3` or `5`. If `n < 1`, return `0`."
        ),
        starter_code=(
            "def sum_multiples(n: int) -> int:\n"
            '    """Sum integers in [1, n] divisible by 3 or 5."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. `range(1, n)` stops at `n - 1`; use `range(1, n + 1)` to include `n`.\n"
            "2. Initialize an accumulator `total = 0` before the loop and return it AFTER the loop finishes.\n"
            "3. Use `or` (`num % 3 == 0 or num % 5 == 0`) so multiples of 15 are counted only once."
        ),
        tests_code=(
            "_r = sum_multiples(10)\n"
            "assert _r == 33, f'sum_multiples(10) expected 33, got {_r!r}'\n"
            "_r = sum_multiples(15)\n"
            "assert _r == 60, f'sum_multiples(15) expected 60, got {_r!r}'\n"
            "_r = sum_multiples(0)\n"
            "assert _r == 0, f'sum_multiples(0) expected 0, got {_r!r}'\n"
        ),
    ),
    Exercise(
        id="loop_count_vowels",
        topic="loops",
        title="Case-Insensitive Vowel Counter",
        difficulty="beginner",
        function_name="count_vowels",
        prompt=(
            "Write `count_vowels(text)` returning the count of vowels (`a, e, i, o, u`) in `text`, "
            "treating uppercase and lowercase letters the same."
        ),
        starter_code=(
            "def count_vowels(text: str) -> int:\n"
            '    """Count vowels in text (case-insensitive)."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Iterate directly over characters (`for ch in text:`) instead of indexing unless needed.\n"
            "2. Normalize each character with `.lower()` before checking membership in `'aeiou'`.\n"
            "3. Make sure your `return` statement is outside the `for` loop so every character is visited."
        ),
        tests_code=(
            "_r = count_vowels('Hello World')\n"
            "assert _r == 3, f\"count_vowels('Hello World') expected 3, got {_r!r}\"\n"
            "_r = count_vowels('AEIOU')\n"
            "assert _r == 5, f\"count_vowels('AEIOU') expected 5, got {_r!r}\"\n"
            "_r = count_vowels('rhythm')\n"
            "assert _r == 0, f\"count_vowels('rhythm') expected 0, got {_r!r}\"\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 4. lists_dicts
    # ------------------------------------------------------------------
    Exercise(
        id="dict_word_frequency",
        topic="lists_dicts",
        title="Word Frequency Counter",
        difficulty="intermediate",
        function_name="word_frequency",
        prompt=(
            "Write `word_frequency(words)` taking a list of strings and returning a dictionary mapping "
            "each lowercase word to how many times it appears. Ignore empty strings."
        ),
        starter_code=(
            "def word_frequency(words: list[str]) -> dict[str, int]:\n"
            '    """Return lowercase word counts, skipping empty strings."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Accessing `counts[word]` before `word` exists in `counts` raises `KeyError`.\n"
            "2. Use `counts[w] = counts.get(w, 0) + 1` to safely initialize and increment.\n"
            "3. Normalize with `w = raw.strip().lower()` and skip when `not w`."
        ),
        tests_code=(
            "_r = word_frequency(['Apple', 'banana', 'apple', '', 'BANANA'])\n"
            "assert _r == {'apple': 2, 'banana': 2}, f'word_frequency mismatch: got {_r!r}'\n"
            "_r = word_frequency([])\n"
            "assert _r == {}, f'word_frequency([]) expected {{}}, got {_r!r}'\n"
        ),
    ),
    Exercise(
        id="list_remove_negatives",
        topic="lists_dicts",
        title="Filter Out Negatives Safely",
        difficulty="intermediate",
        function_name="keep_non_negative",
        prompt=(
            "Write `keep_non_negative(numbers)` returning a new list containing only numbers `>= 0` "
            "in their original order, without mutating the input list."
        ),
        starter_code=(
            "def keep_non_negative(numbers: list[int | float]) -> list[int | float]:\n"
            '    """Return a new list with only values >= 0."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Removing items from a list while looping over that same list skips elements!\n"
            "2. Build a new result list and `.append(n)` when `n >= 0`.\n"
            "3. Keep `0` — non-negative means `>= 0`, not `> 0`."
        ),
        tests_code=(
            "_src = [-3, -1, 0, 4, -2, 5]\n"
            "_r = keep_non_negative(_src)\n"
            "assert _r == [0, 4, 5], f'keep_non_negative expected [0, 4, 5], got {_r!r}'\n"
            "assert _src == [-3, -1, 0, 4, -2, 5], 'Input list must not be mutated'\n"
            "assert keep_non_negative([-5, -1]) == [], 'All-negative list should yield []'\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 5. functions
    # ------------------------------------------------------------------
    Exercise(
        id="func_clamp_value",
        topic="functions",
        title="Clamp With Default Bounds",
        difficulty="beginner",
        function_name="clamp",
        prompt=(
            "Write `clamp(value, low=0, high=100)` that returns `low` if `value < low`, "
            "`high` if `value > high`, and `value` otherwise."
        ),
        starter_code=(
            "def clamp(value: float, low: float = 0, high: float = 100) -> float:\n"
            '    """Restrict value to the inclusive range [low, high]."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Default parameter values (`low=0, high=100`) let callers omit optional arguments.\n"
            "2. Remember to `return` the clamped value rather than `print`ing it.\n"
            "3. You can also express this cleanly with `max(low, min(high, value))` or `if/elif/else`."
        ),
        tests_code=(
            "assert clamp(50) == 50, f'clamp(50) expected 50, got {clamp(50)!r}'\n"
            "assert clamp(-10) == 0, f'clamp(-10) expected 0, got {clamp(-10)!r}'\n"
            "assert clamp(150) == 100, f'clamp(150) expected 100, got {clamp(150)!r}'\n"
            "assert clamp(7, low=5, high=10) == 7, 'clamp(7, low=5, high=10) failed'\n"
            "assert clamp(3, 5, 10) == 5, 'clamp(3, 5, 10) expected 5'\n"
        ),
    ),
    Exercise(
        id="func_apply_discount",
        topic="functions",
        title="Composable Price Calculator",
        difficulty="intermediate",
        function_name="final_price",
        prompt=(
            "Write `final_price(price, discount_pct=0.0, tax_pct=0.0)` that applies the percentage "
            "discount first, then applies the tax percentage on the discounted price, and returns the "
            "result rounded to 2 decimal places."
        ),
        starter_code=(
            "def final_price(\n"
            "    price: float, discount_pct: float = 0.0, tax_pct: float = 0.0\n"
            ") -> float:\n"
            '    """Apply discount_pct then tax_pct and round to 2 decimals."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Percentage discount: `discounted = price * (1 - discount_pct / 100)`.\n"
            "2. Tax applies after discount: `total = discounted * (1 + tax_pct / 100)`.\n"
            "3. Return `round(total, 2)`."
        ),
        tests_code=(
            "_r = final_price(100, discount_pct=20, tax_pct=10)\n"
            "assert _r == 88.0, f'final_price(100, 20, 10) expected 88.0, got {_r!r}'\n"
            "_r = final_price(50)\n"
            "assert _r == 50.0, f'final_price(50) expected 50.0, got {_r!r}'\n"
            "_r = final_price(49.99, discount_pct=15, tax_pct=8.25)\n"
            "assert _r == 46.0, f'final_price(49.99, 15, 8.25) expected 46.0, got {_r!r}'\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 6. recursion
    # ------------------------------------------------------------------
    Exercise(
        id="rec_factorial",
        topic="recursion",
        title="Recursive Factorial",
        difficulty="intermediate",
        function_name="factorial",
        prompt=(
            "Write a recursive function `factorial(n)` that returns `n!` for non-negative integers `n` "
            "(where `factorial(0) == 1`). Raise `ValueError` if `n < 0`."
        ),
        starter_code=(
            "def factorial(n: int) -> int:\n"
            '    """Compute n! recursively; raise ValueError for n < 0."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Every recursive function needs a base case (`n <= 1` returns `1`) so it stops.\n"
            "2. Every recursive step must move closer to the base case (`factorial(n - 1)`).\n"
            "3. Validate invalid inputs (`n < 0`) before the recursive call to prevent infinite recursion."
        ),
        tests_code=(
            "assert factorial(0) == 1, f'factorial(0) expected 1, got {factorial(0)!r}'\n"
            "assert factorial(1) == 1, f'factorial(1) expected 1, got {factorial(1)!r}'\n"
            "assert factorial(5) == 120, f'factorial(5) expected 120, got {factorial(5)!r}'\n"
            "try:\n"
            "    factorial(-1)\n"
            "    raise AssertionError('factorial(-1) should raise ValueError')\n"
            "except ValueError:\n"
            "    pass\n"
        ),
    ),
    Exercise(
        id="rec_flatten_list",
        topic="recursion",
        title="Flatten Nested Lists",
        difficulty="advanced",
        function_name="flatten",
        prompt=(
            "Write a recursive function `flatten(items)` that takes arbitrarily nested lists of integers "
            "(e.g., `[1, [2, [3, 4]], 5]`) and returns a single flat list `[1, 2, 3, 4, 5]`."
        ),
        starter_code=(
            "def flatten(items: list) -> list:\n"
            '    """Recursively flatten arbitrarily nested lists."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Check whether each element is itself a list using `isinstance(item, list)`.\n"
            "2. For nested lists, call `flatten(item)` and combine with `.extend(...)` instead of `.append(...)`.\n"
            "3. Base case: an empty list `[]` returns `[]`."
        ),
        tests_code=(
            "_r = flatten([1, [2, [3, 4]], 5])\n"
            "assert _r == [1, 2, 3, 4, 5], f'flatten nested failed: got {_r!r}'\n"
            "_r = flatten([[], [1], [[2]]])\n"
            "assert _r == [1, 2], f'flatten with empties failed: got {_r!r}'\n"
            "assert flatten([]) == [], 'flatten([]) expected []'\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 7. exceptions
    # ------------------------------------------------------------------
    Exercise(
        id="exc_safe_divide",
        topic="exceptions",
        title="Safe Division Helper",
        difficulty="beginner",
        function_name="safe_divide",
        prompt=(
            "Write `safe_divide(a, b, default=None)` that returns `a / b`. "
            "If `b` is zero (`ZeroDivisionError`) or either argument is not a valid number (`TypeError`), "
            "catch the exception and return `default`."
        ),
        starter_code=(
            "def safe_divide(a, b, default=None):\n"
            '    """Return a / b, or default on ZeroDivisionError or TypeError."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Wrap the risky operation (`a / b`) inside `try:`.\n"
            "2. Catch specific exceptions `except (ZeroDivisionError, TypeError):` rather than bare `except:`.\n"
            "3. Return `default` inside the `except` block."
        ),
        tests_code=(
            "assert safe_divide(10, 2) == 5.0, f'safe_divide(10, 2) expected 5.0, got {safe_divide(10, 2)!r}'\n"
            "assert safe_divide(10, 0) is None, 'safe_divide(10, 0) expected None'\n"
            "assert safe_divide(10, 0, default=0.0) == 0.0, 'safe_divide(10, 0, 0.0) expected 0.0'\n"
            "assert safe_divide('10', 2, default=-1) == -1, 'safe_divide(\"10\", 2, -1) expected -1'\n"
        ),
    ),
    Exercise(
        id="exc_parse_positive_ints",
        topic="exceptions",
        title="Parse Positive Integers",
        difficulty="intermediate",
        function_name="parse_positive_ints",
        prompt=(
            "Write `parse_positive_ints(raw_items)` that takes a list of strings, parses valid integers, "
            "keeps only integers `> 0`, and skips non-integer strings (catching `ValueError`) without crashing."
        ),
        starter_code=(
            "def parse_positive_ints(raw_items: list[str]) -> list[int]:\n"
            '    """Parse valid integer strings > 0, skipping invalid entries."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. `int('abc')` raises `ValueError`; wrap `int(item)` in `try / except ValueError` inside the loop.\n"
            "2. Check `num > 0` after parsing so negative numbers and `0` are excluded.\n"
            "3. Only put the parsing/appending logic inside `try` for each item so one bad item does not stop the loop."
        ),
        tests_code=(
            "_r = parse_positive_ints(['10', '-3', 'abc', '0', '42', '3.14'])\n"
            "assert _r == [10, 42], f'parse_positive_ints mismatch: got {_r!r}'\n"
            "assert parse_positive_ints([]) == [], 'Empty input should return []'\n"
        ),
    ),
    # ------------------------------------------------------------------
    # 8. comprehensions
    # ------------------------------------------------------------------
    Exercise(
        id="comp_even_squares",
        topic="comprehensions",
        title="Even Squares Comprehension",
        difficulty="beginner",
        function_name="even_squares",
        prompt=(
            "Write `even_squares(numbers)` returning a list of squares (`n ** 2`) for every even integer "
            "in `numbers`, preserving order."
        ),
        starter_code=(
            "def even_squares(numbers: list[int]) -> list[int]:\n"
            '    """Return squares of even integers in numbers."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. List comprehension syntax: `[expr for item in iterable if condition]`.\n"
            "2. Check evenness with `n % 2 == 0`.\n"
            "3. Square each matching number with `n ** 2` (or `n * n`)."
        ),
        tests_code=(
            "_r = even_squares([1, 2, 3, 4, 5, 6])\n"
            "assert _r == [4, 16, 36], f'even_squares([1..6]) expected [4, 16, 36], got {_r!r}'\n"
            "_r = even_squares([-2, 0, 3])\n"
            "assert _r == [4, 0], f'even_squares([-2, 0, 3]) expected [4, 0], got {_r!r}'\n"
        ),
    ),
    Exercise(
        id="comp_invert_lookup",
        topic="comprehensions",
        title="Invert Filtered Dictionary",
        difficulty="intermediate",
        function_name="invert_passing_scores",
        prompt=(
            "Write `invert_passing_scores(scores, min_score=60)` taking a dict `{student_name: score}` "
            "and returning `{score: student_name}` only for students with `score >= min_score`."
        ),
        starter_code=(
            "def invert_passing_scores(\n"
            "    scores: dict[str, int], min_score: int = 60\n"
            ") -> dict[int, str]:\n"
            '    """Invert {name: score} to {score: name} for score >= min_score."""\n'
            "    pass\n"
        ),
        concept_notes=(
            "1. Dict comprehension syntax: `{k_expr: v_expr for k, v in mapping.items() if cond}`.\n"
            "2. Iterating over `scores` without `.items()` only yields keys, not `(key, value)` pairs!\n"
            "3. Swap `name` and `score` in the output mapping while filtering `score >= min_score`."
        ),
        tests_code=(
            "_r = invert_passing_scores({'Alice': 92, 'Bob': 55, 'Cara': 60})\n"
            "assert _r == {92: 'Alice', 60: 'Cara'}, f'invert_passing_scores mismatch: got {_r!r}'\n"
            "_r = invert_passing_scores({'Dan': 70}, min_score=80)\n"
            "assert _r == {}, f'invert_passing_scores above threshold expected {{}}, got {_r!r}'\n"
        ),
    ),
]


def get_builtin_exercises(topic: str | None = None) -> list[Exercise]:
    """Return built-in curated exercises, optionally filtered by topic."""
    if topic is None:
        return list(EXERCISES)
    if topic not in CORE_TOPICS:
        raise ValueError(f"Unknown topic {topic!r}. Expected one of: {', '.join(CORE_TOPICS)}")
    return [ex for ex in EXERCISES if ex.topic == topic]


def get_builtin_exercise(exercise_id: str) -> Exercise | None:
    """Return a single built-in exercise by ID."""
    for ex in EXERCISES:
        if ex.id == exercise_id:
            return ex
    return None
