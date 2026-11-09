SIM = icarus
WAVES = 1

TOPLEVEL_LANG = verilog
VERILOG_SOURCES = $(PWD)/netlist.v \
                  $(PWD)/../cells.v

COCOTB_TOPLEVEL = Adder
COCOTB_TEST_MODULES = testbench

export GPI_LOG_LEVEL = WARNING
export COCOTB_REDUCED_LOG = 1

MAKEFLAGS += -s --no-print-directory
include $(shell cocotb-config --makefiles)/Makefile.sim
