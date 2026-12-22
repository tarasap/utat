import json
import re
from collections import defaultdict
from pathlib import Path

from utat.core.gates import CellPinout, GateType, UNARY
from utat.core.logic import LogicValue
from utat.core.truth import TruthGate
from utat.library import liberty
from utat.library.boolean import truth_table


def _classes(inputs, output, table):
    signatures = defaultdict(list)
    for index, pin in enumerate(inputs):
        bit = 1 << (len(inputs) - index - 1)
        for stuck in (0, 1):
            signature = bytes(table[(row & ~bit) | (bit * stuck)]
                              for row in range(len(table)))
            signatures[signature].append(f'{pin}/{stuck}')
    for stuck in (0, 1):
        signatures[bytes([stuck]) * len(table)].append(f'{output}/{stuck}')
    return [group for group in signatures.values() if len(group) > 1]


def _gate_type(width, table):
    for kind in GateType:
        if (kind in UNARY) != (width == 1):
            continue
        if all(kind.evaluate([LogicValue.from_bit((row >> i) & 1)
                              for i in reversed(range(width))]).bit == bit
               for row, bit in enumerate(table)):
            return kind
    return None


def _cell(inputs, output, function):
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 12:
        raise ValueError('expected 1 to 12 scalar inputs')
    pins = inputs + [output]
    if not all(isinstance(p, str) and re.fullmatch(r'[A-Za-z_]\w*', p)
               for p in pins) or len(set(pins)) != len(pins):
        raise ValueError('invalid or duplicate pin name')
    if not isinstance(function, str):
        raise ValueError('missing Boolean function')
    table = truth_table(inputs, function)
    return dict(inputs=inputs, output=output, function=function,
                truth_table=table, equivalence_classes=_classes(inputs, output, table))


def compile_library(text):
    database = {}
    for name, inputs, output, function in liberty.cells(text):
        try:
            database[name] = _cell(inputs, output, function)
        except ValueError as error:
            raise ValueError(f'{name}: {error}') from None
    if not database:
        raise ValueError('no combinational cells found')
    return database


def load_library(path):
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    if path.suffix.lower() == '.lib':
        return compile_library(text)
    database = json.loads(text)
    if not isinstance(database, dict) or not database:
        raise ValueError(f'{path}: expected a nonempty cell database')
    for name, cell in database.items():
        if not isinstance(cell, dict) or cell != _cell(
                cell.get('inputs'), cell.get('output'), cell.get('function')):
            raise ValueError(f'{path}: inconsistent library entry for {name}')
    return database


def gate_model(name, cell):
    inputs = cell['inputs']
    kind = _gate_type(len(inputs), cell['truth_table'])
    if kind is None:
        kind = TruthGate(name, len(inputs), cell['truth_table'])
    positions = {pin: index for index, pin in enumerate(inputs)}
    positions[cell['output']] = None
    groups = []
    for group in cell['equivalence_classes']:
        groups.append(tuple((positions[site[:-2]], int(site[-1])) for site in group))
    pinout = CellPinout(kind, tuple(inputs), cell['output'],
                        tuple(f'{pin}_pin' for pin in inputs))
    return pinout, tuple(groups)
