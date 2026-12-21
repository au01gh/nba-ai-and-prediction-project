"""Checks the calculator tool. Run from api/ with: python -m tests.test_calc"""

from tools.calc import get_calculation

assert get_calculation("50 - 14")["result"] == 36
assert get_calculation("(23 - 14 + 13 - 6) / 2")["result"] == 8
assert get_calculation("-2.5 * 4 + 1")["result"] == -9
assert get_calculation("10 / 3")["result"] == 3.3333

# Anything but plain arithmetic is refused, as are errors and huge inputs.
for bad in ("__import__('os')", "2 ** 1000", "x + 1", "1 / 0", "1 +", "9" * 201, "'a' * 3"):
    try:
        get_calculation(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok")
