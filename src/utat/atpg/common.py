# Local Library
from utat.core.logic import LogicValue
from utat.fault.model import Fault
from utat.netlist.topology import PRIMARY_OUTPUT

DEFAULT_BACKTRACKS = 100


class Aborted:
    def __bool__(self):
        return False

    def __repr__(self):
        return 'ABORTED'


ABORTED = Aborted()


class SequentialNetlistError(ValueError):
    pass


def require_combinational(netlist):
    if netlist.flops:
        raise SequentialNetlistError(
            f'netlist has {len(netlist.flops)} flip-flop(s); unfold each '
            'DFF into a pseudo-input (Q) and pseudo-output (D) first, with '
            'unfold() or utat bench --unfold')


def check_request(topology, fault, max_backtracks):
    if not isinstance(fault, Fault):
        raise TypeError(f'expected a Fault from collapse_faults(), got '
                        f'{fault!r}')

    if fault.net not in topology.nets:
        raise ValueError(f'fault {fault}: net {fault.net!r} is not in this '
                         'netlist; use the netlist the fault list came from')

    if fault.branch == PRIMARY_OUTPUT:
        raise ValueError(f'fault {fault}: output-branch faults are not '
                         'modelled; use the stem fault instead')

    if (fault.branch is not None
            and fault.branch not in topology.sinks(fault.net)):
        raise ValueError(
            f'fault {fault}: branch {fault.branch!r} is not in this netlist; '
            'use the netlist the fault list came from, because .json and '
            '.bench name branches differently')

    if max_backtracks < 1:
        raise ValueError(
            f'backtrack limit must be at least 1, got {max_backtracks}')


def is_error(good, faulty):
    return good is not faulty and LogicValue.X not in (good, faulty)


def non_controlling(gate_type):
    controlling = gate_type.controlling

    return LogicValue.ZERO if controlling is None else controlling.invert()

