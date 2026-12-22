# Standard Library
from json import dumps, loads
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
SITE_COMMENT = '# utat-site '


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
    if not isinstance(gate.kind, GateType):
        raise ValueError(f'BENCH cannot represent complex cell {gate.kind.name}')
    kind = 'BUFF' if gate.kind is GateType.BUF else gate.kind.name

    return f'{net} = {kind}({", ".join(gate.inputs)})'


def site_lines(netlist, output, statement, flop=None):
    cell = netlist.cell_of[output]
    pins = netlist.pins[output]
    defaults = ('D_pin',) if flop else tuple(f'in[{i}]' for i in range(len(pins)))
    kind = flop.kind if flop else None
    observation = output in netlist.observation_buffers
    if cell != output or pins != defaults or kind or observation:
        site = dict(net=output, cell=cell, pins=pins)
        if kind:
            site['flop'] = kind
        if observation:
            site['observation'] = True
        yield SITE_COMMENT + dumps(site, separators=(',', ':'))
    yield statement


def restore_site(netlist, site, output):
    if not isinstance(site, dict) or site.get('net') != output or output not in netlist.pins:
        raise ValueError('site comment does not match assignment')
    cell, pins = site.get('cell'), site.get('pins')
    if (not isinstance(cell, str) or not cell or not isinstance(pins, list)
            or len(pins) != len(netlist.pins[output])
            or not all(isinstance(pin, str) and pin for pin in pins)):
        raise ValueError('invalid site cell or pins')
    if 'flop' in site:
        if (not netlist.flops or netlist.flops[-1].state != output
                or not isinstance(site['flop'], str)):
            raise ValueError('invalid flip-flop site')
        netlist.flops[-1] = netlist.flops[-1]._replace(kind=site['flop'])
    if site.get('observation'):
        gate = netlist.gates.get(output)
        if not gate or gate.kind is not GateType.BUF or output not in netlist.outputs:
            raise ValueError('observation site requires a BUFF output')
        netlist.observation_buffers.add(output)
    netlist.cell_of[output] = cell
    netlist.pins[output] = tuple(pins)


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

        for flop in netlist.flops:
            lines.extend(site_lines(netlist, flop.state, flop_line(flop), flop))
        if netlist.flops:
            lines.append('')

        for net in Topology(netlist).order:
            lines.extend(site_lines(netlist, net, gate_line(net, netlist.gates[net])))

        return '\n'.join(lines) + '\n'

    @staticmethod
    def save(netlist, path, name=None):
        with open(path, 'w') as bench_file:
            bench_file.write(BenchWriter.to_bench(netlist, name))


class BenchReader:

    @classmethod
    def parse(cls, text):
        netlist = Netlist()
        site = None

        for number, raw_line in enumerate(text.splitlines(), 1):
            if raw_line.startswith(SITE_COMMENT):
                if site is not None:
                    raise ValueError(f'line {number}: duplicate site comment')
                site = raw_line[len(SITE_COMMENT):]
                continue
            line = raw_line.split('#', 1)[0].strip()

            if not line:
                continue

            try:
                if '=' in line:
                    cls.assignment(netlist, line)
                    if site is not None:
                        restore_site(netlist, loads(site), line.split('=', 1)[0].strip())
                        site = None

                else:
                    cls.statement(netlist, line)

            except ValueError as error:
                raise ValueError(f'line {number}: {error}') from None

        if site is not None:
            raise ValueError('site comment without assignment')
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
