from functools import lru_cache
from math import inf

from utat.core.logic import LogicValue


def _implicants(mask, width):
    @lru_cache(None)
    def visit(rows, index):
        if not rows:
            return ()
        if rows == (1 << (1 << (width - index))) - 1:
            return ((),)

        half = 1 << (width - index - 1)
        low, high = rows & ((1 << half) - 1), rows >> half
        common = visit(low & high, index + 1)
        result = list(common)
        for bit, branch in enumerate((low, high)):
            for cube in visit(branch, index + 1):
                if not any(all(term in cube for term in shared) for shared in common):
                    result.append(((index, bit),) + cube)
        return tuple(result)

    result = visit(mask, 0)
    visit.cache_clear()
    return result


class TruthGate:
    controlling = None
    inverting = False

    def __init__(self, name, width, table):
        self.name = name
        self.width = width
        self.ones = sum(bit << row for row, bit in enumerate(table))
        self.rows = (1 << len(table)) - 1
        self.pins = []
        for i in range(width):
            stride = 1 << (width - i - 1)
            high = sum(1 << r for r in range(len(table)) if r & stride)
            self.pins.append((self.rows ^ high, high))
        self.cubes = tuple(_implicants(mask, width)
                           for mask in (self.rows ^ self.ones, self.ones))
        self._sensitivity = None

    def evaluate(self, values):
        rows = self.rows
        for masks, value in zip(self.pins, values):
            if value is not LogicValue.X:
                rows &= masks[value.bit]
        ones = rows & self.ones
        if not ones:
            return LogicValue.ZERO
        return LogicValue.ONE if ones == rows else LogicValue.X

    def choices(self, values, bit):
        for cube in self.cubes[bit]:
            if all(values[i] is LogicValue.X or values[i].bit == b for i, b in cube):
                yield tuple((i, b) for i, b in cube if values[i] is LogicValue.X)

    def propagation(self, pairs, inputs, independent=()):
        good, bad = zip(*pairs)
        for bit in (0, 1):
            for left in self.choices(good, bit):
                required = {inputs[i]: b for i, b in left}
                for right in self.choices(bad, 1 - bit):
                    if all(inputs[i] in independent or required.get(inputs[i], b) == b
                           for i, b in right):
                        yield left, right

    def sensitivity(self):
        if self._sensitivity is None:
            self._sensitivity = []
            for i, (low, _) in enumerate(self.pins):
                stride = 1 << (self.width - i - 1)
                a, b = self.ones & low, (self.ones >> stride) & low
                cubes = []
                for mask in (a & ~b, b & ~a):
                    cubes.extend(_implicants(mask | (mask << stride), self.width))
                self._sensitivity.append(cubes)
        return self._sensitivity


def cube_cost(cubes, costs):
    return min((sum(costs[i][b] for i, b in cube) for cube in cubes), default=inf)
