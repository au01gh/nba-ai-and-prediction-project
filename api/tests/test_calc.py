"""Checks the calculator tool. Run from api/ with: python -m tests.test_calc"""

from tools.calc import calculate

assert calculate("50 - 14")["result"] == 36
assert calculate("(23 - 14 + 13 - 6) / 2")["result"] == 8
assert calculate("-2.5 * 4 + 1")["result"] == -9
assert calculate("10 / 3")["result"] == 3.3333

# Anything but plain arithmetic is refused, as are errors and huge inputs.
for bad in ("__import__('os')", "2 ** 1000", "x + 1", "1 / 0", "1 +", "9" * 201, "'a' * 3"):
    try:
        calculate(bad)
        raise AssertionError(bad)
    except ValueError:
        pass
print("ok")
