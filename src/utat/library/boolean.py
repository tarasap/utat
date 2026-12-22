import re


def truth_table(inputs, expression):
    rows = 1 << len(inputs)
    mask = (1 << rows) - 1
    values = {'0': 0, '1': mask}
    for index, pin in enumerate(reversed(inputs)):
        values[pin] = sum(1 << row for row in range(rows) if row & (1 << index))

    tokens = iter(re.findall(r'[A-Za-z_]\w*|\S', expression))
    token = next(tokens, None)

    def accept(*options):
        nonlocal token
        if token not in options:
            return False
        token = next(tokens, None)
        return True

    def unary():
        if accept('!'):
            return mask ^ unary()
        if accept('('):
            value = disjunction()
            if not accept(')'):
                raise ValueError('missing closing parenthesis')
        elif token in values:
            value = values[token]
            accept(token)
        else:
            raise ValueError(f'expected input or constant, got {token!r}')
        while accept("'"):
            value ^= mask
        return value

    def exclusive():
        value = unary()
        while accept('^'):
            value ^= unary()
        return value

    def conjunction():
        value = exclusive()
        while accept('*', '&') or token in values or token in ('(', '!'):
            value &= exclusive()
        return value

    def disjunction():
        value = conjunction()
        while accept('+', '|'):
            value |= conjunction()
        return value

    result = disjunction()
    if token is not None:
        raise ValueError(f'unexpected token {token!r}')
    return [(result >> row) & 1 for row in range(rows)]
