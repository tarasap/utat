# Standard Library
from collections import Counter
from re import sub

# Local Library
from utat.core.gates import GateType
from utat.netlist.topology import Topology

LOW = "1'b0"
HIGH = "1'b1"
MODULES = {
    GateType.AND: 'and_n',
    GateType.OR: 'or_n',
    GateType.NAND: 'nand_n',
    GateType.NOR: 'nor_n',
    GateType.XOR: 'xor_n',
    GateType.XNOR: 'xnor_n',
    GateType.NOT: 'notg',
    GateType.BUF: 'bufg',
}


def identifier(net):
    return sub(r'\W', '_', net.replace('[', '_').replace(']', ''))


class LegacyWriter:

    @staticmethod
    def to_verilog(netlist, name):
        topology = Topology(netlist)
        lines = list()
        counters = Counter()
        wires = list()
        branch = dict()
        wire_of = dict()
        uses = Counter()

        def new_wire(prefix=f'{name}_wire'):
            counters[prefix] += 1
            wire = f'{prefix}_{counters[prefix]}'
            wires.append(wire)

            return wire

        def instance(kind):
            counters[kind] += 1

            return f'{kind}_{counters[kind]}'

        for gate in netlist.gates.values():
            uses.update(gate.inputs)

        for flop in netlist.flops:
            uses[flop.data] += 1

        uses.update(netlist.outputs)
        ports = ['global_reset'] if netlist.flops else list()

        if netlist.constants:
            ports.append('VDD')

        ports += [identifier(net) for net in netlist.inputs]
        ports += [identifier(net) for net in netlist.outputs]

        if netlist.flops:
            ports += ['si', 'so', 'NbarT']

        outputs = {identifier(net) for net in netlist.outputs} | {'so'}
        header = [f'module {name}_net(' + ',\n'.join(ports) + ');']
        header += [f'  input  {port};' for port in ports
                   if port not in outputs]
        header += ['']
        header += [f'  output {port};' for port in ports if port in outputs]
        pads = list()

        for net in netlist.inputs:
            padded = f'{identifier(net)}_net_0'
            wires.append(padded)
            wire_of[net] = new_wire()
            pads.append((identifier(net), padded))
            lines.append(f'bufg #(0, 0) {instance("BUF")} '
                         f'({wire_of[net]}, {padded});')

        if netlist.constants:
            wires.append('VDD_net_0')
            pads.append(('VDD', 'VDD_net_0'))
            wire_of['1'] = new_wire()
            lines.append(f'bufg #(0, 0) {instance("BUF")} '
                         f'({wire_of["1"]}, VDD_net_0);')

            if '0' in netlist.constants:
                wire_of['0'] = new_wire()
                lines.append(f'notg #(0, 0) {instance("NOT")} '
                             f'({wire_of["0"]}, {wire_of["1"]});')

        for net in topology.order:
            wire_of[net] = new_wire()

        for flop in netlist.flops:
            wire_of[flop.state] = new_wire()

        for net in netlist.outputs:
            if uses[net] == 1 and net in wire_of:
                wires.remove(wire_of[net])
                wire_of[net] = f'{identifier(net)}_net_0'
                wires.append(wire_of[net])

        def source(net):
            if uses[net] < 2:
                return wire_of[net]

            if net not in branch:
                branches = [f'{wire_of[net]}_{index}'
                            for index in range(uses[net])]
                wires.extend(branches)
                lines.append(f'fanout_n #({uses[net]}, 0, 0) '
                             f'{instance("FANOUT")} ({wire_of[net]}, '
                             f'{{{", ".join(branches)}}});')
                branch[net] = iter(branches)

            return next(branch[net])

        for net in topology.order:
            gate = netlist.gates[net]
            inputs = [source(pin) for pin in gate.inputs]
            module = MODULES[gate.kind]

            if len(inputs) == 1 and gate.kind in (
                    GateType.AND, GateType.OR, GateType.XOR):
                module = 'bufg'

            elif len(inputs) == 1 and gate.kind in (
                    GateType.NAND, GateType.NOR, GateType.XNOR):
                module = 'notg'

            if module in ('bufg', 'notg'):
                lines.append(f'{module} #(0, 0) '
                             f'{instance(module[:3].upper())} '
                             f'({wire_of[net]}, {inputs[0]});')

            else:
                lines.append(f'{module} #({len(inputs)}, 0, 0) '
                             f'{instance(gate.kind.name)} '
                             f'({wire_of[net]}, {{{", ".join(inputs)}}});')

        scan_in = 'si'

        for flop in netlist.flops:
            reset = wire_of.get(flop.reset, LOW)
            preset = reset if flop.kind and 'PP1' in flop.kind else LOW
            clear = reset if preset == LOW else LOW
            clock = wire_of.get(flop.clock, LOW)
            lines.append(f'dff {instance("DFF")}  ({wire_of[flop.state]}, '
                         f'{source(flop.data)}, {clock}, {clear}, {preset}, '
                         f'{HIGH}, NbarT, {scan_in}, global_reset);')
            scan_in = wire_of[flop.state]

        if netlist.flops:
            lines.append(f'bufg #(0, 0) {instance("BUF")} (so, {scan_in});')

        pad_outputs = [(source(net), identifier(net))
                       for net in netlist.outputs]
        pad_ports = ', '.join(port for port, _ in pads)
        pad_wires = ', '.join(padded for _, padded in pads)
        pad_lines = [
            f'pin #({len(pads)}) pin_0 ({{{pad_ports}}}, {{{pad_wires}}});',
            f'pout #({len(pad_outputs)}) pout_0 '
            f'({{{", ".join(wire for wire, _ in pad_outputs)}}}, '
            f'{{{", ".join(port for _, port in pad_outputs)}}});',
        ]
        body = header + ['', 'wire', ',\n'.join(wires) + ';', '']
        body += pad_lines + lines + ['', 'endmodule']

        return (f'\n//Verilog file of module {name}\n\n\n'
                '`timescale 1 ns / 1ns\n\n' + '\n'.join(body) + '\n')

    @staticmethod
    def save(netlist, path, name):
        with open(path, 'w') as verilog_file:
            verilog_file.write(LegacyWriter.to_verilog(netlist, name))
