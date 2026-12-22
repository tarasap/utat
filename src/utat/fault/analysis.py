# Local Library
from utat.core.gates import GateType
from utat.fault.model import Fault, StuckAt
from utat.fault.scoap import fault_parameters
from utat.netlist.topology import Topology


class FaultList:
    def __init__(self, netlist, topology=None):
        self.netlist = netlist
        self.topology = topology or Topology(netlist)

    def sites(self, net):
        if net in self.netlist.observation_buffers:
            return []

        sinks = self.topology.sinks(net)

        if len(sinks) < 2:
            return [None]

        return [None, *sinks]

    def pin_fault(self, gate, position, fault_type):
        source = gate.inputs[position]

        if len(self.topology.sinks(source)) > 1:
            return Fault(source, fault_type,
                         self.topology.branch_name(gate, position))

        return Fault(source, fault_type)

    def all_faults(self):
        control_nets = self.topology.control_nets

        return [Fault(net, fault_type, site)
                for net in self.topology.nets
                if net not in control_nets
                for fault_type in StuckAt
                for site in self.sites(net)]

    def scoap(self):
        """Map each stuck-at fault to its site's CC0, CC1 and CO costs."""
        return fault_parameters(self)

    def collapse_faults(self):
        parent = dict()
        all_faults = self.all_faults()
        eligible = set(all_faults)

        def find(fault):
            parent.setdefault(fault, fault)

            while parent[fault] != fault:
                parent[fault] = parent[parent[fault]]
                fault = parent[fault]

            return fault

        def merge(input_fault, output_fault):
            if input_fault in eligible and output_fault in eligible:
                parent[find(input_fault)] = find(output_fault)

        for gate in self.netlist.gates.values():
            if gate.output in self.netlist.observation_buffers:
                continue

            if gate.output in self.netlist.equivalences:
                for group in self.netlist.equivalences[gate.output]:
                    members = []
                    for position, stuck in group:
                        if position is None:
                            members.append(Fault(gate.output, StuckAt(stuck)))
                        elif gate.inputs[position] not in self.netlist.constants:
                            members.append(self.pin_fault(gate, position, StuckAt(stuck)))
                    for member in members[1:]:
                        merge(members[0], member)
                continue

            for position, source in enumerate(gate.inputs):
                if source in self.netlist.constants:
                    continue

                if gate.kind.controlling is not None:
                    merge(self.pin_fault(
                              gate, position,
                              StuckAt(gate.kind.controlling.bit)),
                          Fault(gate.output,
                                StuckAt(gate.kind.controlled_value.bit)))

                elif gate.kind in (GateType.NOT, GateType.BUF):
                    for fault_type in StuckAt:
                        merge(self.pin_fault(gate, position, fault_type),
                              Fault(gate.output, StuckAt(
                                  fault_type.value
                                  ^ (gate.kind is GateType.NOT))))

        chosen = {find(fault): fault for fault in all_faults}

        return [fault for fault in all_faults if chosen[find(fault)] == fault]
