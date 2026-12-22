from cocotb import start_soon, test
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge


def count_value(dut):
    return sum(int(dut[f'count[{bit}]'].value) << bit for bit in range(8))


@test()
async def testbench(dut):
    dut.reset.value = 1
    dut.enable.value = 0
    start_soon(Clock(dut.clock, 200, unit='ns').start(start_high=False))

    for _ in range(2):
        await RisingEdge(dut.clock)
    await FallingEdge(dut.clock)
    assert count_value(dut) == 0

    dut.reset.value = 0
    dut.enable.value = 1
    for cycle in range(266):
        await FallingEdge(dut.clock)
        assert count_value(dut) == (cycle + 1) % 256

    dut.enable.value = 0
    await FallingEdge(dut.clock)
    assert count_value(dut) == 10

    dut.reset.value = 1
    await FallingEdge(dut.clock)
    assert count_value(dut) == 0
