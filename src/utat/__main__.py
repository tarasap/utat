# Standard Library
from argparse import ArgumentParser, RawDescriptionHelpFormatter
from functools import partial
from json import dumps
from os import devnull, dup2
from pathlib import Path
from sys import exit, stderr, stdout

# Local Library
from utat import __version__
from utat.atpg import (
    ABORTED, ALGORITHMS, DEFAULT_BACKTRACKS, prepare_podem, require_combinational,
)
from utat.fault import FaultList, StuckAt
from utat.formats import BenchWriter, LegacyWriter
from utat.library import compile_library
from utat.netlist import Simulator
from utat.utils import load_netlist, unfold
from utat.utils.faults import format_fault_list
from utat.utils.patterns import format_patterns


def load_requested(args):
    netlist = load_netlist(args.netlist, library=args.lib)

    return unfold(netlist) if args.unfold else netlist


def write_output(report, destination):
    if destination == '-':
        stdout.write(report)
        stdout.flush()
    else:
        Path(destination).write_text(report, encoding='utf-8')


def report_faults(analysis, faults):
    netlist = analysis.netlist
    print(f'primary inputs: {len(netlist.inputs)}', file=stderr)
    print(f'primary outputs: {len(netlist.outputs)}', file=stderr)
    print(f'gates: {len(netlist.gates)}', file=stderr)
    print(f'flip-flops: {len(netlist.flops)}', file=stderr)
    print(f'faults: {len(analysis.all_faults())}', file=stderr)
    print(f'collapsed faults: {len(faults)}', file=stderr)


def fault_list(args):
    analysis = FaultList(load_requested(args))
    faults = analysis.collapse_faults()
    write_output(format_fault_list(faults), args.output)
    if not args.quiet:
        report_faults(analysis, faults)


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
    write_output('\n'.join(lines) + '\n', args.output)


def undetected(simulator, faults, pattern):
    good = simulator.output_values(simulator.evaluate(pattern))

    return [fault for fault in faults if simulator.output_values(
        simulator.evaluate(pattern, fault)) == good]


def atpg(args):
    netlist = load_requested(args)
    require_combinational(netlist)
    analysis = FaultList(netlist)
    faults = analysis.collapse_faults()
    simulator = Simulator(netlist, analysis.topology)
    generate = (prepare_podem(netlist, analysis.topology) if args.algorithm == 'podem'
                else partial(ALGORITHMS[args.algorithm], netlist))
    remaining = list(faults)
    results = list()
    aborted = list()
    undetectable = 0

    while remaining:
        fault = remaining.pop(0)
        pattern = generate(fault, max_backtracks=args.backtracks)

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

    report = format_patterns(netlist, patterns, name=Path(args.netlist).stem,
                             algorithm=args.algorithm,
                             faults=[str(fault) for fault, _ in results])
    write_output(report, args.output)

    if not args.quiet:
        report_faults(analysis, faults)
        detected = len(faults) - undetectable - len(aborted)
        print(f'patterns: {len(patterns)}', file=stderr)
        print(f'detected faults: {detected}', file=stderr)
        print(f'undetectable faults: {undetectable}', file=stderr)
        print(f'aborted faults: {len(aborted)}', file=stderr)


def bench(args):
    report = BenchWriter.to_bench(load_requested(args), Path(args.netlist).stem)
    write_output(report, args.output)


def legacy(args):
    report = LegacyWriter.to_verilog(load_netlist(args.netlist, library=args.lib),
                                     Path(args.netlist).stem)
    write_output(report, args.output)


def library(args):
    database = compile_library(Path(args.source).read_text(encoding='utf-8'))
    write_output(dumps(database, indent=2) + '\n', args.output)


COMMANDS = {'library': library, 'atpg': atpg, 'bench': bench, 'fault': fault_list,
            'legacy': legacy, 'scoap': scoap}


def add_netlist_argument(parser):
    parser.add_argument('--lib', metavar='FILE',
                        help='Liberty or compiled library for Yosys JSON '
                             '(default: adjacent library.json if present)')
    parser.add_argument(
        'netlist', metavar='FILE', help='Yosys JSON or ISCAS BENCH netlist')


def add_unfold_argument(parser):
    parser.add_argument(
        '-u', '--unfold', action='store_true',
        help='cut each flip-flop into a pseudo-input (Q) and a '
             'pseudo-output (D)')


def add_output_argument(parser, artifact, *aliases):
    parser.add_argument('-o', '--output', *aliases, metavar='FILE', default='-',
                        help=f'write {artifact} to FILE (default: stdout, use - for stdout)')


def add_quiet_argument(parser):
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='suppress statistics on stderr')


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
            '  utat scoap dut.bench | less\n'
        ),
        formatter_class=RawDescriptionHelpFormatter)
    parser.add_argument('--version', action='version',
                        version=f'%(prog)s {__version__}')
    commands = parser.add_subparsers(
        dest='command', required=True, metavar='COMMAND')

    library_parser = commands.add_parser(
        'library', help='compile combinational Liberty functions and fault classes')
    library_parser.add_argument('source', metavar='FILE')
    add_output_argument(library_parser, 'library JSON')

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
    add_output_argument(atpg_parser, 'test patterns', '-p', '--patterns')
    add_quiet_argument(atpg_parser)
    add_unfold_argument(atpg_parser)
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
    add_output_argument(fault_parser, 'the collapsed fault list')
    add_quiet_argument(fault_parser)
    add_unfold_argument(fault_parser)

    scoap_parser = commands.add_parser(
        'scoap', help='report SCOAP costs for every combinational fault site')
    add_netlist_argument(scoap_parser)
    add_unfold_argument(scoap_parser)
    add_output_argument(scoap_parser, 'the SCOAP table')

    bench_parser = commands.add_parser(
        'bench', prog='utat bench', help='convert a netlist to ISCAS BENCH',
        description='Convert a netlist to ISCAS BENCH.',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(bench_parser)
    add_output_argument(bench_parser, 'BENCH')
    add_unfold_argument(bench_parser)

    legacy_parser = commands.add_parser(
        'legacy', prog='utat legacy',
        help='convert a netlist to legacy component_library Verilog',
        description='Convert a netlist to legacy component_library Verilog '
                    '(pin, pout, fanout_n, gate and dff cells).',
        usage='%(prog)s [OPTION]... FILE')
    add_netlist_argument(legacy_parser)
    add_output_argument(legacy_parser, 'Verilog')

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        COMMANDS[args.command](args)

        return

    except BrokenPipeError:
        with open(devnull, 'w') as sink:
            dup2(sink.fileno(), stdout.fileno())
        return

    except KeyboardInterrupt:
        print(f'{parser.prog}: interrupted', file=stderr)
        exit(130)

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

    print(f'{parser.prog} {args.command}: {message}', file=stderr)
    exit(1)


if __name__ == '__main__':
    main()
