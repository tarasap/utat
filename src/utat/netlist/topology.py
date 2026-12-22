# Standard Library
from collections import deque

PRIMARY_OUTPUT = 'PO'


class Topology:
    def __init__(self, netlist):
        self.netlist = netlist
        self.cached_order = None
        self.cached_sinks = None
        self.cached_fanout = None
        self.cached_depth = None
        self.validate()

    def validate(self):
        netlist = self.netlist
        states = {flop.state for flop in netlist.flops}
        defined = (set(netlist.inputs) | set(netlist.constants)
                   | set(netlist.gates) | states)

        if not netlist.inputs and not netlist.flops:
            raise ValueError('netlist has no inputs, so no test can be '
                             'applied; declare at least one INPUT')

        if not netlist.outputs and not netlist.flops:
            raise ValueError('netlist has no outputs, so no fault can be '
                             'observed; declare at least one OUTPUT')

        for net in netlist.inputs:
            if net in netlist.gates or net in states or net in netlist.constants:
                raise ValueError(
                    f'net {net!r} is declared as an INPUT but is also driven '
                    'inside the netlist; remove one of the two')

        for output, gate in netlist.gates.items():
            for source in gate.inputs:
                if source not in defined:
                    raise ValueError(
                        f'net {source!r} is used by gate {output!r} but is '
                        'not defined; declare it as an INPUT or add the '
                        'gate that drives it')

        for flop in netlist.flops:
            for net in (flop.data, flop.clock, flop.reset):
                if net is not None and net not in defined:
                    raise ValueError(
                        f'net {net!r} is used by flip-flop {flop.state!r} '
                        'but is not defined; declare it as an INPUT or add '
                        'the gate that drives it')

        for output in netlist.outputs:
            if output not in defined:
                raise ValueError(
                    f'output {output!r} is not driven by anything; add the '
                    'gate that drives it or remove the OUTPUT')

        self.order

    @property
    def nets(self):
        return (self.netlist.inputs + [flop.state for flop in self.netlist.flops]
                + self.order)

    @property
    def control_nets(self):
        flops = self.netlist.flops
        if not flops:
            return set()

        controls = {net for flop in flops for net in (flop.clock, flop.reset)
                    if net is not None}
        return {net for net in controls.union(self.netlist.inputs)
                if not self.sinks(net)}

    @property
    def order(self):
        if self.cached_order is None:
            gates = self.netlist.gates
            visited = set()
            active = set()
            order = list()

            for root in gates:
                if root in visited:
                    continue

                visited.add(root)
                active.add(root)
                stack = [(root, iter(gates[root].inputs))]

                while stack:
                    net, sources = stack[-1]

                    for source in sources:
                        if source in active:
                            path = [entry[0] for entry in stack]
                            loop = path[path.index(source):]

                            raise ValueError(
                                'combinational loop through nets '
                                f'{", ".join(loop)}; break the loop with a '
                                'flip-flop')

                        if source in gates and source not in visited:
                            visited.add(source)
                            active.add(source)
                            stack.append((source, iter(gates[source].inputs)))

                            break

                    else:
                        order.append(net)
                        active.discard(net)
                        stack.pop()

            self.cached_order = order

        return self.cached_order

    @property
    def fanout_map(self):
        if self.cached_fanout is None:
            fanout = dict()

            for gate in self.netlist.gates.values():
                for source in dict.fromkeys(gate.inputs):
                    fanout.setdefault(source, list()).append(gate)

            for output in self.netlist.outputs:
                fanout.setdefault(output, list()).append(None)

            self.cached_fanout = fanout

        return self.cached_fanout

    def fanout(self, net):
        return self.fanout_map.get(net, list())

    @property
    def depth(self):
        if self.cached_depth is None:
            depth = dict.fromkeys(self.netlist.inputs, 0)
            depth.update(dict.fromkeys(self.netlist.constants, 0))

            for net in self.order:
                depth[net] = 1 + max(
                    depth[source]
                    for source in self.netlist.gates[net].inputs)

            self.cached_depth = depth

        return self.cached_depth

    def branch_name(self, gate, position):
        return (f'{self.netlist.cell_of[gate.output]}.'
                f'{self.netlist.pins[gate.output][position]}')

    def check_output_branch(self, net):
        if net not in self.netlist.outputs or len(self.sinks(net)) < 2:
            raise ValueError(f'{net!r} has no separate primary-output branch')

    def faulty_pins(self, fault):
        if fault.branch is None or fault.branch == PRIMARY_OUTPUT:
            return dict()

        pins = dict()

        for gate in self.fanout(fault.net):
            if gate is None:
                continue

            positions = frozenset(
                position for position, source in enumerate(gate.inputs)
                if source == fault.net
                and self.branch_name(gate, position) == fault.branch)

            if positions:
                pins[gate.output] = positions

        return pins

    def affected(self, fault):
        if fault.branch is None:
            seeds = [fault.net]

        else:
            seeds = list(self.faulty_pins(fault))

        reached = set(seeds)
        queue = deque(seeds)

        while queue:
            for gate in self.fanout(queue.popleft()):
                if gate is not None and gate.output not in reached:
                    reached.add(gate.output)
                    queue.append(gate.output)

        return reached

    def sinks(self, net):
        if self.cached_sinks is None:
            self.cached_sinks = dict()

            for gate in self.netlist.gates.values():
                for position, source in enumerate(gate.inputs):
                    self.cached_sinks.setdefault(source, list()).append(
                        self.branch_name(gate, position))

            for flop in self.netlist.flops:
                cell = self.netlist.cell_of.get(flop.state, flop.state)
                pin, = self.netlist.pins.get(flop.state, ('D_pin',))
                self.cached_sinks.setdefault(flop.data, list()).append(f'{cell}.{pin}')

            for output in self.netlist.outputs:
                self.cached_sinks.setdefault(output, list()).append(
                    PRIMARY_OUTPUT)

        return self.cached_sinks.get(net, list())
