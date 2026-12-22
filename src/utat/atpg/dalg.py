# Standard Library
from heapq import heappop, heappush
from itertools import product

# Local Library
from utat.atpg.common import (
    ABORTED,
    DEFAULT_BACKTRACKS,
    check_request,
    is_error,
    require_combinational,
)
from utat.core.gates import GateType
from utat.core.logic import LogicValue
from utat.core.truth import TruthGate
from utat.netlist import Topology

BINARY = (LogicValue.ZERO, LogicValue.ONE)


def dalg(netlist, fault, max_backtracks=DEFAULT_BACKTRACKS):
    require_combinational(netlist)
    topology = Topology(netlist)
    check_request(topology, fault, max_backtracks)
    stuck = LogicValue.from_bit(fault.stuck_value)
    stem = fault.branch is None
    depth = topology.depth
    faulty_pins = topology.faulty_pins(fault)
    cone = topology.affected(fault)
    budget = [max_backtracks]

    def set_value(values, net, component, value, changed):
        current = values[net][component]

        if current is not LogicValue.X:
            return current is value

        values[net][component] = value
        changed.append(net)

        if net not in cone and values[net][1 - component] is LogicValue.X:
            values[net][1 - component] = value

        return True

    def pin(values, gate, position):
        source = gate.inputs[position]

        if position in faulty_pins.get(gate.output, ()):
            return values[source][0], stuck

        return tuple(values[source])

    def pin_values(values, gate, component):
        stuck_sources = faulty_pins.get(gate.output)

        if stuck_sources and component == 1:
            return [stuck if position in stuck_sources else values[source][1]
                    for position, source in enumerate(gate.inputs)]

        return [values[source][component] for source in gate.inputs]

    def is_site(net, component):
        return stem and component == 1 and net == fault.net

    def error_at_output(values):
        if fault.is_output_branch:
            return is_error(values[fault.net][0], stuck)
        return any(is_error(*values[net]) for net in netlist.outputs)

    def imply(values, changed, initialize=False):
        if not set_value(values, fault.net, 0, stuck.invert(), changed):
            return False

        if stem and not set_value(values, fault.net, 1, stuck, changed):
            return False

        queue = list()
        queued = set()

        def schedule(net):
            for gate in topology.fanout(net):
                if gate is not None and gate.output not in queued:
                    queued.add(gate.output)
                    heappush(queue, (depth[gate.output], gate.output))

        if initialize:
            for gate in netlist.gates.values():
                if isinstance(gate.kind, TruthGate) and gate.kind.ones in (0, gate.kind.rows):
                    queued.add(gate.output)
                    heappush(queue, (depth[gate.output], gate.output))

        for net in changed:
            schedule(net)

        while queue:
            net = heappop(queue)[1]
            queued.discard(net)
            gate = netlist.gates[net]

            for component in (0, 1):
                if is_site(net, component):
                    continue

                computed = gate.kind.evaluate(
                    pin_values(values, gate, component))

                if computed is LogicValue.X:
                    continue

                if values[net][component] is LogicValue.X:
                    if not set_value(values, net, component, computed, []):
                        return False

                    schedule(net)

                elif values[net][component] is not computed:
                    return False

        return True

    def d_frontier(values):
        return [gate for net, gate in netlist.gates.items()
                if LogicValue.X in values[net]
                and any(is_error(*pin(values, gate, position))
                        for position in range(len(gate.inputs)))]

    def j_frontier(values):
        return [(gate, component, values[net][component])
                for net, gate in netlist.gates.items()
                for component in (0, 1)
                if not is_site(net, component)
                and values[net][component] is not LogicValue.X
                and gate.kind.evaluate(
                    pin_values(values, gate, component)) is LogicValue.X]

    def justifications(gate, component, target, values):
        if isinstance(gate.kind, TruthGate):
            pins = pin_values(values, gate, component)
            for cube in gate.kind.choices(pins, target.bit):
                yield [(gate.inputs[i], LogicValue.from_bit(b)) for i, b in cube]
            return

        unknown = [source for position, source in enumerate(gate.inputs)
                   if pin(values, gate, position)[component] is LogicValue.X]

        if gate.kind.controlling is not None:
            if target is gate.kind.controlled_value:
                for source in unknown:
                    yield [(source, gate.kind.controlling)]

            else:
                yield [(source, gate.kind.controlling.invert())
                       for source in unknown]

        elif gate.kind in (GateType.NOT, GateType.BUF):
            yield [(unknown[0],
                    target.invert() if gate.kind is GateType.NOT else target)]

        else:
            known = [value for value in pin_values(values, gate, component)
                     if value is not LogicValue.X]

            for choice in product(BINARY, repeat=len(unknown)):
                if gate.kind.evaluate(known + list(choice)) is target:
                    yield list(zip(unknown, choice))

    def apply(values, assignments):
        values = {net: list(pair) for net, pair in values.items()}
        changed = list()

        if all(set_value(values, net, component, value, changed)
               for net, component, value in assignments):
            return values, changed

        return None, None

    def drive_choices(gate, values):
        pins = [(source, pin(values, gate, position))
                for position, source in enumerate(gate.inputs)]
        if isinstance(gate.kind, TruthGate):
            pairs = [pair for _, pair in pins]
            for cubes in gate.kind.propagation(pairs, gate.inputs, cone):
                yield [(gate.inputs[i], component, LogicValue.from_bit(b))
                       for component, cube in enumerate(cubes) for i, b in cube]
            return

        errors = [pair for _, pair in pins if is_error(*pair)]
        unknown = [(source, pair) for source, pair in pins
                   if LogicValue.X in pair]

        if gate.kind.controlling is not None:
            non_controlling = gate.kind.controlling.invert()
            components = {pair.index(non_controlling) for pair in errors}

            if len(components) != 1:
                return

            component = components.pop()

            yield [(source, component, non_controlling)
                   for source, pair in unknown
                   if pair[component] is LogicValue.X]

        else:
            forced = [(source, pair.index(LogicValue.X),
                       pair[1 - pair.index(LogicValue.X)])
                      for source, pair in unknown
                      if pair.count(LogicValue.X) == 1]
            free = list(dict.fromkeys(
                source for source, pair in unknown
                if pair == (LogicValue.X, LogicValue.X)))

            for choice in product(BINARY, repeat=len(free)):
                yield forced + [(source, component, value)
                                for source, value in zip(free, choice)
                                for component in (0, 1)]

    def attempt(values, changed):
        result = search(values, changed) if values else None

        if result is None:
            budget[0] -= 1

        return result

    def search(values, changed, initialize=False):
        if not imply(values, changed, initialize):
            return None

        if error_at_output(values):
            unjustified = j_frontier(values)

            if not unjustified:
                return values

            gate, component, target = unjustified[0]

            for assignments in justifications(
                    gate, component, target, values):
                result = attempt(*apply(values, [
                    (net, component, value) for net, value in assignments]))

                if result or budget[0] <= 0:
                    return result

            return None

        for gate in d_frontier(values):
            for assignments in drive_choices(gate, values):
                if not assignments:
                    continue

                result = attempt(*apply(values, assignments))

                if result or budget[0] <= 0:
                    return result

        return None

    values = {net: [LogicValue.X, LogicValue.X]
              for net in netlist.inputs + topology.order}
    values.update({net: [LogicValue.from_bit(value)] * 2
                   for net, value in netlist.constants.items()})
    result = search(values, list(netlist.constants), initialize=True)

    if result is None:
        return ABORTED if budget[0] <= 0 else None

    return {net: result[net][0].bit for net in netlist.inputs
            if result[net][0] is not LogicValue.X}
