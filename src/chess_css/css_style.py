from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
BLOCK_RE = re.compile(r"(?P<selector>[^{}]+)\{(?P<body>[^{}]*)\}", re.S)
DECL_RE = re.compile(r"(?P<name>--[A-Za-z0-9_-]+)\s*:\s*(?P<value>[^;]+);")
ATTR_RE = re.compile(r"\[(?P<key>[A-Za-z0-9_-]+)\s*=\s*\"(?P<value>[^\"]+)\"\]")
VAR_RE = re.compile(r"var\((--[A-Za-z0-9_-]+)\)")


@dataclass(frozen=True)
class StyleRule:
    conditions: dict[str, str]
    score: float


@dataclass(frozen=True)
class EngineTuning:
    search_depth: int = 3
    blunder_probability: float = 0.0
    eval_noise_cp: float = 0.0
    mobility_weight: float = 2.0
    tempo_bonus: float = 10.0
    check_bonus: float = 15.0
    mate_score: float = 100000.0
    draw_score: float = 0.0
    random_seed: int = 7


@dataclass(frozen=True)
class CompiledStyle:
    path: Path
    variables: dict[str, float]
    rules: list[StyleRule]
    tuning: EngineTuning

    def score_piece(self, features: dict[str, str]) -> float:
        score = 0.0
        for rule in self.rules:
            if all(features.get(k) == v for k, v in rule.conditions.items()):
                score += rule.score
        return score


class StyleParseError(ValueError):
    pass


def compile_style(path: str | Path) -> CompiledStyle:
    style_path = Path(path).expanduser().resolve()
    text = style_path.read_text(encoding="utf-8")
    cleaned = COMMENT_RE.sub("", text)

    root_raw: dict[str, str] = {}
    raw_rules: list[tuple[dict[str, str], list[str]]] = []

    for block in BLOCK_RE.finditer(cleaned):
        selector = block.group("selector").strip()
        body = block.group("body")
        declarations = DECL_RE.findall(body)
        if not declarations:
            continue

        if selector == ":root":
            for name, value in declarations:
                root_raw[name] = value.strip()
            continue

        selectors = [item.strip() for item in selector.split(",") if item.strip()]
        values = [value.strip() for _, value in declarations]

        for item in selectors:
            conditions = _parse_selector(item)
            if not conditions:
                continue
            raw_rules.append((conditions, values))

    resolved_root: dict[str, float] = {}

    def resolve_var(name: str, stack: set[str] | None = None) -> float:
        if name in resolved_root:
            return resolved_root[name]
        if name not in root_raw:
            raise StyleParseError(f"Unknown variable reference: {name}")
        stack = stack or set()
        if name in stack:
            raise StyleParseError(f"Cyclic variable reference detected at {name}")
        stack.add(name)
        value = _parse_numeric(root_raw[name], lambda var_name: resolve_var(var_name, stack))
        resolved_root[name] = value
        stack.remove(name)
        return value

    for var_name in list(root_raw):
        resolve_var(var_name)

    rules: list[StyleRule] = []
    for conditions, value_exprs in raw_rules:
        score = 0.0
        for expr in value_exprs:
            try:
                score += _parse_numeric(expr, lambda n: resolved_root.get(n, 0.0))
            except StyleParseError:
                continue
        if abs(score) > 0.0:
            rules.append(StyleRule(conditions=conditions, score=score))

    tuning = EngineTuning(
        search_depth=max(1, int(resolved_root.get("--search-depth", 3))),
        blunder_probability=_to_probability(resolved_root.get("--blunder-probability", 0.0)),
        eval_noise_cp=max(0.0, resolved_root.get("--eval-noise-cp", 0.0)),
        mobility_weight=resolved_root.get("--mobility-weight", 2.0),
        tempo_bonus=resolved_root.get("--tempo-bonus", 10.0),
        check_bonus=resolved_root.get("--check-bonus", 15.0),
        mate_score=max(1000.0, resolved_root.get("--mate-score", 100000.0)),
        draw_score=resolved_root.get("--draw-score", 0.0),
        random_seed=int(resolved_root.get("--random-seed", 7)),
    )

    return CompiledStyle(
        path=style_path,
        variables=resolved_root,
        rules=rules,
        tuning=tuning,
    )


def _parse_selector(selector: str) -> dict[str, str]:
    conditions: dict[str, str] = {}
    for match in ATTR_RE.finditer(selector):
        conditions[match.group("key")] = match.group("value")
    return conditions


def _to_probability(raw: float) -> float:
    if raw > 1.0:
        return max(0.0, min(1.0, raw / 100.0))
    return max(0.0, min(1.0, raw))


def _parse_numeric(expr: str, resolver: callable) -> float:
    expr = expr.strip()
    if expr.startswith("calc(") and expr.endswith(")"):
        expr = expr[5:-1]

    def replace_var(match: re.Match[str]) -> str:
        var_name = match.group(1)
        return str(resolver(var_name))

    replaced = VAR_RE.sub(replace_var, expr)

    try:
        tree = ast.parse(replaced, mode="eval")
    except SyntaxError as exc:
        raise StyleParseError(f"Invalid numeric expression: {expr}") from exc

    return _safe_eval_ast(tree.body)


def _safe_eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _safe_eval_ast(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
        left = _safe_eval_ast(node.left)
        right = _safe_eval_ast(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if right == 0.0:
            raise StyleParseError("Division by zero in style expression")
        return left / right
    raise StyleParseError("Only +, -, *, / and numeric constants are allowed")
