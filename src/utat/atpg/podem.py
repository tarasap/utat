# Standard Library
from functools import partial
from math import inf
from sys import getrecursionlimit, setrecursionlimit

# Local Library
from utat.atpg.common import (
    ABORTED,
    DEFAULT_BACKTRACKS,
    check_request,
    is_error,
    non_controlling,
    require_combinational,
)
from utat.core.logic import LogicValue
from utat.core.truth import TruthGate
from utat.fault.scoap import net_costs
from utat.netlist import Simulator


def podem(netlist, fault, max_backtracks=DEFAULT_BACKTRACKS):
    return prepare_podem(netlist)(fault, max_backtracks)


def prepare_podem(netlist, topology=None):
    """Reuse simulation and SCOAP data across faults on an unchanged netlist."""
    require_combinational(netlist)
    simulator = Simulator(netlist, topology)
    cc, co, _ = net_costs(simulator.topology)
    return partial(_podem, simulator, cc, co)


def _podem(simulator, cc, co, fault, max_backtracks=DEFAULT_BACKTRACKS):
    netlist = simulator.netlist
    topology = simulator.topology
    check_request(topology, fault, max_backtracks)
    stuck = LogicValue.from_bit(fault.stuck_value)
    faulty_pins = topology.faulty_pins(fault)
    assignment = dict()
    budget = [max_backtracks]

    def unknown(good, bad, net):
        return good[net] is LogicValue.X or bad[net] is LogicValue.X

    def pin(good, bad, gate, position):
        source = gate.inputs[position]

        if position in faulty_pins.get(gate.output, ()):
            return good[source], stuck

        return good[source], bad[source]

    def has_x_path(net, good, bad, seen):
        if net in netlist.outputs:
            return True

        for gate in topology.fanout(net):
            if gate is None or gate.output in seen:
                continue

            seen.add(gate.output)

            if unknown(good, bad, gate.output) and has_x_path(
                    gate.output, good, bad, seen):
                return True

        return False

    def d_frontier(good, bad):
        return [gate for net, gate in netlist.gates.items()
                if unknown(good, bad, net)
                and any(is_error(*pin(good, bad, gate, position))
                        for position in range(len(gate.inputs)))
                and has_x_path(net, good, bad, set())]

    def cube_objective(gate, choices):
        def cost(term):
            i, bit = term
            return cc[gate.inputs[i]][bit]

        cube = min(choices, key=lambda c: sum(map(cost, c)), default=())
        if cube:
            i, bit = max(cube, key=cost)
            return gate.inputs[i], LogicValue.from_bit(bit)

    def backtrace(net, value, good, bad):
        while net in netlist.gates:
            gate = netlist.gates[net]
            if isinstance(gate.kind, TruthGate):
                values = good if good[net] is LogicValue.X else bad
                pins = [values[source] for source in gate.inputs]
                objective = cube_objective(gate, gate.kind.choices(pins, value.bit))
                if objective:
                    net, value = objective
                    continue
            value = value.invert() if gate.kind.inverting else value
            candidates = [source for source in gate.inputs
                          if unknown(good, bad, source)]

            select = min if value is gate.kind.controlling else max
            net = select(candidates, key=lambda source: cc[source][value.bit])

        return net, value

    def search():
        if budget[0] <= 0:
            return False

        good = simulator.evaluate(assignment)
        bad = simulator.evaluate(assignment, fault)
        good_outputs = simulator.output_values(good)
        bad_outputs = simulator.output_values(bad)

        if any(is_error(good_outputs[net], bad_outputs[net])
               for net in netlist.outputs):
            return True

        if good[fault.net] is LogicValue.X:
            objective = (fault.net, stuck.invert())

        elif good[fault.net] is stuck:
            return False

        else:
            frontier = d_frontier(good, bad)

            if not frontier:
                return False

            gate = min(frontier, key=lambda g: co.get(g.output, inf))
            objective = None
            if isinstance(gate.kind, TruthGate):
                pairs = [pin(good, bad, gate, i) for i in range(len(gate.inputs))]
                choices = gate.kind.propagation(pairs, gate.inputs)
                objective = cube_objective(gate, (a + b for a, b in choices))
            if objective is None:
                value = non_controlling(gate.kind)
                source = max((net for net in gate.inputs if unknown(good, bad, net)),
                             key=lambda net: cc[net][value.bit])
                objective = (source, value)

        pi, value = backtrace(*objective, good, bad)

        for candidate in (value, value.invert()):
            assignment[pi] = candidate

            if search():
                return True

            budget[0] -= 1

            if budget[0] <= 0:
                break

        del assignment[pi]

        return False

    limit = getrecursionlimit()
    setrecursionlimit(limit + len(netlist.gates) + len(netlist.inputs))

    try:
        found = search()

    finally:
        setrecursionlimit(limit)

    if not found:
        return ABORTED if budget[0] <= 0 else None

    return {net: value.bit for net, value in assignment.items()}
