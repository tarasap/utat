# Standard Library
from re import compile

# Local Library
from utat.core.gates import GateType
from utat.netlist.model import Netlist
from utat.netlist.topology import Topology


GATE_NAMES = {
    'AND': GateType.AND,
    'NAND': GateType.NAND,
    'OR': GateType.OR,
    'NOR': GateType.NOR,
    'XOR': GateType.XOR,
    'XNOR': GateType.XNOR,
    'NOT': GateType.NOT,
    'BUF': GateType.BUF,
    'BUFF': GateType.BUF,
}

CALL = compile(r'([^()\s]+)\s*\((.*)\)')
CONSTANT_NAMES = {'gnd': 0, 'vdd': 1}


def split_nets(arguments):
    return [net.strip() for net in arguments.split(',') if net.strip()]


def flop_line(flop):
    pins = [flop.data]

    if flop.clock is not None:
        pins.append(flop.clock)

    if flop.reset is not None:
        if flop.clock is None:
            raise ValueError(f'flop {flop.state!r} has a reset but no clock')

        pins.append(flop.reset)

    return f'{flop.state} = DFF({", ".join(pins)})'


def gate_line(net, gate):
    kind = 'BUFF' if gate.kind is GateType.BUF else gate.kind.name

    return f'{net} = {kind}({", ".join(gate.inputs)})'


class BenchWriter:

    @staticmethod
    def to_bench(netlist, name=None):
        lines = [f'# {name}'] if name else list()
        lines += [f'# {len(netlist.inputs)} inputs',
                  f'# {len(netlist.outputs)} outputs']

        if netlist.flops:
            lines.append(f'# {len(netlist.flops)} D-type flipflops')

        lines += [f'# {len(netlist.gates)} gates', '']
        lines += [f'INPUT({net})' for net in netlist.inputs] + ['']
        lines += [f'OUTPUT({net})' for net in netlist.outputs] + ['']

        if netlist.constants:
            for net, value in netlist.constants.items():
                if value not in (0, 1):
                    raise ValueError(f'constant {net!r}: expected 0 or 1')

                kind = 'vdd' if value else 'gnd'
                lines.append(f'{net} = {kind}')

            lines.append('')

        if netlist.flops:
            lines += [flop_line(flop) for flop in netlist.flops] + ['']

        lines += [gate_line(net, netlist.gates[net])
                  for net in Topology(netlist).order]

        return '\n'.join(lines) + '\n'

    @staticmethod
    def save(netlist, path, name=None):
        with open(path, 'w') as bench_file:
            bench_file.write(BenchWriter.to_bench(netlist, name))


class BenchReader:

    @classmethod
    def parse(cls, text):
        netlist = Netlist()

        for number, raw_line in enumerate(text.splitlines(), 1):
            line = raw_line.split('#', 1)[0].strip()

            if not line:
                continue

            try:
                if '=' in line:
                    cls.assignment(netlist, line)

                else:
                    cls.statement(netlist, line)

            except ValueError as error:
                raise ValueError(f'line {number}: {error}') from None

        return netlist

    @classmethod
    def assignment(cls, netlist, line):
        output, expression = (part.strip() for part in line.split('=', 1))
        if expression in CONSTANT_NAMES:
            if not output or len(output.split()) != 1:
                raise ValueError('expected a constant net name')

            netlist.require_undriven(output)
            netlist.constants[output] = CONSTANT_NAMES[expression]

            return

        match = CALL.fullmatch(expression)

        if match is None:
            raise ValueError(f'expected NAME(args), got {expression!r}')

        kind_name = match.group(1).upper()
        arguments = split_nets(match.group(2))

        if kind_name == 'DFF':
            if not 1 <= len(arguments) <= 3:
                raise ValueError('DFF takes a data net and optionally a '
                                 f'clock and a reset, got {arguments}')

            netlist.add_flop(output, *arguments)

            return

        kind = GATE_NAMES.get(kind_name)

        if kind is None:
            raise ValueError(f'unsupported gate {kind_name!r}; expected one '
                             f'of {", ".join(GATE_NAMES)} or DFF')

        if not arguments:
            raise ValueError(f'{kind_name} needs inputs')

        netlist.add_gate(output, kind, *arguments)

    @classmethod
    def statement(cls, netlist, line):
        if line.upper() == 'END':
            return

        match = CALL.fullmatch(line)

        if match is None:
            raise ValueError(f'expected INPUT/OUTPUT, got {line!r}')

        keyword = match.group(1).upper()
        nets = split_nets(match.group(2))

        if keyword not in ('INPUT', 'OUTPUT'):
            raise ValueError(f'unknown statement {keyword!r}')

        if not nets:
            raise ValueError(f'{keyword} needs a net name')

        declared = netlist.inputs if keyword == 'INPUT' else netlist.outputs

        for net in nets:
            if net in declared:
                raise ValueError(f'{keyword} {net!r} is declared twice')

            declared.append(net)

    @classmethod
    def load(cls, path):
        with open(path) as bench_file:
            return cls.parse(bench_file.read())
