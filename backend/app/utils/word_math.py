"""用 Word OMML 表达常见学习笔记公式。"""

import re

from docx.oxml import OxmlElement
from docx.oxml.ns import qn


SYMBOLS = {
    "lor": "∨", "vee": "∨", "land": "∧", "wedge": "∧", "neg": "¬",
    "oplus": "⊕", "cdot": "·", "times": "×", "div": "÷", "pm": "±",
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠",
    "to": "→", "implies": "⇒", "infty": "∞", "pi": "π",
    "alpha": "α", "beta": "β", "gamma": "γ", "theta": "θ", "lambda": "λ",
    "mu": "μ", "sigma": "σ", "Delta": "Δ",
}
SUBSCRIPT = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")


def node(name, children=()):
    element = OxmlElement(f"m:{name}")
    element.extend(children)
    return element


def _run(text):
    value = node("t")
    value.set(qn("xml:space"), "preserve")
    value.text = text
    return node("r", [value])


def editable_math(formula):
    """Return an OMML equation, or None when the syntax needs a fallback."""
    formula = re.sub(r"([₀-₉₊₋]+)", lambda m: "_{" + m[0].translate(SUBSCRIPT) + "}", formula)
    formula = re.sub(r"([⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+)", lambda m: "^{" + m[0].translate(SUPERSCRIPT) + "}", formula)
    tokens = re.findall(r"\\[A-Za-z]+|\\[^A-Za-z]|[^\s]", formula)
    index = 0

    def argument():
        nonlocal index
        if index == len(tokens):
            raise ValueError
        token = tokens[index]
        index += 1
        if token == "{":
            group = expression()
            if index == len(tokens):
                raise ValueError
            index += 1
            return group
        if token == r"\frac":
            return [node("f", [node("num", argument()), node("den", argument())])]
        if token in (r"\sqrt", r"\overline", r"\bar"):
            if token == r"\sqrt":
                hide = node("degHide")
                hide.set(qn("m:val"), "1")
                return [node("rad", [node("radPr", [hide]), node("deg"), node("e", argument())])]
            return [node("bar", [node("e", argument())])]
        if token.startswith("\\"):
            symbol = SYMBOLS.get(token[1:])
            if symbol is None:
                raise ValueError
            return [_run(symbol)]
        if token in ("}", "^", "_", "&", "{", "$"):
            raise ValueError
        return [_run(token)]

    def expression():
        nonlocal index
        runs = []
        while index < len(tokens) and tokens[index] != "}":
            base = argument()
            scripts = {}
            while index < len(tokens) and tokens[index] in ("_", "^"):
                marker = tokens[index]
                index += 1
                if marker in scripts:
                    raise ValueError
                scripts[marker] = argument()
            if not scripts:
                runs.extend(base)
                continue
            children = [node("e", base)]
            if "_" in scripts:
                children.append(node("sub", scripts["_"]))
            if "^" in scripts:
                children.append(node("sup", scripts["^"]))
            kind = "sSubSup" if len(scripts) == 2 else ("sSub" if "_" in scripts else "sSup")
            runs.append(node(kind, children))
        return runs

    try:
        body = expression()
        return node("oMath", body) if body and index == len(tokens) else None
    except (ValueError, RecursionError):
        return None
