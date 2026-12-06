# UTAT — Test and Testability Support Package

**An academic toolkit for digital circuit fault analysis and Automatic Test Pattern Generation (ATPG).**

UTAT is a Python-based support package developed for the course *Test and Testability: Digital System Test and Testable Design* at the Department of Electrical and Computer Engineering, University of Tehran.

It provides tools for analyzing gate-level digital circuits, modeling stuck-at faults, performing fault collapsing, and generating test patterns using classical ATPG algorithms.

<!-- <p align="center">
  <img src="docs/images/utat_logo.png" alt="UTAT logo" width="380">
</p> -->

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-See%20LICENSE-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue" alt="Python">
  <img src="https://img.shields.io/badge/ATPG-PODEM%20%7C%20D--Algorithm-orange" alt="ATPG algorithms">
  <img src="https://img.shields.io/badge/Status-Academic%20Project-purple" alt="Project status">
</p>

---

## Overview

Testing digital circuits requires identifying input combinations that expose possible faults in a design. As circuit complexity increases, manually finding such combinations becomes increasingly difficult.

UTAT provides a practical environment for exploring this problem. Starting from a synthesized gate-level netlist, it can analyze stuck-at faults, reduce the fault list through equivalence-based fault collapsing, and generate test patterns using ATPG algorithms.

The package is designed both as an educational resource and as a foundation for experimenting with digital circuit testing techniques.

## Features

| Feature | Description |
|---|---|
| **Netlist Analysis** | Load and analyze supported Yosys JSON and ISCAS BENCH netlists. |
| **Fault Modeling** | Generate single stuck-at-0 and stuck-at-1 faults. |
| **Fault Collapsing** | Reduce the fault list using equivalence-based collapsing. |
| **Automatic Test Pattern Generation** | Generate test patterns using PODEM and the D-algorithm. |
| **Netlist Conversion** | Convert supported netlists to ISCAS BENCH or legacy component-library Verilog. |
| **Fault Injection** | Inject and remove stuck-at faults during Cocotb-based simulation. |
| **Sequential Circuit Preparation** | Unfold supported sequential netlists into a combinational representation for analysis. |

## Getting Started

### Requirements

- Python 3
- Yosys (for synthesizing Verilog designs)
- A supported netlist format: Yosys JSON or ISCAS BENCH
- Cocotb 2.1.0 (for the fault-injection workflow)

### Installation

Clone the repository:

```bash
git clone https://github.com/hdtajik/utat.git
cd utat
```

Create and activate a virtual environment:

**Windows**

```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install UTAT in editable mode:

```bash
pip install -e .
```

Verify the installation:

```bash
utat --help
```

> **Note:** Editable installation assumes that the project metadata in `pyproject.toml` is configured for package installation and the `utat` command-line entry point.

## Workflow

UTAT is intended to be used as part of a broader digital circuit testing workflow.

```text
       RTL Design
           |
           v
        Synthesis
         (Yosys)
           |
           v
     Gate-Level Netlist
      (JSON / BENCH)
           |
           v
      Fault Analysis
           |
           v
     Fault Collapsing
           |
           v
          ATPG
     +-------------+
     |             |
   PODEM       D-Algorithm
     |             |
     +------+------+
            |
            v
      Test Patterns
            |
            v
   Simulation & Verification
```

The netlist is the input to UTAT's analysis and ATPG flow. Synthesis and the final application of test patterns are performed using external tools and simulation environments.

## Command-Line Interface

List the available commands with:

```bash
utat --help
```

| Command | Purpose |
|---|---|
| `utat fault` | Analyze a circuit and generate a fault list. |
| `utat atpg` | Generate test patterns for modeled faults. |
| `utat bench` | Convert a supported netlist to ISCAS BENCH format. |
| `utat legacy` | Generate Verilog using the supported legacy component library. |
| `utat scoap` | Report combinational controllability and observability for each fault site. |

Commands write their results to standard output. Use `-o FILE` to save the
same output to a file, or `-o -` to select standard output explicitly.
`utat atpg` also accepts `-p FILE` and `--patterns FILE`. Fault and ATPG
statistics go to standard error. Use `-q` with either command to suppress
statistics. Errors still appear on standard error.

```sh
utat fault dut.bench -q | wc -l
utat atpg dut.bench > patterns.txt 2> atpg.log
utat scoap dut.bench | less
```

### 1. Fault Analysis

Print the collapsed fault list and report its statistics:

```bash
utat fault adder.json
```

Save the collapsed fault list:

```bash
utat fault adder.json -o faults.txt
```

For fault injection on a clocked DUT, load the mapped JSON directly.
The fault list includes flip-flop Q stems and their fanout branches.
When a data net has multiple sinks, each receiving flip-flop has its own
`instance.D_pin` branch in the supplied Verilog cell library.

```python
from utat.fault import FaultList
from utat.utils import load_netlist

faults = FaultList(load_netlist("counter.json")).collapse_faults()
```

For a sequential netlist, the optional `--unfold` argument prepares a combinational representation:

```bash
utat fault counter.json --unfold -o counter_faults.txt
```

### 2. Automatic Test Pattern Generation

Generate patterns using PODEM:

```bash
utat atpg adder.json -a podem -p podem_patterns.txt
```

Generate patterns using the D-algorithm:

```bash
utat atpg adder.json -a dalg -p dalg_patterns.txt
```

The search budget can be adjusted using `-b`:

```bash
utat atpg adder.json -a podem -b 200 -p patterns.txt
```

### 3. Netlist Conversion

Convert a Yosys JSON netlist to ISCAS BENCH:

```bash
utat bench adder.json -o adder.bench
```

Unfold a sequential netlist before writing BENCH:

```bash
utat bench counter.json --unfold -o counter_unfolded.bench
```

### 4. Legacy Verilog Generation

Generate Verilog using the supported legacy component library:

```bash
utat legacy adder.json -o adder_net.v
```

---

## Examples

The `example/` directory contains designs for exploring UTAT's functionality.

| Example | Description | Level |
|---|---|---|
| **Adder** | Introduction to synthesis, fault analysis, and ATPG on a combinational circuit. | Beginner |
| **Counter** | Exploring sequential circuits and combinational unfolding. | Intermediate |
| **TERME** | A larger RISC-V processor design for exploring potential hardware applications. | Advanced |

Each example is intended to demonstrate a different aspect of the testing workflow.

See the [Examples](example/README.md) guide for more information.

## Hardware Applications

UTAT can be used to explore fault analysis and test-pattern generation on synthesized hardware designs.

### TERME — Tiny Embedded RISC-V Engine

TERME is a custom embedded RISC-V processor implemented in Verilog. It provides a more complex hardware design that can serve as an application target for investigating gate-level fault analysis and testability.

**Explore the project:** [TERME Repository](https://github.com/tarasap/TERME)

> TERME is maintained as a separate hardware project. Its repository contains the processor RTL and related implementation resources.

---

## Documentation

Additional documentation and tutorials will be organized in the following sections:

| Resource | Description |
|---|---|
| [Getting Started](docs/getting_started.md) | Your first UTAT workflow. |
| [Installation](docs/installation.md) | Environment setup and installation instructions. |
| [User Guide](docs/user_guide.md) | Detailed command-line usage. |
| [Fault Model](docs/fault_model.md) | Stuck-at faults and fault collapsing. |
| [ATPG Algorithms](docs/atpg_algorithms.md) | Introduction to PODEM and the D-algorithm. |

*Documentation pages will be added progressively.*

## Fault-site SCOAP parameters

Run `utat scoap dut.bench` to print a text table with one row per stem or pin
branch. Use `-o report.txt` to save it. For a sequential design, run
`utat scoap counter.json --unfold`.

```python
from utat.fault import FaultList
from utat.utils import load_netlist, unfold

design = load_netlist("dut.bench")
faults = FaultList(unfold(design) if design.flops else design)
parameters = faults.scoap()
for fault, costs in parameters.items():
    print(fault, costs.cc0, costs.cc1, costs.co)
```

Look up an individual fault with `parameters[fault]`. CC1 estimates the cost
of activating a stuck-at-0 fault and CC0 the cost for stuck-at-1. CO estimates
the cost of observing the effect at an output. Branches have pin-specific CO,
and a stem takes the cheapest observation path. An unreachable cost is infinity.
These structural estimates can be optimistic at reconvergent fanout.

## Current Scope and Limitations

UTAT is an academic project, and its current implementation has a defined scope:

- Fault analysis is based on the single stuck-at fault model.
- The Yosys JSON reader supports a limited set of mapped logic cells and supported DFF representations. The synthesis mapping must be compatible with this reader.
- The ATPG algorithms operate on combinational netlists.
- Sequential netlist unfolding treats flip-flop outputs as pseudo-inputs and flip-flop data inputs as pseudo-outputs. It does not perform full sequential ATPG or generate multi-cycle test sequences.
- An aborted ATPG search indicates that the search budget was exhausted; it does not establish that a fault is undetectable.
- Fault injection requires signal names that match the simulated DUT hierarchy.

## Contributing

Contributions, bug reports, and suggestions are welcome.

If you find an issue or have an idea for improving UTAT, please open a GitHub issue or submit a pull request.

The legacy Verilog component library in `example/component_library.v` is credited to the CAD Research Group, School of ECE, University of Tehran.

## License

See the [LICENSE](LICENSE) file for licensing information.

---

<p align="center">
  <b>UTAT — Test and Testability Support Package</b><br>
  <sub>Supporting the study and practice of digital circuit testing.</sub>
</p>
