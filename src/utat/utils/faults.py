# Local Library
from utat.fault.analysis import FaultList


def collapse_faults(netlist):
    return FaultList(netlist).collapse_faults()


def format_fault_list(faults):
    return ''.join(f'{fault.site} s@{fault.stuck_value}\n' for fault in faults)


def write_fault_list(faults, path):
    with open(path, 'w') as fault_file:
        fault_file.write(format_fault_list(faults))
