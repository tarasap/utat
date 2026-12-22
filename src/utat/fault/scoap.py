from math import inf
from typing import NamedTuple

from utat.core.gates import GateType, UNARY


class ScoapParameters(NamedTuple):
    cc0: float
    cc1: float
    co: float


def _gate_costs(kind, inputs):
    """Return output controllabilities and the sensitization cost of each pin."""
    if kind in UNARY:
        zero, one = inputs[0]
        side = [0]
    elif kind.controlling is not None:
        bit = kind.controlling.bit
        controlling = min(pair[bit] for pair in inputs)
        side = [pair[1 - bit] for pair in inputs]
        noncontrolling = sum(side)
        zero, one = ((controlling, noncontrolling) if bit == 0
                     else (noncontrolling, controlling))
    elif kind in (GateType.XOR, GateType.XNOR):
        zero, one = 0, inf
        for low, high in inputs:
            zero, one = (min(zero + low, one + high),
                         min(zero + high, one + low))
        side = [min(pair) for pair in inputs]
    else:
        raise ValueError(f'unsupported SCOAP gate {kind}')

    if kind.inverting:
        zero, one = one, zero
    return (zero + 1, one + 1), side


def net_costs(topology):
    """Return controllability by net and observability by net and branch."""
    netlist = topology.netlist
    if netlist.flops:
        raise ValueError('SCOAP requires a combinational design; call unfold() first')

    cc = dict.fromkeys(netlist.inputs, (1, 1))
    cc.update({net: (inf, 0) if value else (0, inf)
               for net, value in netlist.constants.items()})
    side_costs = {}
    for net in topology.order:
        gate = netlist.gates[net]
        cc[net], side_costs[net] = _gate_costs(
            gate.kind, [cc[source] for source in gate.inputs])

    co = dict.fromkeys(netlist.outputs, 0)
    branch_co = {}
    for net in reversed(topology.order):
        gate = netlist.gates[net]
        side = side_costs[net]

        prefix = [co.get(net, inf) + 1]
        for cost in side:
            prefix.append(prefix[-1] + cost)
        suffix = 0
        for position in reversed(range(len(side))):
            source = gate.inputs[position]
            cost = prefix[position] + suffix
            key = source, topology.branch_name(gate, position)
            branch_co[key] = min(branch_co.get(key, inf), cost)
            co[source] = min(co.get(source, inf), cost)
            suffix += side[position]

    return cc, co, branch_co


def fault_parameters(fault_list):
    cc, co, branch_co = net_costs(fault_list.topology)
    result = {}
    for fault in fault_list.all_faults():
        observation = (co.get(fault.net, inf) if fault.branch is None
                       else branch_co[fault.net, fault.branch])
        result[fault] = ScoapParameters(*cc[fault.net], observation)
    return result
