"""Fixed offline QA evaluation using the shipped teaching materials."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from .seed import LESSONS
from .services import answer_question, retrieve


QUESTIONS = (
    ("input() 返回什么类型？", 1), ("空行用 split() 拆分会得到什么？", 1),
    ("range(n) 为什么不包含 n？", 2), ("想把区间的右端点也遍历进去，stop 应怎样设置？", 2),
    ("正数累计为什么不包括 0？", 3), ("计数变量该在循环前还是循环内部初始化？", 3),
    ("回文串的对称下标怎么计算？", 4), ("如何用切片获得字符串的反转结果？", 4),
    ("测试次大值时为什么要考虑最大值重复？", 5),
    ("怎么区分答案错误和运行错误？", 6),
    ("Python 真除法 / 的结果类型是什么？", 7), ("怎样格式化为一位小数？", 7),
    ("判断整数奇偶时怎样利用余数？", 8),
    ("break 和 continue 的区别是什么？", 9), ("遍历时怎样同时获得元素和下标？", 9),
    ("输出矩形时内层循环通常负责什么？", 10),
    ("列表推导式筛选后会改变元素顺序吗？", 11),
    ("字典词频统计中 get(key, 0) 有什么用？", 12),
    ("return 如何将函数中的计算结果交给调用者？", 13),
    ("如何计算月球的逃逸速度？", None), ("胰岛素由哪个器官分泌？", None),
    ("明代万历皇帝在位多少年？", None), ("小提琴标准定弦是哪四个音？", None),
)


def evaluate_questions():
    lessons = [SimpleNamespace(id=i, title=title, section=section, topic=topic, content=content)
               for i, (title, section, topic, content) in enumerate(LESSONS, 1)]
    rows = []
    for question, expected in QUESTIONS:
        retrieved = [item.id for item in retrieve(question, lessons)]
        answer = answer_question(question, lessons, {"model_url": "", "model": ""})
        cited = [item["id"] for item in answer["citations"]]
        rows.append({"question": question, "expected_lesson": expected, "retrieved": retrieved,
                     "cited": cited, "source": answer["source"]})
    in_scope = [row for row in rows if row["expected_lesson"] is not None]
    outside = [row for row in rows if row["expected_lesson"] is None]
    cited = [rid in row["retrieved"] for row in rows for rid in row["cited"]]
    return {"mode": "offline_seed_lectures", "questions": rows, "metrics": {
        "top_3_hit": [sum(row["expected_lesson"] in row["retrieved"] for row in in_scope), len(in_scope)],
        "top_1_hit": [sum(row["retrieved"][:1] == [row["expected_lesson"]] for row in in_scope), len(in_scope)],
        "expected_lesson_cited": [sum(row["expected_lesson"] in row["cited"] for row in in_scope), len(in_scope)],
        "citation_id_validity": [sum(cited), len(cited)],
        "no_evidence_on_out_of_scope": [sum(row["source"] == "no_evidence" for row in outside), len(outside)],
    }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/experiment/qa-offline.json"))
    args = parser.parse_args()
    result = evaluate_questions()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for key, (hits, total) in result["metrics"].items():
        print(f"{key}: {hits}/{total}")
