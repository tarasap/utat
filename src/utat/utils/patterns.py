# Local Library
from utat.atpg.common import require_combinational
from utat.core.logic import LogicValue
from utat.netlist.simulation import Simulator


def bit(value):
    return 'x' if value is LogicValue.X else str(value.value)


def columns(nets):
    return [f'#   [{index:>2}] {net}' for index, net in enumerate(nets)]


def format_patterns(netlist, patterns, *, name=None, algorithm=None, faults=None):
    require_combinational(netlist)
    simulator = Simulator(netlist)
    lines = list()

    if name:
        lines.append(f'# circuit   : {name}')

    if algorithm:
        lines.append(f'# algorithm : {algorithm}')

    lines.append('#')
    lines.append('# inputs (left to right in each data line):')
    lines += columns(netlist.inputs)
    lines.append('# outputs (left to right after "|"):')
    lines += columns(netlist.outputs)
    lines.append('#')
    lines.append('# data: <input bits> | <output bits>')

    for position, pattern in enumerate(patterns):
        assignment = {net: pattern.get(net, 0) for net in netlist.inputs}
        values = simulator.evaluate(assignment)
        inputs = ' '.join(bit(LogicValue.coerce(assignment[net]))
                          for net in netlist.inputs)
        outputs = ' '.join(bit(values[net]) for net in netlist.outputs)
        label = f'  # {faults[position]}' if faults is not None else ''
        lines.append(f'{inputs} | {outputs}{label}')

    return '\n'.join(lines) + '\n'


def write_patterns(netlist, patterns, path, *, name=None, algorithm=None,
                   faults=None):
    report = format_patterns(netlist, patterns, name=name, algorithm=algorithm,
                             faults=faults)
    with open(path, 'w') as vector_file:
        vector_file.write(report)
