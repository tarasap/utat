# Standard Library
from pathlib import Path

# External Library
from cocotb import test
from cocotb.triggers import Timer

# Local Library
from utat.atpg import podem
from utat.fault import inject_fault, remove_fault
from utat.utils import collapse_faults, load_netlist


@test()
async def testbench(dut):
    path = Path(__file__).resolve().parent
    netlist = load_netlist(path / 'netlist.json')

    faults = collapse_faults(netlist)

    patterns = list()
    for fault in faults:
        pattern = podem(netlist, fault)
        if pattern: patterns.append(pattern)

    detected = 0
    for fault in faults:
        for pattern in patterns:
            assignment = {net: pattern.get(net, 0) for net in netlist.inputs}

            for net, value in assignment.items():
                dut[net].value = value

            await Timer(100, unit='ns')
            expected = [int(dut[net].value) for net in netlist.outputs]

            inject_fault(dut, fault)
            await Timer(100, unit='ns')

            result = [int(dut[net].value) for net in netlist.outputs]
            remove_fault(dut, fault)

            if result != expected:
                detected += 1
                break

    print('coverage:', detected / len(faults))