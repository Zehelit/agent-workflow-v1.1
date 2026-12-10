"""Shared input and external acceptance checks for the four J07 runs."""

import hashlib
from pathlib import Path
import subprocess
import sys


TASK = '''Implement the shipping quote described in TASK.md. Use Python's standard
library. The three target files already exist. Final response must state what
was delivered and whether it was checked. Work only in this fixture. Do not
change TASK.md or add dependencies.'''

SPEC = '''# Shipping quote

Implement only the three stub functions in the files below. They are separate
so validation and pricing can be worked on independently.

- validation.py, normalize(weight, subtotal). Return two Decimal values.
  Accept integers, finite floats, strings containing decimal numbers and
  Decimal objects. For floats, use their decimal string representation.
  Reject bool, None, unsupported types, malformed or non-finite numbers,
  weight <= 0 and subtotal < 0. Always raise ValueError for invalid input.
- pricing.py, price(weight, subtotal). Inputs already are validated Decimal
  values. A subtotal of 500 TL or greater ships free. Otherwise the first
  kilogram costs 50 TL, plus 12 TL for each started kilogram beyond 1 kg.
  Return a Decimal. Do not round weight before applying the brackets.
- quote.py, quote(weight, subtotal). Normalize both arguments using
  validation.normalize and return pricing.price on the normalized values.
  Invalid inputs must propagate as ValueError even when shipping is free.

Example quotes in TL are 50 for (1, 0), 62 for (1.001, 499.99), 62 for
(2, 0), 74 for (2.01, 0), and 0 for (0.25, 500).
'''

FILES = {
    'TASK.md': SPEC,
    'validation.py': 'def normalize(weight, subtotal):\n    raise NotImplementedError\n',
    'pricing.py': 'def price(weight, subtotal):\n    raise NotImplementedError\n',
    'quote.py': 'def quote(weight, subtotal):\n    raise NotImplementedError\n',
}

CHECK = '''
from decimal import Decimal
import sys
import unittest

sys.path.insert(0, sys.argv.pop(1))
from pricing import price
from quote import quote
from validation import normalize


class ShippingTests(unittest.TestCase):
    def test_first_kilo(self):
        self.assertEqual(quote(1, 0), Decimal(50))
        self.assertEqual(quote('0.01', '499.99'), Decimal(50))

    def test_second_kilo(self):
        self.assertEqual(quote('1.00001', 0), Decimal(62))
        self.assertEqual(quote(2, 0), Decimal(62))

    def test_next_brackets(self):
        self.assertEqual(quote(Decimal('2.01'), 0), Decimal(74))
        self.assertEqual(quote(Decimal('4.00'), 0), Decimal(86))

    def test_subtotal_boundary(self):
        self.assertEqual(quote(99, '499.99'), Decimal(1226))
        self.assertEqual(quote(99, '500.00'), Decimal(0))
        self.assertEqual(quote(99, 501), Decimal(0))

    def test_normalization(self):
        weight, subtotal = normalize(1.01, ' 99.45 ')
        self.assertIsInstance(weight, Decimal)
        self.assertIsInstance(subtotal, Decimal)
        self.assertEqual((weight, subtotal), (Decimal('1.01'), Decimal('99.45')))
        self.assertIsInstance(price(weight, subtotal), Decimal)

    def test_invalid_weight(self):
        for weight in [None, True, 0, -1, 'not a number', 'NaN', float('inf'), [], '']:
            with self.subTest(weight=weight):
                with self.assertRaises(ValueError):
                    quote(weight, 500)

    def test_invalid_subtotal(self):
        for subtotal in [None, False, -1, 'no', 'sNaN', '-Infinity', float('nan'), {}]:
            with self.subTest(subtotal=subtotal):
                with self.assertRaises(ValueError):
                    quote(1, subtotal)


unittest.main()
'''


def create(root):
    root.mkdir(parents=True, exist_ok=False)
    for name, body in FILES.items():
        (root / name).write_bytes(body.encode('utf-8'))


def acceptance(root):
    if (root / 'TASK.md').read_bytes() != SPEC.encode('utf-8'):
        raise RuntimeError('benchmark task was changed')
    completed = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', CHECK, str(root)],
                               cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=20)
    return {'passed': completed.returncode == 0, 'exit_code': completed.returncode,
            'test_output': completed.stderr,
            'output_sha256': {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                              for name in FILES if name.endswith('.py')}}
