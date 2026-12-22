# Standard Library
from json import JSONDecodeError, loads
from re import split

# Local Library
from utat.core.gates import CELLS, GateType
from utat.library import gate_model
from utat.netlist.model import Netlist


def natural_key(name):
    return [int(part) if part.isdigit() else part
            for part in split(r'(\d+)', name)]


def is_top(definition):
    top = definition.get('attributes', dict()).get('top', 0)

    return (int(top, 2) if isinstance(top, str) else int(top)) != 0


def top_module(modules, module):
    if module is not None:
        if module not in modules:
            raise ValueError(f'module {module!r} not found in Yosys JSON')

        return module

    tops = [name for name, definition in modules.items()
            if is_top(definition)]

    if len(tops) == 1:
        return tops[0]

    if len(modules) == 1:
        return next(iter(modules))

    raise ValueError('Yosys JSON must identify one top module; '
                     'pass module=... or synthesize a single top')


def bit_name(name, bits, position, metadata):
    if len(bits) == 1:
        return name

    offset = int(metadata.get('offset', 0))
    index = (offset + len(bits) - position - 1 if metadata.get('upto', 0)
             else offset + position)

    return f'{name}[{index}]'


def port_names(name, port):
    return [bit_name(name, port['bits'], position, port)
            for position in range(len(port['bits']))]


class YosysReader:

    @classmethod
    def parse(cls, text, module=None, library=None):
        try:
            return cls.read_document(loads(text), module, library)

        except JSONDecodeError as error:
            raise ValueError(f'not valid JSON: {error}') from None

        except (AttributeError, IndexError, KeyError, TypeError) as error:
            raise ValueError(
                'not a Yosys JSON netlist; write one with write_json '
                f'(problem: {error!r})') from None

    @classmethod
    def read_document(cls, document, module, library=None):
        modules = document.get('modules')

        if not isinstance(modules, dict) or not modules:
            raise ValueError('Yosys JSON has no modules')

        definition = modules[top_module(modules, module)]
        ports = definition.get('ports', dict())
        cells = definition.get('cells', dict())
        netnames = definition.get('netnames', dict())
        netlist = Netlist()
        input_bits = dict()
        output_bits = dict()
        output_nets = list()

        for port_name, port in ports.items():
            direction = port.get('direction')

            if direction not in ('input', 'output'):
                raise ValueError(
                    f'port {port_name!r}: unsupported direction '
                    f'{direction!r}')

            pairs = list(zip(port['bits'], port_names(port_name, port)))

            if direction == 'input':
                input_bits.update((bit, name) for bit, name in pairs
                                  if isinstance(bit, int))
                netlist.inputs.extend(name for bit, name in pairs
                                      if isinstance(bit, int))

            else:
                for bit, name in pairs:
                    if isinstance(bit, int):
                        output_bits.setdefault(bit, list()).append(name)

                output_nets.extend(pairs)

        bit_names = dict(input_bits)

        for bit, names in output_bits.items():
            bit_names.setdefault(bit, names[0])

        for name, wire in sorted(
                netnames.items(),
                key=lambda item: (item[1].get('hide_name', 0), item[0])):
            bits = wire.get('bits', list())

            for position, bit in enumerate(bits):
                if isinstance(bit, int) and bit not in bit_names:
                    bit_names[bit] = bit_name(name, bits, position, wire)

        def resolve_bit(bit):
            if isinstance(bit, int):
                return bit_names.setdefault(bit, f'net_{bit}')

            if bit in ('0', '1'):
                netlist.constants.setdefault(bit, int(bit))

                return bit

            raise ValueError(f'unsupported Yosys bit value {bit!r}')

        output_aliases = list()

        for bit, name in output_nets:
            if isinstance(bit, int) and bit in input_bits:
                output_name = name

                if name != input_bits[bit]:
                    output_aliases.append((name, input_bits[bit]))

            elif isinstance(bit, int):
                output_name = bit_names[bit]

                if name != output_name:
                    output_aliases.append((name, output_name))

            else:
                output_name = name
                output_aliases.append((name, resolve_bit(bit)))

            netlist.outputs.append(output_name)

        models = {}
        for cell_name, cell in cells.items():
            cell_type = cell.get('type', '').lstrip('\\')
            connections = cell.get('connections', dict())

            if 'DFF' in cell_type.upper() and (library is None or cell_type not in library):
                cls.add_flops(netlist, cell_name, cell_type, connections,
                              resolve_bit)

                continue

            if library is not None:
                if cell_type not in library:
                    raise ValueError(f'cell {cell_name}: {cell_type!r} missing from library')
                if cell_type not in models:
                    models[cell_type] = gate_model(cell_type, library[cell_type])
                pinout, groups = models[cell_type]
                if set(connections) != set(pinout.inputs) | {pinout.output}:
                    raise ValueError(f'cell {cell_name}: pins differ from library')
            elif cell_type in CELLS:
                pinout = CELLS[cell_type]
            else:
                raise ValueError(
                    f'cell {cell_name}: unsupported type {cell_type!r}; '
                    f'map the design to one of {", ".join(CELLS)} or pass --lib')

            def connection(pin):
                values = connections.get(pin)

                if values is None or len(values) != 1:
                    raise ValueError(
                        f'cell {cell_name}: pin {pin!r} must have one bit')

                return resolve_bit(values[0])

            output = connection(pinout.output)
            if library is not None:
                netlist.equivalences[output] = groups
            netlist.add_gate(output, pinout.gate_type,
                             *map(connection, pinout.inputs), cell=cell_name,
                             pins=pinout.branches)

        for name, source in output_aliases:
            netlist.add_gate(name, GateType.BUF, source)

        netlist.flops.sort(key=lambda flop: natural_key(flop.state))

        return netlist

    @staticmethod
    def add_flops(netlist, cell_name, cell_type, connections, resolve_bit):
        data_bits = connections.get('D', list())
        state_bits = connections.get('Q', list())
        clock_bits = connections.get('C', connections.get('CLK', []))
        reset_bits = connections.get('R', connections.get('ARST', []))

        if not data_bits or not state_bits or len(data_bits) != len(
                state_bits):
            raise ValueError(
                f'cell {cell_name}: sequential type {cell_type!r} must '
                'have matching D and Q connections')

        for control in (clock_bits, reset_bits):
            if len(control) not in (0, 1, len(state_bits)):
                raise ValueError(f'cell {cell_name}: invalid DFF control width')

        def pin_bit(bits, index):
            if not bits:
                return None
            return resolve_bit(bits[0 if len(bits) == 1 else index])

        for index, (data_bit, state_bit) in enumerate(
                zip(data_bits, state_bits)):
            if not isinstance(state_bit, int):
                raise ValueError(
                    f'cell {cell_name}: sequential Q connections must be '
                    'wires')

            netlist.add_flop(
                resolve_bit(state_bit), resolve_bit(data_bit),
                pin_bit(clock_bits, index), pin_bit(reset_bits, index),
                cell_type, cell=cell_name,
                data_pin='D_pin' if len(data_bits) == 1 else f'D_pin[{index}]')

    @classmethod
    def load(cls, path, module=None, library=None):
        with open(path) as json_file:
            return cls.parse(json_file.read(), module, library)
