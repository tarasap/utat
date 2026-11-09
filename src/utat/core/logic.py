# Standard Library
from enum import Enum


class LogicValue(Enum):
    ZERO = 0
    ONE = 1
    X = 2

    __hash__ = object.__hash__

    def __str__(self):
        return self.name

    @classmethod
    def from_bit(cls, bit):
        return cls.ONE if bit else cls.ZERO

    @classmethod
    def coerce(cls, value):
        if isinstance(value, cls):
            return value

        return cls.X if value is None else cls.from_bit(value)

    @property
    def bit(self):
        return None if self is LogicValue.X else self.value

    def invert(self):
        return LOGIC_INVERSE[self]


LOGIC_INVERSE = {
    LogicValue.ZERO: LogicValue.ONE,
    LogicValue.ONE: LogicValue.ZERO,
    LogicValue.X: LogicValue.X,
}
