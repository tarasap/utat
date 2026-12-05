"""ISCAS-85 c17 regression against the published SCOAP-Testability table."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from utat.fault import FaultList
from utat.utils import load_netlist


# Circuit and stem values from scripts/c17.bench and outputs/c17_scoap.txt at
# https://github.com/Neha2802/SCOAP-Testability/tree/4641e874abff56ec74fb0a9af66016520a929de8
C17 = """INPUT(1)
INPUT(2)
INPUT(3)
INPUT(6)
INPUT(7)
OUTPUT(22)
OUTPUT(23)
10 = NAND(1, 3)
11 = NAND(3, 6)
16 = NAND(2, 11)
19 = NAND(11, 7)
22 = NAND(10, 16)
23 = NAND(16, 19)
"""

STEMS = {
    '1': (1, 1, 5), '2': (1, 1, 6), '3': (1, 1, 5),
    '6': (1, 1, 7), '7': (1, 1, 6), '10': (3, 2, 3),
    '11': (3, 2, 5), '16': (4, 2, 3), '19': (4, 2, 3),
    '22': (5, 4, 0), '23': (5, 5, 0),
}

# The published table covers stems. For each NAND input branch, add
# one gate cost and the other input's CC1 to the destination net's CO.
BRANCH_CO = {
    ('3', '10.in[1]'): 5, ('3', '11.in[0]'): 7,
    ('11', '16.in[1]'): 5, ('11', '19.in[0]'): 5,
    ('16', '22.in[1]'): 3, ('16', '23.in[0]'): 3,
}


class C17Test(unittest.TestCase):
    def test_api_and_cli(self):
        expected = {(net, None): costs for net, costs in STEMS.items()}
        for (net, branch), co in BRANCH_CO.items():
            expected[net, branch] = (*STEMS[net][:2], co)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'c17.bench'
            path.write_text(C17)
            actual = FaultList(load_netlist(path)).scoap()
            self.assertEqual(
                {(f.net, f.branch, f.stuck_value): p for f, p in actual.items()},
                {(net, branch, bit): p for (net, branch), p in expected.items()
                 for bit in (0, 1)})

            report = subprocess.check_output(
                [sys.executable, '-m', 'utat', 'scoap', str(path)], text=True)
            data = report.split('\n\n')[0].splitlines()[1:]
            rows = [line.split() for line in data]
            wanted = [[net, *(['Stem'] if branch is None else ['Branch', 'to', branch]),
                       *map(str, costs)] for (net, branch), costs in expected.items()]
            self.assertCountEqual(rows, wanted)
