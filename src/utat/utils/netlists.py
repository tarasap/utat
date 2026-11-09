# Standard Library
from pathlib import Path

# Local Library
from utat.formats.bench import BenchReader
from utat.formats.yosys import YosysReader
from utat.netlist.model import Netlist
from utat.netlist.topology import Topology


def load_netlist(path, module=None):
    if not Path(path).is_file():
        raise ValueError(f'{path}: No such file or directory')

    suffix = Path(path).suffix.lower()

    if suffix not in ('.bench', '.json'):
        raise ValueError(
            f'{path}: unsupported netlist format {suffix!r}; '
            'expected .json or .bench')

    try:
        netlist = (BenchReader.load(path) if suffix == '.bench'
                   else YosysReader.load(path, module))
        Topology(netlist)

    except UnicodeDecodeError:
        raise ValueError(f'{path}: not a text file') from None

    except ValueError as error:
        raise ValueError(f'{path}: {error}') from None

    return netlist


def unfold(netlist):
    topology = Topology(netlist)
    inputs = [net for net in netlist.inputs
              if net not in topology.control_nets or topology.fanout(net)]
    states = [flop.state for flop in netlist.flops]
    data = [flop.data for flop in reversed(netlist.flops)]

    return Netlist(inputs=inputs + states,
                   outputs=list(dict.fromkeys(data + netlist.outputs)),
                   gates=dict(netlist.gates),
                   constants=dict(netlist.constants),
                   cell_of=dict(netlist.cell_of),
                   pins=dict(netlist.pins))
