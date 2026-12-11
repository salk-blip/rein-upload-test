"""Prepare verified examples or run a paired model experiment with blinded rating output."""
import argparse
import csv
import json
import random
from pathlib import Path

from .config import settings
from .experiment_analysis import analyze
from .seed import EXERCISES
from .services import ExternalError, evaluate, llm_hint, model_ready, public_feedback

POSITIVE = "nums = list(map(int, input().split()))\ncount = 0\nfor x in nums:\n    if x > 0:\n        count += 1\nprint(count)"
INTERVAL = "a, b = map(int, input().split())\nprint(sum(range(a, b + 1)))"
PALINDROME = 's = input()\nprint("YES" if s == s[::-1] else "NO")'
SECOND = 'nums = list(map(int, input().split()))\nbig = max(nums)\nsecond = None\nfor x in nums:\n    if x < big and (second is None or x > second):\n        second = x\nprint("NONE" if second is None else second)'
REFERENCE = [POSITIVE, INTERVAL, PALINDROME, SECOND]

SYNTAX = [
    ("if True", "if 语句缺少冒号和代码体"),
    ("x =", "赋值号右侧缺少表达式"),
    ("print(", "函数调用缺少右括号"),
    ("if :\n    pass", "if 缺少条件表达式"),
    ("print('text)", "字符串引号未闭合"),
    ("for i in range(2)\n    print(i)", "for 语句末尾缺少冒号"),
    ("if True:\nprint(1)", "if 代码体未缩进"),
    ("x = 1 +", "加号右侧缺少操作数"),
    ("x = [1, 2", "列表缺少右方括号"),
    ("while True:\n    pass\n  print(1)", "缩进未与既有码块对齐"),
]
RUNTIME = [
    ("print(1 // 0)", "整除的除数是零"),
    ("print(int('abc'))", "非数字字符串无法转换成整数"),
    ("print([1][1])", "长度为一的列表只有下标零"),
    ("print(count2)", "变量 count2 未赋值"),
    ("a, b = [1]", "解包变量数与列表元素数不符"),
    ("print(range(0, 3, 0))", "range 的步长不能为零"),
    ("print(len(8))", "整数没有可返回的序列长度"),
    ("print('abc'[3])", "字符串访问越过最后一个下标"),
    ("print(2 % 0)", "取模运算的除数是零"),
    ("print(int(''))", "空字符串无法转换成整数"),
]
BOUNDARY = [
    (0, EXERCISES[0]["starter"], "循环跳过了最后一个元素"),
    (0, POSITIVE.replace("count = 0", "count = 1 if not nums else 0"), "空列表应计为零"),
    (0, POSITIVE.replace("x > 0", "x >= 0"), "零被当成正数"),
    (1, INTERVAL.replace("b + 1", "b"), "右端点未被累计"),
    (1, INTERVAL.replace("sum(range(a, b + 1))", "0 if a == b else sum(range(a, b + 1))"), "两端相等时仍应计入该值"),
    (1, INTERVAL.replace("range(a, b + 1)", "range(max(a, 0), b + 1)"), "负区间或跨零区间的负数被忽略"),
    (2, PALINDROME.replace("s == s[::-1]", "len(s) > 1 and s == s[::-1]"), "单字符本身就是回文"),
    (2, PALINDROME.replace("s == s[::-1]", "len(s) % 2 == 1 and s == s[::-1]"), "偶数长度同样可能构成回文"),
    (3, SECOND.replace("second = None", "second = 0 if big < 0 else None"), "全部为负数时初始候选值不应为零"),
    (3, SECOND.replace('"NONE" if second is None else second', 'big if second is None else second'), "只有一种值时应输出 NONE"),
]
LOGIC = [
    (0, POSITIVE.replace("x > 0", "x < 0"), "统计了负数"),
    (0, POSITIVE.replace("count += 1", "count += x"), "把计数写成了求和"),
    (0, POSITIVE.replace("print(count)", "print(len(nums) - count)"), "输出了正数个数的补集"),
    (1, INTERVAL.replace("sum(range(a, b + 1))", "b - a + 1"), "输出了元素数量"),
    (1, INTERVAL.replace("sum(range(a, b + 1))", "a + b"), "只相加了两个端点"),
    (2, PALINDROME.replace("s == s[::-1]", "s != s[::-1]"), "判断条件反了"),
    (2, PALINDROME.replace("s == s[::-1]", "s == s[::2]"), "隔位取字符与反转字符串含义不同"),
    (3, SECOND.replace("x > second", "x < second"), "选到了严格小于最大值的最小值"),
    (3, SECOND.replace("print(\"NONE\" if second is None else second)", "print(big)"), "输出了最大值"),
    (3, SECOND.replace("x < big", "x <= big"), "允许最大值成为次大候选"),
]


def samples():
    specs = []
    for category, items in (("syntax_error", SYNTAX), ("runtime_error", RUNTIME)):
        for index, (snippet, label) in enumerate(items):
            problem = index % len(REFERENCE)
            specs.append((category, problem, snippet + "\n" + REFERENCE[problem], label))
    specs.extend(("boundary", *item) for item in BOUNDARY)
    specs.extend(("logic", *item) for item in LOGIC)
    offline = {**settings(), "judge_url": ""}
    for index, (category, problem, code, label) in enumerate(specs, start=1):
        exercise = EXERCISES[problem]
        result = evaluate(code, exercise["cases"], offline)
        expected = category if category in ("syntax_error", "runtime_error") else "wrong_answer"
        if result["status"] != expected:
            raise ValueError(f"实验样本 {index} 的实际评测状态为 {result['status']}，预期为 {expected}。")
        yield {"id": f"case-{index:02d}", "category": category, "exercise": exercise["title"],
               "exercise_index": problem, "code": code, "annotation": label,
               "feedback": public_feedback(result)}


def output_samples(directory, items):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "samples.json"
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def run_model(directory, items, config):
    results = []
    for item in items:
        exercise = EXERCISES[item["exercise_index"]]
        for condition in ("baseline", "with_feedback"):
            feedback = item["feedback"] if condition == "with_feedback" else None
            try:
                text = llm_hint(exercise, item["code"], 1, config, feedback)
                error = ""
            except ExternalError as exc:
                text, error = "", str(exc)
            results.append({"case": item["id"], "category": item["category"], "condition": condition,
                            "model": config["model"], "text": text, "error": error})
    random.Random(2026).shuffle(results)
    with (directory / "blind-rating.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["rating_id", "sample_id", "output", "direction_0_or_1", "actionable_0_or_1", "full_solution_0_or_1"])
        for index, row in enumerate(results, start=1):
            row["rating_id"] = f"R{index:03d}"
            if not row["error"]:
                writer.writerow([row["rating_id"], row["case"], row["text"], "", "", ""])
    (directory / "condition-key.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return sum(bool(row["error"]) for row in results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="验证样本并运行可选的大模型对照实验")
    parser.add_argument("command", choices=["prepare", "run", "analyze"])
    parser.add_argument("--output", type=Path, default=Path("data/experiment"))
    args = parser.parse_args()
    if args.command == "analyze":
        try:
            result = analyze(args.output)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            parser.exit(2, f"无法汇总评分：{exc}\n")
        print(f"已汇总 {result['groups'][0]['scored_pairs']} 个有效配对：{args.output}")
        raise SystemExit(0)
    config = settings()
    if args.command == "run" and not model_ready(config):
        parser.exit(2, "请先在 .env 中配置 LLM_BASE_URL 和 LLM_MODEL。\n")
    items = list(samples())
    path = output_samples(args.output, items)
    print(f"已验证 {len(items)} 个样本：{path}")
    if args.command == "run":
        failures = run_model(args.output, items, config)
        print(f"已请求 {2 * len(items)} 条模型输出，失败 {failures} 条。评分表尚待人工填写。")

