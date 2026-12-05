# Standard Library
from argparse import ArgumentParser, RawDescriptionHelpFormatter
from pathlib import Path
from sys import exit, stderr

# Local Library
from utat import __version__
from utat.atpg import (
    ABORTED, ALGORITHMS, DEFAULT_BACKTRACKS, require_combinational,
)
from utat.fault import FaultList, StuckAt
from utat.formats import BenchWriter, LegacyWriter
from utat.netlist import Simulator
from utat.utils import load_netlist, unfold, write_fault_list, write_patterns


def load_requested(args):
    netlist = load_netlist(args.netlist)

    return unfold(netlist) if args.unfold else netlist


def report_faults(netlist):
    analysis = FaultList(netlist)
    faults = analysis.collapse_faults()
    print(f'primary inputs: {len(netlist.inputs)}')
    print(f'primary outputs: {len(netlist.outputs)}')
    print(f'gates: {len(netlist.gates)}')
    print(f'flip-flops: {len(netlist.flops)}')
    print(f'faults: {len(analysis.all_faults())}')
    print(f'collapsed faults: {len(faults)}')

    return faults


def fault_list(args):
    write_fault_list(report_faults(load_requested(args)), args.output)


def scoap(args):
    design = load_requested(args)
    if design.flops:
        raise ValueError('SCOAP requires a combinational design; use --unfold')

    parameters = FaultList(design).scoap()
    rows = [('Net', 'Fault site', 'CC0', 'CC1', 'CO')]
    for fault, costs in parameters.items():

        if fault.fault_type == StuckAt.ST0:
            site = 'Stem' if fault.branch is None else f'Branch to {fault.branch}'
            rows.append((fault.net, site, *(str(cost) for cost in costs)))

    widths = [max(map(len, column)) for column in zip(*rows)]
    lines = []
    for row in rows:
        lines.append('  '.join(value.ljust(width) if index < 2 else value.rjust(width)
                               for index, (value, width) in enumerate(zip(row, widths))))
    lines.extend(['', 'CC0 and CC1 are the costs to set the site to 0 and 1.',
                  'CO is the cost to observe the site at an output. inf means unreachable.'])
    report = '\n'.join(lines) + '\n'
    if args.output:
        Path(args.output).write_text(report, encoding='utf-8')
    else:
        print(report, end='')


def undetected(simulator, faults, pattern):
    good = simulator.output_values(simulator.evaluate(pattern))

    return [fault for fault in faults if simulator.output_values(
        simulator.evaluate(pattern, fault)) == good]


def atpg(args):
    netlist = load_netlist(args.netlist)
    algorithm = ALGORITHMS[args.algorithm]
    faults = report_faults(netlist)
    require_combinational(netlist)
    simulator = Simulator(netlist)
    remaining = list(faults)
    results = list()
    aborted = list()
    undetectable = 0

    while remaining:
        fault = remaining.pop(0)
        pattern = algorithm(netlist, fault, max_backtracks=args.backtracks)

        if pattern is ABORTED:
            aborted.append(fault)

        elif pattern is None:
            undetectable += 1

        else:
            pattern = {net: pattern.get(net, 0) for net in netlist.inputs}
            results.append((fault, pattern))
            remaining = undetected(simulator, remaining, pattern)
            aborted = undetected(simulator, aborted, pattern)

    patterns = [pattern for _, pattern in results]

    if args.patterns:
        write_patterns(netlist, patterns, args.patterns,
                      name=Path(args.netlist).stem,
                      algorithm=args.algorithm,
                      faults=[str(fault) for fault, _ in results])

    print(f'patterns: {len(patterns)}')
    print(f'detected faults: {len(faults) - undetectable - len(aborted)}')
    print(f'undetectable faults: {undetectable}')
    print(f'aborted faults: {len(aborted)}')


def bench(args):
    BenchWriter.save(load_requested(args), args.output,
                     Path(args.netlist).stem)


def legacy(args):
    netlist = load_netlist(args.netlist)
    LegacyWriter.save(netlist, args.output, Path(args.netlist).stem)


COMMANDS = {'atpg': atpg, 'bench': bench, 'fault': fault_list,
            'legacy': legacy, 'scoap': scoap}


def add_netlist_argument(parser):
    parser.add_argument(
        'netlist', metavar='FILE', help='Yosys JSON or ISCAS BENCH netlist')


def add_unfold_argument(parser):
    parser.add_argument(
        '-u', '--unfold', action='store_true',
        help='cut each flip-flop into a pseudo-input (Q) and a '
             'pseudo-output (D)')


def build_parser():
    parser = ArgumentParser(
        prog='utat',
        usage='%(prog)s [OPTION]... COMMAND [ARG]...',
        description='Test and Testability Support Package',
        epilog=(
            'examples:\n'
            '  utat atpg dut.bench -a dalg -p patterns.txt\n'
            '  utat fault dut.json -o faults.txt\n'
            '  utat fault dut.json --unfold -o faults.txt\n'
            '  utat bench dut.json -o dut.bench\n'
            '  utat bench dut.json --unfold -o unfolded.bench\n'
            '  utat legacy dut.json -o dut_net.v\n'
        ),
        formatter_class=RawDescriptionHelpFormatter)
    parser.add_argument('--version', action='version',
                        version=f'%(prog)s {__version__}')
    commands = parser.add_subparsers(
        dest='command', required=True, metavar='COMMAND')

    atpg_parser = commands.add_parser(
        'atpg', prog='utat atpg',
        help='report fault statistics and generate test patterns',
        description='Report netlist and fault statistics, then generate '
                    'test patterns for a combinational netlist.',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(atpg_parser)
    atpg_parser.add_argument(
        '-a', '--algorithm', metavar='ALGORITHM', default='podem',
        choices=sorted(ALGORITHMS),
        help='ATPG algorithm: dalg, podem (default: podem)')
    atpg_parser.add_argument(
        '-p', '--patterns', metavar='FILE', help='write test patterns')
    atpg_parser.add_argument(
        '-b', '--backtracks', metavar='N', type=int,
        default=DEFAULT_BACKTRACKS,
        help=f'give up on a fault after N backtracks '
             f'(default: {DEFAULT_BACKTRACKS})')

    fault_parser = commands.add_parser(
        'fault', prog='utat fault',
        help='report fault statistics and write the collapsed fault list',
        description='Report netlist and fault statistics, then write the '
                    'collapsed fault list, including fanout branch faults.',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(fault_parser)
    fault_parser.add_argument(
        '-o', '--output', metavar='FILE', required=True,
        help='output fault list')
    add_unfold_argument(fault_parser)

    scoap_parser = commands.add_parser(
        'scoap', help='report SCOAP costs for every combinational fault site')
    add_netlist_argument(scoap_parser)
    add_unfold_argument(scoap_parser)
    scoap_parser.add_argument('-o', '--output', metavar='FILE',
                              help='save the text table (default: stdout)')

    bench_parser = commands.add_parser(
        'bench', prog='utat bench', help='convert a netlist to ISCAS BENCH',
        description='Convert a netlist to ISCAS BENCH.',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(bench_parser)
    bench_parser.add_argument(
        '-o', '--output', metavar='FILE', required=True,
        help='output ISCAS BENCH file')
    add_unfold_argument(bench_parser)

    legacy_parser = commands.add_parser(
        'legacy', prog='utat legacy',
        help='convert a netlist to legacy component_library Verilog',
        description='Convert a netlist to legacy component_library Verilog '
                    '(pin, pout, fanout_n, gate and dff cells).',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(legacy_parser)
    legacy_parser.add_argument(
        '-o', '--output', metavar='FILE', required=True,
        help='output Verilog file')

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        COMMANDS[args.command](args)

        return

    except KeyboardInterrupt:
        message = 'interrupted'

    except RecursionError:
        message = ('the netlist is too deep to process; its gates form a '
                   'chain longer than Python allows')

    except OSError as error:
        location = f'{error.filename}: ' if error.filename else ''
        message = f'{location}{error.strerror or error}'

    except ValueError as error:
        message = error

    except Exception as error:
        message = f'internal error, please report it: {error!r}'

    print(f'{parser.prog}: {message}', file=stderr)
    exit(1)


if __name__ == '__main__':
    main()
