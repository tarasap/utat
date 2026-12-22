# Standard Library
from pathlib import Path

# Local Library
from utat.core.gates import GateType
from utat.formats.bench import BenchReader
from utat.formats.yosys import YosysReader
from utat.library import load_library
from utat.netlist.model import Netlist
from utat.netlist.topology import Topology


def load_netlist(path, module=None, library=None):
    if not Path(path).is_file():
        raise ValueError(f'{path}: No such file or directory')

    suffix = Path(path).suffix.lower()

    if suffix not in ('.bench', '.json'):
        raise ValueError(
            f'{path}: unsupported netlist format {suffix!r}; '
            'expected .json or .bench')

    try:
        if suffix == '.bench':
            if library is not None:
                raise ValueError('library mapping requires Yosys JSON')
            netlist = BenchReader.load(path)
        else:
            adjacent = Path(path).with_name('library.json')
            if library is None and adjacent.is_file() and adjacent != Path(path):
                library = adjacent
            database = load_library(library) if library is not None else None
            netlist = YosysReader.load(path, module, database)
        Topology(netlist)

    except UnicodeDecodeError:
        raise ValueError(f'{path}: not a text file') from None

    except ValueError as error:
        raise ValueError(f'{path}: {error}') from None

    return netlist


def unfold(netlist):
    topology = Topology(netlist)
    controls = topology.control_nets
    inputs = [net for net in netlist.inputs if net not in controls]
    states = [flop.state for flop in netlist.flops]
    result = Netlist(inputs=inputs + states,
                     gates=dict(netlist.gates),
                     equivalences=dict(netlist.equivalences),
                     observation_buffers=set(netlist.observation_buffers),
                     constants=dict(netlist.constants),
                     cell_of=dict(netlist.cell_of),
                     pins=dict(netlist.pins))

    used = set(topology.nets) | set(netlist.constants)
    for flop in reversed(netlist.flops):
        output = flop.data
        if len(topology.sinks(output)) > 1 and output not in netlist.constants:
            output = f'{flop.state}_D'
            while output in used:
                output += '_'
            used.add(output)
            result.add_gate(output, GateType.BUF, flop.data,
                            cell=netlist.cell_of[flop.state],
                            pins=netlist.pins[flop.state])
            result.observation_buffers.add(output)
        result.outputs.append(output)

    result.outputs = list(dict.fromkeys(result.outputs + netlist.outputs))
    return result
