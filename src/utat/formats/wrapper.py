from utat.formats.yosys import port_names, top_module


def identifier(name):
    if not name or any(ch.isspace() for ch in name):
        raise ValueError(f'unsupported Verilog identifier {name!r}')
    return f'\\{name} '


def output_wrapper(document):
    modules = document.get('modules')
    if not modules:
        raise ValueError('expected a Yosys JSON netlist')
    top = top_module(modules, None)
    if 'utat_wrapper' in modules:
        raise ValueError('module name utat_wrapper is reserved for output injection')

    ports, wires, connections, buffers = [], [], [], []
    names = set()
    for name, port in modules[top]['ports'].items():
        direction = port['direction']
        if direction not in ('input', 'output'):
            raise ValueError(f'unsupported port direction {direction!r}')
        signals = []
        for bit in port_names(name, port):
            if bit in names or bit == 'utat_core' or bit.startswith('utat_wire_'):
                raise ValueError(f'duplicate or reserved wrapper port {bit!r}')
            names.add(bit)
            external = identifier(bit)
            ports.append(f'    {direction} wire {external}')
            if direction == 'output':
                internal = f'utat_wire_{len(wires)}'
                wires.append(f'  wire {internal};')
                buffers.append(f'  buf ({external}, {internal});')
                signals.append(internal)
            else:
                signals.append(external)
        signal = signals[0] if len(signals) == 1 else '{' + ', '.join(reversed(signals)) + '}'
        connections.append(f'    .{identifier(name)}({signal})')

    return '\n'.join(['module utat_wrapper(', ',\n'.join(ports), ');', *wires,
                      f'  {identifier(top)}utat_core (', ',\n'.join(connections),
                      '  );', *buffers, 'endmodule', ''])
