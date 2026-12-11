"""Bounded interpreter for the offline exercises. Student code is data, never executed by CPython."""
import ast
import math
import operator
import re


class Unsupported(Exception):
    pass


class LimitExceeded(Exception):
    pass


MAX_ITEMS = 1024
MAX_INT = 10**12
MAX_STEPS = 12000
MAX_PRINT = 4096
MAX_CALL_DEPTH = 24
SCALARS = (int, bool, float, str, type(None))
CONTAINERS = (list, tuple, dict, set, range)


class BreakLoop(Exception):
    pass


class ContinueLoop(Exception):
    pass


class ReturnValue(Exception):
    def __init__(self, value):
        self.value = value


BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
           ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
           ast.Is: operator.is_, ast.IsNot: operator.is_not,
           ast.In: operator.contains, ast.NotIn: lambda items, value: value not in items}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_}


def bounded(value):
    if type(value) is int and abs(value) > MAX_INT:
        raise LimitExceeded("整数超出演示评测支持的范围。")
    if type(value) is float and (not math.isfinite(value) or abs(value) > MAX_INT):
        raise LimitExceeded("浮点数超出演示评测支持的范围。")
    if isinstance(value, (str, *CONTAINERS)) and len(value) > MAX_ITEMS:
        raise LimitExceeded("容器或字符串超出演示评测支持的长度。")
    if isinstance(value, dict):
        for key, item in value.items():
            scalar(key)
            scalar(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            if type(item) is tuple and len(item) <= MAX_ITEMS:
                for member in item:
                    scalar(member)
            else:
                scalar(item)
    if type(value) not in (*SCALARS, *CONTAINERS):
        raise Unsupported("使用了演示评测未支持的数据类型。")
    return value


def scalar(value):
    if type(value) not in SCALARS:
        raise Unsupported("离线评测仅支持标量容器元素和成对解包。")
    return value


METHODS = {
    list: {"append", "pop", "count", "index", "reverse"},
    str: {"split", "strip", "join", "lower", "upper", "replace", "isdigit", "startswith", "endswith"},
    dict: {"get", "items", "keys", "values"},
}


class Interpreter:
    def __init__(self, stdin):
        self.inputs = iter(stdin.splitlines() or [""])
        self.names = {}
        self.globals = self.names
        self.functions = {}
        self.depth = 0
        self.output = []
        self.output_size = 0
        self.steps = MAX_STEPS
        self.line = 0

    def tick(self, node, amount=1):
        self.line = getattr(node, "lineno", self.line)
        self.steps -= amount
        if self.steps < 0:
            raise LimitExceeded("程序超过演示评测步数限制。请检查循环条件。")

    def run(self, source):
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if type(node) not in ALLOWED:
                raise Unsupported(f"第 {getattr(node, 'lineno', '?')} 行使用了不支持的语法：{type(node).__name__}。")
        try:
            self.block(tree.body)
        except (BreakLoop, ContinueLoop, ReturnValue) as exc:
            raise SyntaxError("循环或函数控制语句的位置无效。") from exc
        return "".join(self.output).rstrip("\n")

    def block(self, statements):
        for node in statements:
            self.statement(node)

    def assign(self, node, value):
        if isinstance(node, ast.Name):
            self.names[node.id] = bounded(value)
        elif isinstance(node, ast.Subscript):
            target = self.expr(node.value)
            if type(target) not in (list, dict):
                raise Unsupported("离线评测仅支持列表和字典的下标赋值。")
            key = scalar(self.expr(node.slice))
            if type(target) is dict and key not in target and len(target) >= MAX_ITEMS:
                raise LimitExceeded("字典元素过多。")
            target[key] = scalar(value)
        elif isinstance(node, (ast.Tuple, ast.List)):
            left = node.elts
            if not isinstance(value, (list, tuple, range, str)) or len(left) != len(value):
                raise ValueError("赋值两侧的元素数量不一致。")
            for name, item in zip(left, value):
                self.assign(name, item)
        else:
            raise Unsupported("演示评测支持变量赋值与解包赋值。")

    def operation(self, node, left, right):
        op = type(node.op)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            return bounded(BINARY[op](left, right))
        if op is ast.Add and type(left) is str and type(right) is str:
            return bounded(left + right)
        if op is ast.Mult:
            word, count = (left, right) if type(left) is str else (right, left)
            if type(word) is str and isinstance(count, int):
                if len(word) * count > MAX_ITEMS:
                    raise LimitExceeded("重复后的字符串过长。")
                return bounded(word * count)
        raise Unsupported("该数据类型的运算需要使用完整评测服务。")

    def statement(self, node):
        self.tick(node)
        if isinstance(node, ast.Expr):
            self.expr(node.value)
        elif isinstance(node, ast.Assign):
            value = self.expr(node.value)
            for target in node.targets:
                self.assign(target, value)
        elif isinstance(node, ast.AugAssign):
            self.assign(node.target, self.operation(node, self.expr(node.target), self.expr(node.value)))
        elif isinstance(node, ast.If):
            self.block(node.body if self.expr(node.test) else node.orelse)
        elif isinstance(node, ast.For):
            if node.orelse:
                raise Unsupported("演示评测暂不支持 for-else。")
            for value in self.expr(node.iter):
                self.tick(node)
                self.assign(node.target, value)
                try:
                    self.block(node.body)
                except BreakLoop:
                    break
                except ContinueLoop:
                    continue
        elif isinstance(node, ast.While):
            if node.orelse:
                raise Unsupported("演示评测暂不支持 while-else。")
            while self.expr(node.test):
                self.tick(node)
                try:
                    self.block(node.body)
                except BreakLoop:
                    break
                except ContinueLoop:
                    continue
        elif isinstance(node, ast.Break):
            raise BreakLoop()
        elif isinstance(node, ast.Continue):
            raise ContinueLoop()
        elif isinstance(node, ast.Return):
            raise ReturnValue(self.expr(node.value) if node.value else None)
        elif isinstance(node, ast.FunctionDef):
            args = node.args
            if self.depth or node.decorator_list or node.returns or getattr(node, "type_params", ()) or (
                args.posonlyargs or args.vararg or args.kwarg or args.kwonlyargs or args.defaults
                or any(arg.annotation for arg in args.args)
            ):
                raise Unsupported("离线评测支持顶层、仅含普通位置参数的函数。")
            self.functions[node.name] = node
        elif not isinstance(node, ast.Pass):
            raise Unsupported("使用了演示评测未支持的语句。")

    def expr(self, node):
        self.tick(node)
        if isinstance(node, ast.Constant):
            return bounded(node.value)
        if isinstance(node, ast.Name):
            if node.id not in self.names and node.id not in self.globals:
                raise NameError(f"变量 {node.id} 尚未赋值。")
            return self.names.get(node.id, self.globals.get(node.id))
        if isinstance(node, ast.List):
            return bounded([self.expr(item) for item in node.elts])
        if isinstance(node, ast.Tuple):
            return bounded(tuple(self.expr(item) for item in node.elts))
        if isinstance(node, ast.Dict):
            if any(key is None for key in node.keys):
                raise Unsupported("离线评测暂不支持字典展开。")
            return bounded({scalar(self.expr(k)): scalar(self.expr(v)) for k, v in zip(node.keys, node.values)})
        if isinstance(node, ast.Set):
            return bounded({scalar(self.expr(item)) for item in node.elts})
        if isinstance(node, ast.ListComp):
            return self.comprehension(node)
        if isinstance(node, ast.JoinedStr):
            return bounded("".join(self.expr(part) for part in node.values))
        if isinstance(node, ast.FormattedValue):
            value = scalar(self.expr(node.value))
            spec = self.expr(node.format_spec) if node.format_spec else ""
            if len(spec) > 16 or any(len(part) > 3 for part in re.findall(r"[0-9]+", spec)):
                raise LimitExceeded("格式化宽度超出演示评测限制。")
            conversion = {97: ascii, 114: repr, 115: str}.get(node.conversion)
            return bounded(format(conversion(value) if conversion else value, spec))
        if isinstance(node, ast.UnaryOp):
            return bounded(UNARY[type(node.op)](self.expr(node.operand)))
        if isinstance(node, ast.BinOp):
            return self.operation(node, self.expr(node.left), self.expr(node.right))
        if isinstance(node, ast.BoolOp):
            result = None
            for item in node.values:
                result = self.expr(item)
                if bool(result) == isinstance(node.op, ast.Or):
                    break
            return result
        if isinstance(node, ast.Compare):
            left = self.expr(node.left)
            for op, comparator in zip(node.ops, node.comparators):
                right = self.expr(comparator)
                if isinstance(op, (ast.Is, ast.IsNot)) and left is not None and right is not None:
                    raise Unsupported("离线评测仅用 is 或 is not 检查 None。")
                args = (right, left) if isinstance(op, (ast.In, ast.NotIn)) else (left, right)
                if not COMPARE[type(op)](*args):
                    return False
                left = right
            return True
        if isinstance(node, ast.IfExp):
            return self.expr(node.body if self.expr(node.test) else node.orelse)
        if isinstance(node, ast.Subscript):
            return bounded(self.expr(node.value)[self.expr(node.slice)])
        if isinstance(node, ast.Slice):
            return slice(*(self.expr(item) if item else None for item in (node.lower, node.upper, node.step)))
        if isinstance(node, ast.Call):
            return self.call(node)
        raise Unsupported("使用了演示评测未支持的表达式。")

    def call(self, node):
        if node.keywords:
            raise Unsupported("离线评测的内置函数仅接受位置参数。")
        if isinstance(node.func, ast.Attribute):
            value = self.expr(node.func.value)
            return self.method(node, value)
        if not isinstance(node.func, ast.Name):
            raise Unsupported("离线评测仅允许直接调用指定的内置函数。")
        name = node.func.id
        if name == "map" and len(node.args) == 2 and isinstance(node.args[0], ast.Name) and node.args[0].id == "int":
            values = self.expr(node.args[1])
            self.tick(node, len(values))
            return bounded([bounded(int(value)) for value in values])
        args = [self.expr(item) for item in node.args]
        if name in self.functions:
            return self.call_function(self.functions[name], args)
        if name in ("enumerate", "zip"):
            iterable = enumerate(*args) if name == "enumerate" else zip(*args)
            pairs = []
            for pair in iterable:
                self.tick(node, len(pair) + 1)
                pairs.append(tuple(scalar(item) for item in pair))
                if len(pair) > MAX_ITEMS or len(pairs) > MAX_ITEMS:
                    raise LimitExceeded("配对结果过长。")
            return bounded(pairs)
        if name == "input" and not args:
            try:
                return bounded(next(self.inputs))
            except StopIteration as exc:
                raise EOFError("没有更多输入可读取。") from exc
        if name == "print":
            if any(isinstance(arg, CONTAINERS) for arg in args):
                raise Unsupported("离线评测请使用 print 输出整数或字符串。")
            values = [str(value) for value in args]
            self.output_size += sum(map(len, values)) + max(1, len(values))
            if self.output_size > MAX_PRINT:
                raise LimitExceeded("输出超出演示评测限制。")
            self.output.append(" ".join(values) + "\n")
            return None
        if name in BUILTINS:
            if name in ("sum", "min", "max", "sorted") and any(isinstance(arg, (*CONTAINERS, str)) for arg in args):
                self.tick(node, sum(len(arg) for arg in args if isinstance(arg, (*CONTAINERS, str))))
            return bounded(BUILTINS[name](*args))
        raise Unsupported(f"离线评测暂不支持调用 {name}。")


    def call_function(self, function, values):
        if self.depth >= MAX_CALL_DEPTH:
            raise LimitExceeded("函数调用层数超出演示评测限制。")
        parameters = function.args.args
        if len(parameters) != len(values):
            raise TypeError("函数参数数量不正确。")
        previous = self.names
        self.names = {arg.arg: value for arg, value in zip(parameters, values)}
        self.depth += 1
        try:
            self.block(function.body)
        except ReturnValue as exc:
            return exc.value
        except (BreakLoop, ContinueLoop) as exc:
            raise SyntaxError("循环控制语句的位置无效。") from exc
        finally:
            self.depth -= 1
            self.names = previous

    def comprehension(self, node):
        if len(node.generators) != 1 or node.generators[0].is_async:
            raise Unsupported("离线评测支持单层列表推导式。")
        generator = node.generators[0]
        iterable = self.expr(generator.iter)
        previous = self.names
        self.names = previous.copy()
        result = []
        try:
            for item in iterable:
                self.tick(node)
                self.assign(generator.target, item)
                if all(self.expr(test) for test in generator.ifs):
                    result.append(scalar(self.expr(node.elt)))
        finally:
            self.names = previous
        return bounded(result)

    def method(self, node, receiver):
        method = node.func.attr
        if method not in METHODS.get(type(receiver), ()):
            raise Unsupported("使用了演示评测未开放的方法。")
        args = [self.expr(arg) for arg in node.args]
        self.tick(node, len(receiver))
        if method == "append" and len(args) == 1:
            scalar(args[0])
            if len(receiver) >= MAX_ITEMS:
                raise LimitExceeded("列表元素过多。")
        if method == "join" and len(args) == 1:
            args = [list(args[0])]
            if sum(len(str(scalar(item))) for item in args[0]) + len(receiver) * max(0, len(args[0]) - 1) > MAX_ITEMS:
                raise LimitExceeded("拼接结果过长。")
        if method == "replace" and len(args) in (2, 3) and all(type(arg) is str for arg in args[:2]):
            count = receiver.count(args[0])
            if len(args) == 3 and isinstance(args[2], int) and args[2] >= 0:
                count = min(count, args[2])
            if len(receiver) + count * (len(args[1]) - len(args[0])) > MAX_ITEMS:
                raise LimitExceeded("替换结果过长。")
        result = getattr(receiver, method)(*args)
        return bounded(list(result) if method in ("items", "keys", "values") else result)


def scalar_string(value=""):
    if type(value) not in SCALARS:
        raise Unsupported("离线评测仅支持将简单值转换为字符串。")
    return str(value)


BUILTINS = {"int": int, "str": scalar_string, "float": float, "round": round,
            "dict": dict, "set": set, "bool": bool, "chr": chr, "ord": ord,
            "len": len, "abs": abs, "range": range, "list": list, "sum": sum, "min": min, "max": max, "sorted": sorted}
ALLOWED = {
    ast.Break, ast.Continue, ast.FunctionDef, ast.arguments, ast.arg, ast.Return,
    ast.Dict, ast.Set, ast.JoinedStr, ast.FormattedValue, ast.ListComp, ast.comprehension,
    ast.Module, ast.Assign, ast.AugAssign, ast.Expr, ast.If, ast.For, ast.While, ast.Pass,
    ast.Name, ast.List, ast.Tuple, ast.Subscript, ast.Slice, ast.Load, ast.Store,
    ast.Call, ast.Attribute, ast.Constant, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.And,
    ast.Or, ast.Compare, ast.IfExp, ast.keyword, *BINARY, *UNARY, *COMPARE,
}


def run_sample(source, stdin):
    runtime = Interpreter(stdin)
    try:
        return "ok", runtime.run(source)
    except SyntaxError as exc:
        return "syntax_error", f"第 {exc.lineno or 1} 行语法错误：{exc.msg}"
    except LimitExceeded as exc:
        return "time_limit", str(exc)
    except Unsupported as exc:
        return "unsupported", str(exc)
    except (ArithmeticError, ValueError, EOFError, LookupError, TypeError, NameError, RecursionError) as exc:
        return "runtime_error", f"第 {runtime.line or 1} 行：{str(exc)[:200]}"

