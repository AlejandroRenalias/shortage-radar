"""Rules about the Python files that no common tool has."""
import ast
from collections import Counter

from known import Finding

# The modules that write pages or name their files. A script that downloads must not load them: a fault in a page would then stop the daily download,
# and the list of a day that is not saved cannot be downloaded later.
PAGE_WRITERS = {'pages', 'assets', 'build'}


def imports(tree):
    """The names of the modules that a file imports, also inside functions."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names |= {node.module, *(f'{node.module}.{a.name}' for a in node.names)}
    return names


def downloaders(trees):
    """The scripts that open an address: with urllib, or with a function that they import from a script that does."""
    opening = {name: {'urlopen', 'urlretrieve', 'build_opener', 'HTTPSConnection'} for name in trees}
    while True:
        more = {name: {f.name for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name not in opening[name] and called(f) & opening[name]}
                | {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names if a.name in opening.get(n.module, ())} - opening[name]
                for name, tree in trees.items()}
        if not any(more.values()):
            return {name for name, tree in trees.items() if called(tree) & opening[name]}
        for name, found in more.items():
            opening[name] |= found


def called(tree):
    """The names of the functions that are called in a piece of code: `f` for f(), a.f() and f given to another function."""
    names = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    return names | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def import_paths(start, graph):
    """{module: the chain of imports that leads to it} for everything that `start` loads."""
    paths, queue = {start: (start,)}, [start]
    while queue:
        name = queue.pop(0)
        for other in sorted(graph.get(name, ())):
            if other not in paths:
                paths[other] = (*paths[name], other)
                queue.append(other)
    return paths


def downloads_without_pages(root):
    """Scripts that download and load a module that writes pages."""
    trees = {p.stem: ast.parse(p.read_text(encoding='utf-8')) for p in (root / 'scripts').glob('*.py')}
    graph = {name: imports(tree) for name, tree in trees.items()}
    for name in sorted(downloaders(trees) - PAGE_WRITERS):
        paths = import_paths(name, graph)
        for writer in sorted(PAGE_WRITERS & set(paths)):
            yield Finding('source', f'scripts/{name}.py', 'download-loads-pages', f'this script downloads, and it loads {writer}', ' > '.join(paths[writer]))


def tests_of(root):
    for path in sorted((root / 'tests').glob('*.py')):
        yield f'tests/{path.name}', ast.parse(path.read_text(encoding='utf-8'))


def hidden_tests(root):
    """Two tests of one name in a file: Python keeps the last one, so the first never runs."""
    for name, tree in tests_of(root):
        for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))]:
            for test, count in Counter(n.name for n in scope.body if isinstance(n, ast.FunctionDef | ast.ClassDef) and n.name.lower().startswith('test')).items():
                if count > 1:
                    yield Finding('source', name, 'hidden-test', f'{test} is defined {count} times, only the last one runs')


def timed_tests(root):
    """A test that compares how long something took with a limit: a slow machine makes it fail."""
    clock = lambda node: isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('perf_counter', 'monotonic', 'time', 'process_time') \
        and isinstance(node.func.value, ast.Name) and node.func.value.id == 'time'
    for name, tree in tests_of(root):
        for test in ast.walk(tree):
            if isinstance(test, ast.Assert) and any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub) and any(map(clock, ast.walk(n))) for n in ast.walk(test)):
                yield Finding('source', name, 'timed-test', 'this test fails when the machine is slow', str(test.lineno))


def check(root):
    return [*downloads_without_pages(root), *hidden_tests(root), *timed_tests(root)]
