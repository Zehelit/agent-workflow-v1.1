import sys
from importlib import import_module

role = sys.argv[1]
module, function = {"worker-1":("validation","count_positive"),
                    "worker-2":("pricing","sum_positive_squares")}[role]
values = [[], [-2, 0, 4, 7], [-5, -1, 0], [3, 3], [1, 0, -1, 2]]
expected = [0,2,0,2,2] if role == "worker-1" else [0,65,0,18,5]
assert [getattr(import_module(module),function)(row) for row in values] == expected
print("5/5")

