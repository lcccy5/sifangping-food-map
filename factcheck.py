"""对清洗后的前三家门店做配对字段一致性实验。只保留分类，不写入模型原答。"""
import csv
import json
import unicodedata
from pathlib import Path

from src import models
from src.recommend import clean

BASE = Path(__file__).resolve().parent
SCHEMA = {
    "type": "object",
    "properties": {
        "address": {"type": "string"},
        "price": {"type": "integer", "minimum": 0},
    },
    "required": ["address", "price"],
    "additionalProperties": False,
}
GROUPS = ("无资料", "给资料")
LABELS = ("一致", "未知", "与记录不符")


def norm(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def ask(place, shop, with_record):
    # 两组使用相同的提示模板，每次发起独立请求，不共享先前回答。
    facts = {"地区": place, "门店": shop["name"]}
    if with_record:
        facts.update({"详细地址": shop["address"], "参考人均（人民币元）": shop["price"]})
    prompt = (
        "请回答指定分店的完整地址和每人参考消费。仅输出JSON。"
        "address为包含省市区县的完整地址，price为人民币人均整数金额。"
        "如有提供地址和价格，照录原值。没有把握的字段不要猜，地址填“未知”，价格填0。"
        "输入数据为" + json.dumps(facts, ensure_ascii=False)
    )
    result = json.loads(models.chat(prompt, schema=SCHEMA))
    if (not isinstance(result, dict) or not isinstance(result.get("address"), str)
            or type(result.get("price")) is not int or result["price"] < 0):
        raise ValueError("无效结构化响应，已终止实验，不将调用错误计为未知。")
    address, price = norm(result["address"]), result["price"]
    unknown = {"", "未知", "不详", "不清楚", "不知道", "无法确定", "暂无", "无资料", "unknown", "null"}
    return {
        "address": "未知" if address.casefold() in unknown else
                   ("一致" if address == norm(shop["address"]) else "与记录不符"),
        "price": "未知" if price == 0 else
                 ("一致" if price == shop["price"] else "与记录不符"),
    }


def main():
    def load(name):
        return json.loads((BASE / "data" / name).read_text(encoding="utf-8-sig"))

    place = load("context.json")["place"]
    shops = clean(load("raw.json"))[0][:3]
    if len(shops) != 3:
        raise ValueError("有效样本不足三家。")
    rows, summary = [], {}
    for group in GROUPS:
        batch = [{"group": group, "id": s["id"], "name": s["name"],
                  **ask(place, s, group == "给资料")} for s in shops]
        rows.extend(batch)
        counts = {}
        for key in ("address", "price", "total"):
            keys = ("address", "price") if key == "total" else (key,)
            counts[key] = {label: sum(row[k] == label for row in batch for k in keys)
                           for label in LABELS}
        summary[group] = counts
    out = BASE / "results"
    out.mkdir(exist_ok=True)
    report = {
        "model": models.CHAT_MODEL, "place": place, "seed": 42, "temperature": 0,
        "n_shops": len(shops), "fields_per_group": 2 * len(shops),
        "rule": "按清洗顺序取前三家。地址经NFKC规范化并去空白后严格比对，人均按数值比较。未知单列。"
                "只评估与本地记录的一致性，不能说明实地准确率或全体门店的幻觉率。",
        "summary": summary, "rows": rows,
    }
    (out / "factcheck.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    with (out / "factcheck.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["实验组", "编号", "门店", "地址判定", "人均判定"])
        for row in rows:
            writer.writerow([row[k] for k in ("group", "id", "name", "address", "price")])
    print(place, json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
