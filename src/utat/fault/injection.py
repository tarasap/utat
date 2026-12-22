# Standard Library
from re import fullmatch

# External Library
try:
    from cocotb.handle import Force, Release

except ImportError:
    Force = Release = None

# Local Library
from utat.fault.model import Fault
from utat.netlist.topology import PRIMARY_OUTPUT


def find_handle(dut, site):
    if not isinstance(site, str):
        raise TypeError(f'expected a Fault or a site name, got {site!r}')

    wrapped = getattr(dut, '_name', None) == 'utat_wrapper'
    suffix = f'->{PRIMARY_OUTPUT}'
    if site.endswith(suffix):
        if not wrapped:
            raise ValueError(f'{site}: an isolated output is required '
                             'to isolate the primary output from the stem')
        return dut[site[:-len(suffix)]]

    handle = dut['utat_core'] if wrapped else dut

    try:
        for name in site.split('.'):
            bit = fullmatch(r'(.+)\[(\d+)\]', name)

            if bit:
                try:
                    handle = handle[name]
                except KeyError:
                    handle = handle[bit.group(1)][int(bit.group(2))]
            else:
                handle = handle[name]

    except (AttributeError, IndexError, KeyError, TypeError):
        raise ValueError(
            f'{site}: no such signal in the DUT; simulate the synthesized '
            'netlist the fault came from, with a cell library that has '
            '<pin>_pin wires') from None

    return handle


def inject_fault(dut, fault_or_site, value=None):
    if Force is None:
        raise ImportError('cocotb is required for fault injection')

    if isinstance(fault_or_site, Fault):
        site = fault_or_site.site
        value = fault_or_site.stuck_value

    elif value is None:
        raise TypeError('expected a Fault, or a site and a stuck-at value')
    else:
        site = fault_or_site

    if value not in (0, 1, '0', '1'):
        raise ValueError(f'{site}: stuck-at value must be 0 or 1, '
                         f'got {value!r}')

    find_handle(dut, site).value = Force(int(value))


def remove_fault(dut, fault_or_site):
    if Release is None:
        raise ImportError('cocotb is required for fault injection')

    site = (fault_or_site.site
            if isinstance(fault_or_site, Fault) else fault_or_site)

    find_handle(dut, site).value = Release()
