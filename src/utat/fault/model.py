# Standard Library
from dataclasses import dataclass
from enum import IntEnum


class StuckAt(IntEnum):
    ST0 = 0
    ST1 = 1


@dataclass(frozen=True, order=True)
class Fault:
    net: str
    fault_type: StuckAt
    branch: str = None

    @property
    def stuck_value(self):
        return self.fault_type.value

    @property
    def site(self):
        return self.net if self.branch is None else self.branch

    def __str__(self):
        site = self.net

        if self.branch is not None:
            site = f'{self.net}->{self.branch}'

        return f'{site}/{self.stuck_value}'
