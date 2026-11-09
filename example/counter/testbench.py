
# External Library
from cocotb import test
from cocotb import start_soon
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, Timer


@test()
async def testbench(dut):
    start_soon(Clock(dut.clock, 10, unit='ns').start())

    dut.reset.value = 0
    dut.enable.value = 0
    
    await Timer(1, unit='ns')
    dut.reset.value = 1

    await RisingEdge(dut.clock)
    await FallingEdge(dut.clock)
    
    dut.reset.value = 0
    await RisingEdge(dut.clock)
    assert dut.count.value == 0

    dut.enable.value = 1
    for cycle in range(10):
        await RisingEdge(dut.clock)
        await FallingEdge(dut.clock)
        assert dut.count.value == cycle + 1

    dut.enable.value = 0
    await RisingEdge(dut.clock)
    await FallingEdge(dut.clock)

    assert dut.count.value == 10
