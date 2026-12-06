"""Bezpieczne liczenie wzorów z profili (np. "x / 4", "(map - amb_press) / 100").

Dozwolone: liczby, zmienne, + - * / // % **, nawiasy, min/max/abs/round. Żadnego eval() -
profile mogą pochodzić od innych osób, więc nie wolno im wykonywać kodu.
"""
from __future__ import annotations

import ast
import operator

_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.RShift: operator.rshift, ast.LShift: operator.lshift,
}
_UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUN = {"min": min, "max": max, "abs": abs, "round": round}


class Formula:
    def __init__(self, text: str):
        self.text = text.strip() or "x"
        self.tree = ast.parse(self.text, mode="eval").body
        self.names = set()
        self._check(self.tree)

    def _check(self, n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return
        if isinstance(n, ast.Name):
            self.names.add(n.id)
            return
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            self._check(n.left)
            self._check(n.right)
            return
        if isinstance(n, ast.UnaryOp) and type(n.op) in _UN:
            self._check(n.operand)
            return
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and not n.keywords:
            for a in n.args:
                self._check(a)
            return
        raise ValueError(f"Niedozwolony element we wzorze: {self.text!r}")

    def __call__(self, env: dict) -> float:
        return float(self._ev(self.tree, env))

    def _ev(self, n, env):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, ast.BinOp):
            return _BIN[type(n.op)](self._ev(n.left, env), self._ev(n.right, env))
        if isinstance(n, ast.UnaryOp):
            return _UN[type(n.op)](self._ev(n.operand, env))
        return _FUN[n.func.id](*[self._ev(a, env) for a in n.args])
