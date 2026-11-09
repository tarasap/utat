# Standard Library
from collections import namedtuple
from enum import Enum

# Local Library
from utat.core.logic import LogicValue


class GateType(Enum):
    BUF = 'BUF'
    NOT = 'NOT'
    AND = 'AND'
    NAND = 'NAND'
    OR = 'OR'
    NOR = 'NOR'
    XOR = 'XOR'
    XNOR = 'XNOR'

    __hash__ = object.__hash__

    def __str__(self):
        return self.name

    @property
    def inverting(self):
        return self in INVERTING

    @property
    def controlling(self):
        return CONTROLLING.get(self, (None, None))[0]

    @property
    def controlled_value(self):
        return CONTROLLING.get(self, (None, None))[1]

    def evaluate(self, values):
        if self in CONTROLLING:
            controlling, result = CONTROLLING[self]

            if controlling in values:
                return result

            return LogicValue.X if LogicValue.X in values else result.invert()

        if LogicValue.X in values:
            return LogicValue.X

        if self in UNARY:
            result = values[0]

        else:
            result = LogicValue.from_bit(
                sum(value is LogicValue.ONE for value in values) % 2)

        return result.invert() if self.inverting else result


UNARY = frozenset({GateType.BUF, GateType.NOT})
INVERTING = frozenset(
    {GateType.NAND, GateType.NOR, GateType.NOT, GateType.XNOR})
CONTROLLING = {
    GateType.AND: (LogicValue.ZERO, LogicValue.ZERO),
    GateType.NAND: (LogicValue.ZERO, LogicValue.ONE),
    GateType.OR: (LogicValue.ONE, LogicValue.ONE),
    GateType.NOR: (LogicValue.ONE, LogicValue.ZERO),
}


Gate = namedtuple('Gate', 'output kind inputs')
CellPinout = namedtuple('CellPinout', 'gate_type inputs output branches')

CELLS = {
    'BUF': CellPinout(GateType.BUF, ('A',), 'Y', ('A_pin',)),
    'NOT': CellPinout(GateType.NOT, ('A',), 'Y', ('A_pin',)),
    'NAND': CellPinout(GateType.NAND, ('A', 'B'), 'Y', ('A_pin', 'B_pin')),
    'NOR': CellPinout(GateType.NOR, ('A', 'B'), 'Y', ('A_pin', 'B_pin')),
}
