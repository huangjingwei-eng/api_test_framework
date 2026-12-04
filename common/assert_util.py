from jsonpath_ng.ext import parse as jsonpath_parse
from common.logger import logger


def _get_actual(resp, expr):
    """把断言里的表达式转成真实值1"""
    if expr == "status_code":
        return resp.status_code
    if expr == "text":
        return resp.text
    if isinstance(expr, str) and expr.startswith("$"):
        try:
            data = resp.json()
        except Exception:
            return None
        match = jsonpath_parse(expr).find(data)
        return match[0].value if match else None
    return expr


# 支持的断言操作符
def _op_eq(actual, expected):      assert actual == expected,      f"eq 失败: {actual} != {expected}"
def _op_ne(actual, expected):      assert actual != expected,      f"ne 失败: {actual} == {expected}"
def _op_gt(actual, expected):      assert actual > expected,       f"gt 失败: {actual} <= {expected}"
def _op_lt(actual, expected):      assert actual < expected,       f"lt 失败: {actual} >= {expected}"
def _op_ge(actual, expected):      assert actual >= expected,      f"ge 失败: {actual} < {expected}"
def _op_le(actual, expected):      assert actual <= expected,      f"le 失败: {actual} > {expected}"
def _op_contains(actual, expected):assert expected in actual,      f"contains 失败: {expected} not in {actual}"
def _op_in(actual, expected):      assert actual in expected,      f"in 失败: {actual} not in {expected}"


OPS = {
    "eq": _op_eq, "ne": _op_ne, "gt": _op_gt, "lt": _op_lt,
    "ge": _op_ge, "le": _op_le, "contains": _op_contains, "in": _op_in,
}


def do_validate(resp, validate_list):
    """
    validate_list 形如:
        - eq: ["status_code", 200]
        - eq: ["$.code", 0]
        - contains: ["$.msg", "成功"]
    """
    for item in validate_list:
        for op, args in item.items():
            expr, expected = args[0], args[1]
            #表达式替换成接口返回中的对应真实值
            actual = _get_actual(resp, expr)
            logger.info(f"  断言 {op}: {expr} -> 实际={actual}, 期望={expected}")
            #调用断言方法
            if op not in OPS:
                raise ValueError(f"不支持的断言操作符: {op}")
            OPS[op](actual, expected)