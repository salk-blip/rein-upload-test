import csv
import json
from collections import defaultdict


FIELDS = ("direction_0_or_1", "actionable_0_or_1", "full_solution_0_or_1")
CONDITIONS = ("baseline", "with_feedback")


def analyze(directory):
    key = json.loads((directory / "condition-key.json").read_text(encoding="utf-8-sig"))
    records = {row["rating_id"]: row for row in key}
    if not records or len(records) != len(key):
        raise ValueError("分组文件为空或评分编号重复。")
    pairs = defaultdict(dict)
    for row in key:
        group = pairs[row["case"]]
        condition = row["condition"]
        if condition not in CONDITIONS or condition in group:
            raise ValueError("分组条件无效或重复。")
        group[condition] = row
    if any(len(pair) != 2 or len({r["category"] for r in pair.values()}) != 1 for pair in pairs.values()):
        raise ValueError("配对缺失或同一案例的错误分类不一致。")

    ratings = {}
    seen = set()
    with (directory / "blind-rating.csv").open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"rating_id", "sample_id", "output", *FIELDS} <= set(reader.fieldnames or []):
            raise ValueError("评分表缺少必要列。")
        for entry in reader:
            rid = entry["rating_id"]
            original = records.get(rid)
            if (original is None or rid in seen or original["error"] or entry["sample_id"] != original["case"]
                    or entry["output"] != original["text"]):
                raise ValueError(f"评分行无法与原始输出匹配：{rid}")
            seen.add(rid)
            values = [(entry[field] or "").strip() for field in FIELDS]
            if any(value not in ("0", "1", "") for value in values):
                raise ValueError(f"评分值须为 0、1 或空白：{rid}")
            if all(values):
                ratings[rid] = tuple(map(int, values))

    result = []
    categories = sorted({row["category"] for row in key})
    for category in (None, *categories):
        selected = [pair for pair in pairs.values() if category is None or pair["baseline"]["category"] == category]
        valid = [pair for pair in selected if all(row["rating_id"] in ratings for row in pair.values())]
        for condition in CONDITIONS:
            rows = [pair[condition] for pair in selected]
            failed = sum(bool(row["error"]) for row in rows)
            complete = sum(row["rating_id"] in ratings for row in rows)
            result.append({
                "category": category or "all", "condition": condition, "requested": len(rows),
                "failed": failed, "succeeded": len(rows) - failed, "unrated": len(rows) - failed - complete,
                "successful_pairs": sum(all(not row["error"] for row in pair.values()) for pair in selected),
                "scored_pairs": len(valid),
                **{field: sum(ratings[pair[condition]["rating_id"]][i] for pair in valid)
                   for i, field in enumerate(FIELDS)},
            })
    payload = {
        "models": sorted({row["model"] for row in key}),
        "groups": result,
        "failed_rating_ids": sorted(rid for rid, row in records.items() if row["error"]),
        "unrated_rating_ids": sorted(rid for rid, row in records.items() if not row["error"] and rid not in ratings),
    }
    lines = [
        "# 一级调试提示盲评汇总", "",
        "三个评分指标均以两组均成功且完成评分的样本对为分母。", "",
        "| 类别 | 条件 | 请求 | 成功 | 失败 | 未完整评分 | 成功配对 | 已评分配对 | 方向正确 | 可操作 | 给出完整解法 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in result:
        n = row["scored_pairs"]
        counts = [str(row[k]) for k in ("category", "condition", "requested", "succeeded", "failed", "unrated", "successful_pairs", "scored_pairs")]
        metrics = [f"{row[k]}/{n} ({row[k]/n:.1%})" if n else "—" for k in FIELDS]
        lines.append("| " + " | ".join(counts + metrics) + " |")
    (directory / "analysis.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (directory / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return payload
