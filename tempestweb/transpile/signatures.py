"""What a project's own functions and dataclasses accept, read from the source.

JavaScript binds arguments by position only. A call is emitted correctly when the
compiler knows which parameter each argument fills, and that lives in the
declaration, which may sit in another module.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass

__all__: list[str] = ["Signature", "declared_signatures"]


@dataclass(frozen=True)
class Signature:
    """The parameters one callable declares.

    Attributes:
        positional: The parameters that may be passed by position, in order. For
            a dataclass, its fields.
        keyword_only: The parameters after the bare ``*``.
        required: The parameters with no default.
        is_class: Whether calling it constructs an instance, which JS spells
            ``new X({...})`` with every field in one object.
    """

    positional: tuple[str, ...]
    keyword_only: tuple[str, ...] = ()
    required: frozenset[str] = frozenset()
    is_class: bool = False


def _of_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> Signature:
    """Read a function's signature.

    Args:
        node: The function definition.

    Returns:
        Its parameters. A variadic signature is refused where the function is
        emitted, so it is not represented here.
    """
    args = node.args
    positional = [a.arg for a in args.args]
    plain = positional[: len(positional) - len(args.defaults)]
    bare = [
        a.arg
        for a, default in zip(args.kwonlyargs, args.kw_defaults, strict=True)
        if default is None
    ]
    return Signature(
        positional=tuple(positional),
        keyword_only=tuple(a.arg for a in args.kwonlyargs),
        required=frozenset([*plain, *bare]),
    )


def _is_dataclass(node: ast.ClassDef) -> bool:
    """Report whether a class is a dataclass whose fields may go by position.

    Args:
        node: The class definition.

    Returns:
        False without the decorator, or with ``kw_only=True`` / ``init=False``.
    """
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        name = call.func if call is not None else decorator
        if isinstance(name, ast.Name) and name.id == "dataclass":
            return call is None or not any(
                keyword.arg in {"kw_only", "init"} for keyword in call.keywords
            )
    return False


def _of_dataclass(
    node: ast.ClassDef, known: Mapping[str, Signature]
) -> Signature | None:
    """Read a dataclass's constructor signature, inherited fields first.

    Args:
        node: The class definition.
        known: The signatures read so far, to find a base class in.

    Returns:
        Its fields, or None when they cannot be listed from here.
    """
    if not _is_dataclass(node):
        return None
    positional: list[str] = []
    required: set[str] = set()
    for base in node.bases:
        inherited = known.get(base.id) if isinstance(base, ast.Name) else None
        if inherited is None:
            return None
        positional.extend(inherited.positional)
        required |= inherited.required
    for stmt in node.body:
        if not isinstance(stmt, ast.AnnAssign) or not isinstance(stmt.target, ast.Name):
            continue
        name = stmt.target.id
        if name not in positional:
            positional.append(name)
        if stmt.value is None:
            required.add(name)
        else:
            required.discard(name)
    return Signature(
        positional=tuple(positional), required=frozenset(required), is_class=True
    )


def declared_signatures(tree: ast.Module) -> dict[str, Signature]:
    """Read the signature of every function and dataclass a module declares.

    Args:
        tree: The parsed module.

    Returns:
        Top-level name to signature. A name whose parameters cannot be listed is
        left out, and a call to it is emitted as written.
    """
    found: dict[str, Signature] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            found[node.name] = _of_function(node)
        elif isinstance(node, ast.ClassDef):
            signature = _of_dataclass(node, found)
            if signature is not None:
                found[node.name] = signature
    return found
