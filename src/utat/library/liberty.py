import re

_TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[\w.$-]+|\S', re.S)


def _groups(tokens):
    statement = []
    for token in tokens:
        if token == '}':
            if statement:
                raise ValueError('missing semicolon before }')
            return
        if token == '{':
            if not statement:
                raise ValueError('missing group name')
            children = list(_groups(tokens))
            yield statement, children
            statement = []
        elif token == ';':
            if statement:
                yield statement, None
            statement = []
        else:
            statement.append(token)
    raise ValueError('unterminated Liberty group')


def _name(header):
    if len(header) != 4 or header[1] != '(' or header[3] != ')':
        raise ValueError(f'expected a single name in {header}')
    return header[2].strip('"')


def cells(text):
    text = text.replace('\\\n', '')
    tokens = iter(t for t in _TOKEN.findall(text) if not t.startswith(('//', '/*')))
    root = []
    for token in tokens:
        if token == '{':
            break
        root.append(token)
    if not root or root[0] != 'library':
        raise ValueError('expected library(...) group')
    _name(root)
    seen = set()
    for header, body in _groups(tokens):
        if header[0] != 'cell' or body is None:
            continue
        name = _name(header)
        if any(h[0] in ('bus', 'bundle') for h, _ in body):
            raise ValueError(f'{name}: expected scalar pins')
        if name in seen:
            raise ValueError(f'duplicate cell {name}')
        seen.add(name)
        if any(h[0] in ('ff', 'latch', 'ff_bank', 'latch_bank', 'statetable')
               for h, _ in body):
            continue
        inputs = []
        outputs = []
        for pin, fields in body:
            if pin[0] != 'pin' or fields is None:
                continue
            port = _name(pin)
            attrs = {}
            for field, group in fields:
                if group is None and field[0] in ('direction', 'function', 'three_state'):
                    if len(field) < 3 or field[1] != ':' or field[0] in attrs:
                        raise ValueError(f'{name}.{port}: invalid {field[0]}')
                    attrs[field[0]] = ' '.join(field[2:]).strip('"')
            if attrs.get('direction') == 'input':
                inputs.append(port)
            elif attrs.get('direction') == 'output' and 'three_state' not in attrs:
                outputs.append((port, attrs.get('function')))
            else:
                raise ValueError(f'{name}.{port}: unsupported pin')
        if len(outputs) != 1 or not outputs[0][1]:
            raise ValueError(f'{name}: expected one output with a function')
        yield name, inputs, *outputs[0]
    if next(tokens, None) is not None:
        raise ValueError('unexpected data after Liberty library')
