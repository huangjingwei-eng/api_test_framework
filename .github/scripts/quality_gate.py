#!/usr/bin/env python3
# 上面这行叫 shebang：在 Linux/macOS 下直接执行 `./quality_gate.py` 时，告诉系统用 python3 来运行它。
# 本脚本在 GitHub Actions 里通过 `python .github/scripts/quality_gate.py ...` 调用，不依赖这行也能跑。

"""
质量门禁脚本。

作用：读取 Allure 生成的测试结果文件，计算通过率；
      通过率 >= 阈值 → 退出码 0（CI 认为这一步成功）
      通过率 <  阈值 → 退出码 1（CI 认为这一步失败，从而让整个流水线失败）

Allure 会为每个测试用例生成一个 `*-result.json`，其中 `status` 字段表示结果：

    passed   通过
    failed   断言失败
    broken   用例本身出错（比如代码异常）
    skipped  被跳过
    unknown  未知状态（正常情况下不会出现）

在 workflow 中的调用方式（参数含义见 main() 里的注释）：

    python .github/scripts/quality_gate.py --threshold 0.4 --results allure-results
"""

import argparse   # 标准库：解析命令行参数（--threshold、--results）
import json       # 标准库：读取 Allure 生成的 JSON 结果文件
import sys        # 标准库：sys.exit() 用来设置进程退出码
from pathlib import Path  # 标准库：面向对象的路径操作，支持 glob 通配符找文件


def main() -> int:
    """脚本主逻辑。返回 0 表示门禁通过，返回 1 表示不通过。"""

    # ---------- 1. 解析命令行参数 ----------
    # ArgumentParser 会自动支持 `-h / --help` 查看用法。
    parser = argparse.ArgumentParser(description="Check Allure test pass rate")

    # 定义 --threshold 参数：
    #   type=float    命令行传进来的是字符串，自动转成浮点数
    #   default=0.90  不传该参数时的默认值（workflow 里显式传了 0.4，会覆盖默认值）
    parser.add_argument("--threshold", type=float, default=0.90,
                        help="minimum pass rate, e.g. 0.90 (default: 0.90)")

    # 定义 --results 参数：Allure 结果目录，默认当前目录下的 allure-results
    parser.add_argument("--results", default="allure-results",
                        help="path to the allure-results directory")

    # 真正执行解析，得到 args 对象；之后用 args.threshold / args.results 取值
    args = parser.parse_args()

    # ---------- 2. 找到所有用例结果文件 ----------
    # Path("allure-results").glob("*-result.json")：
    #   在该目录下按通配符匹配所有以 -result.json 结尾的文件（每个文件 = 一条用例结果）。
    # sorted(...) 让返回顺序固定，输出更稳定（对结果判断本身没有影响）。
    result_files = sorted(Path(args.results).glob("*-result.json"))

    # 一个结果文件都没有，说明测试根本没跑起来（或 alluredir 路径写错）→ 直接判定失败
    if not result_files:
        print(f"[quality-gate] No Allure result files found in {args.results!r}")
        # {args.results!r} 中的 !r 表示用 repr() 输出，字符串会带引号，便于看清路径
        return 1

    # ---------- 3. 统计每种状态的用例数量 ----------
    # counts 形如 {"passed": 8, "failed": 2}：键是状态，值是该状态出现的次数。
    # dict[str, int] 是类型注解，只是提示，不影响运行。
    counts: dict[str, int] = {}

    for path in result_files:
        try:
            # path.read_text(...)         读文件全部文本
            # json.loads(...)             把 JSON 文本解析成 Python 字典
            # .get("status", "unknown")   取 status 字段；没有该字段时返回 "unknown"
            status = json.loads(path.read_text(encoding="utf-8")).get("status", "unknown")
        except (OSError, json.JSONDecodeError) as exc:
            # OSError：文件读不了（权限、文件损坏等）
            # JSONDecodeError：文件内容不是合法 JSON
            # 这两种情况都无法可靠判断通过率，直接判失败
            print(f"[quality-gate] Failed to read {path}: {exc}")
            return 1

        # 计数 +1：counts.get(status, 0) 取当前次数，没有就当作 0
        counts[status] = counts.get(status, 0) + 1

    # ---------- 4. 计算通过率 ----------
    total = sum(counts.values())       # 所有用例总数（passed + failed + broken + skipped + ...）
    passed = counts.get("passed", 0)   # 通过的用例数
    rate = passed / total if total else 0.0  # 通过率；total 为 0 时避免除零错误

    # 打印汇总信息，方便在 CI 日志里直接看到结果
    # {rate:.2%} 表示格式化为百分比并保留两位小数，如 0.8567 → 85.67%
    print(f"[quality-gate] cases={total} passed={passed} "
          f"rate={rate:.2%} threshold={args.threshold:.2%}")
    print(f"[quality-gate] breakdown: {counts}")  # 各状态明细，如 {'passed': 8, 'failed': 2}

    # ---------- 5. 与阈值比较，决定退出码 ----------
    if rate < args.threshold:
        # 通过率低于阈值 → 返回 1。GitHub Actions 看到非 0 退出码，会把该步骤标记为失败
        print("[quality-gate] FAILED: pass rate below threshold")
        return 1

    print("[quality-gate] PASSED")
    return 0


# 这个判断的含义：
#   `python quality_gate.py` 直接运行时，__name__ 的值是 "__main__"，于是调用 main()；
#   被别的模块 import 时不会自动执行 main()，避免副作用。
if __name__ == "__main__":
    # sys.exit(main())：把 main() 的返回值（0 或 1）作为进程退出码
    sys.exit(main())
