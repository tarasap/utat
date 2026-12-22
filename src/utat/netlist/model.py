# Standard Library
from collections import namedtuple
from dataclasses import dataclass, field

# Local Library
from utat.core.gates import UNARY, Gate


Flop = namedtuple('Flop', 'state data clock reset kind')


@dataclass
class Netlist:
    inputs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)
    gates: dict = field(default_factory=dict)
    constants: dict = field(default_factory=dict)
    cell_of: dict = field(default_factory=dict)
    pins: dict = field(default_factory=dict)
    flops: list = field(default_factory=list)
    equivalences: dict = field(default_factory=dict)
    observation_buffers: set = field(default_factory=set)

    def require_undriven(self, net):
        if (net in self.constants or net in self.gates
                or any(flop.state == net for flop in self.flops)):
            raise ValueError(f'net {net!r} has more than one driver')

    def add_gate(self, output, kind, *inputs, cell=None, pins=None):
        self.require_undriven(output)

        if kind in UNARY and len(inputs) != 1:
            raise ValueError(f'{kind.name} {output!r} takes exactly one '
                             f'input, got {len(inputs)}')

        if pins is None:
            pins = [f'in[{index}]' for index in range(len(inputs))]

        self.gates[output] = Gate(output, kind, tuple(inputs))
        self.cell_of[output] = output if cell is None else cell
        self.pins[output] = tuple(pins)

    def add_flop(self, state, data, clock=None, reset=None, kind=None, *,
                 cell=None, data_pin='D_pin'):
        self.require_undriven(state)
        self.flops.append(Flop(state, data, clock, reset, kind))
        self.cell_of[state] = state if cell is None else cell
        self.pins[state] = (data_pin,)
