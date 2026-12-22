# Local Library
from utat.core.logic import LogicValue
from utat.netlist.topology import Topology


class Simulator:
    def __init__(self, netlist, topology=None):
        self.netlist = netlist
        self.topology = topology or Topology(netlist)
        self.gates = [netlist.gates[output] for output in self.topology.order]
        self.constant_values = {net: LogicValue.from_bit(value)
                                for net, value in netlist.constants.items()}

    def evaluate(self, assignment, fault=None):
        values = {net: LogicValue.coerce(assignment.get(net))
                  for net in self.netlist.inputs}
        values.update(self.constant_values)
        forced = dict()
        stuck_pins = dict()
        stuck = None

        if fault is not None:
            if fault.net in self.netlist.observation_buffers:
                raise ValueError(f'fault {fault}: observation buffer is not a fault site')

            stuck = LogicValue.from_bit(fault.stuck_value)

            if fault.is_output_branch:
                self.topology.check_output_branch(fault.net)
            elif fault.branch is not None:
                stuck_pins = self.topology.faulty_pins(fault)

            elif fault.net in self.netlist.gates:
                forced[fault.net] = stuck

            elif fault.net in values:
                values[fault.net] = stuck

        for gate in self.gates:
            output = gate.output

            if output in forced:
                values[output] = forced[output]

            elif output in stuck_pins:
                values[output] = gate.kind.evaluate([
                    stuck if position in stuck_pins[output]
                    else values[source]
                    for position, source in enumerate(gate.inputs)])

            else:
                values[output] = gate.kind.evaluate(
                    [values[source] for source in gate.inputs])

        if fault is not None and fault.is_output_branch:
            values[fault.net] = stuck

        return values

    def output_values(self, values):
        return {net: values[net] for net in self.netlist.outputs}
