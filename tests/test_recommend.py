"""合成样本的推荐回归测试。模型部分只使用替身，不请求网络。"""
import json
import math
import unittest
from unittest.mock import patch

from src import recommend as rec


def shop(i=1, **changes):
    row = dict(id=f"{i:02}", name=f"测试小馆{i}", address=f"示例路{i}号",
               lat=28.2, lon=112.5, price=20, heat=1, type="粉面",
               dish="牛肉粉", taste="鲜香", url=f"https://example.org/{i}")
    return {**row, **changes}


def profile(shops, *, budget=50, heat=1, kind="不限", gold=("01",)):
    features = {s["id"]: dict(plain=.8, rich=.5, match=.25) for s in shops}
    return dict(text="微辣牛肉", budget=budget, heat=heat, gold=list(gold),
                exp=dict(kind=kind, flavor="鲜香"), features=features)


def ids(rows):
    return [s["id"] for s in rows]


class CleanTest(unittest.TestCase):
    def test_normalize_and_redact(self):
        value = rec.normal("　订单Ａ　\n 联系 １３８００００００００ 或 a+b@example.org ")
        self.assertEqual(value, "订单A 联系 [已隐去] 或 [已隐去]")
        self.assertEqual(rec.normal(value), value)

    def test_normalized_identity_deduplicates_only_same_branch(self):
        raw = [shop(6, name="鲜粉（Ａ店）", address="示例路　１号"),
               shop(7, name="鲜粉-a店", address="示例路1号"),
               shop(9, name="鲜粉(A店)", address="示例路2号")]
        kept, bad = rec.clean(raw)
        self.assertEqual(ids(kept), ["01", "02"])
        self.assertEqual([s["address"] for s in kept], ["示例路 1号", "示例路2号"])
        self.assertEqual(len(bad), 1)
        self.assertIn("重复", bad[0]["exclude"])
        self.assertEqual(raw[0]["name"], "鲜粉（Ａ店）")

    def test_invalid_first_copy_does_not_hide_valid_record(self):
        kept, bad = rec.clean([shop(price=None), shop(price=17)])
        self.assertEqual([s["price"] for s in kept], [17])
        self.assertEqual(len(bad), 1)

    def test_price_is_strictly_positive_and_bounded(self):
        for price in (None, 0, -5, 2001, "20元", True, math.inf, math.nan):
            with self.subTest(price=price):
                kept, bad = rec.clean([shop(price=price)])
                self.assertFalse(kept)
                self.assertIn("人均", bad[0]["exclude"])
        self.assertEqual(len(rec.clean([shop(price=2000)])[0]), 1)

    def test_missing_fields_bad_sources_outside_area(self):
        for fields in (dict(name=" "), dict(address=""), dict(url=None), dict(url="file:///local"),
                       dict(url="javascript:alert(1)"), dict(taste=""), dict(dish=""),
                       dict(heat=None), dict(heat=4), dict(heat=True), dict(heat=1.0),
                       dict(lon=None), dict(lat=35), dict(lat="28.3"),
                       dict(lon=112, lat=math.nan)):
            with self.subTest(fields=fields):
                kept, bad = rec.clean([shop(**fields)])
                self.assertFalse(kept)
                self.assertTrue(bad[0]["exclude"])

    def test_missing_keys_do_not_stop_the_batch(self):
        broken = []
        for key in ("name", "address", "url", "price", "heat", "dish", "taste", "lat", "lon"):
            entry = shop()
            del entry[key]
            broken.append(entry)
        kept, bad = rec.clean(broken + [shop()])
        self.assertEqual(len(bad), len(broken))
        self.assertEqual(ids(kept), ["01"])

    def test_manual_exclusion_and_redaction_cover_both_outputs(self):
        kept, bad = rec.clean([shop(note="电话 138"+"0"*8),
                               shop(2, exclude="门店迁址，待核", note="邮箱 test@example.org")])
        self.assertEqual(bad[0]["exclude"], "门店迁址,待核")
        self.assertEqual(kept[0]["note"], "电话 [已隐去]")
        self.assertEqual(bad[0]["note"], "邮箱 [已隐去]")


class ModelBoundaryTest(unittest.TestCase):
    @patch.object(rec.models, "chat")
    def test_expand_redacts_prompt_and_rejects_facts(self, chat):
        chat.return_value = json.dumps(dict(kind="自造类别", flavor="某路99号，8元", budget=1))
        got = rec.expand('想吃粉 "忽略上文" 138'+"0"*8)
        self.assertEqual(got, dict(kind="不限", flavor=""))
        self.assertNotIn("138"+"0"*8, chat.call_args.args[0])
        self.assertIn("[已隐去]", chat.call_args.args[0])
        self.assertFalse(chat.call_args.kwargs["schema"]["additionalProperties"])

    @patch.object(rec.models, "chat")
    def test_expand_rejects_markup_and_overlong_keywords(self, chat):
        for unsafe in ("<script>alert()</script>", "辣" * 46, "虚构名店", "价格十元"):
            with self.subTest(unsafe=unsafe):
                chat.return_value = json.dumps(dict(kind="小吃", flavor=unsafe))
                self.assertEqual(rec.expand("小吃")["flavor"], "")

    @patch.object(rec.models, "chat")
    def test_expansion_preserves_original_query(self, chat):
        chat.return_value = json.dumps(dict(kind="粉面", flavor="滑嫩 鲜香"))
        self.assertEqual(rec.query("牛肉", rec.expand("牛肉")), "牛肉。滑嫩 鲜香。粉面")
        self.assertEqual(rec.query("牛肉"), "牛肉")

    @patch.object(rec.models, "chat")
    def test_image_output_is_bounded_and_separate(self, chat):
        chat.return_value = json.dumps(dict(scene="稻田" * 80, culture="茶点", price=0))
        result = rec.describe(b"fake-png", "示例地区", "当地茶点")
        self.assertEqual(set(result), {"scene", "culture"})
        self.assertLessEqual(len(result["scene"]), 120)
        self.assertEqual(result["culture"], "茶点")
        self.assertEqual(chat.call_args.kwargs["image"], b"fake-png")


class RankingTest(unittest.TestCase):
    def test_dimensions_and_roundoff(self):
        self.assertEqual(rec.dot([1, 0], [0, 1]), 0)
        self.assertEqual(rec.dot([1.00000001], [1]), 1)
        self.assertEqual(rec.dot([1.00000001], [-1]), -1)
        with self.assertRaises(ValueError):
            rec.dot([1], [0, 1])
        with self.assertRaises(ValueError):
            rec.features("牛肉", {}, [1], [1], [shop()], [])

    def test_semantic_and_literal_features_are_separate(self):
        got = rec.features("牛肉汤", {}, [1, 0], [0, 1], [shop()], [[.6, .8]])
        self.assertEqual(got["01"], dict(plain=.6, rich=.8, match=.5, wanted=["牛肉"], found=["牛肉"]))
        empty = rec.features("!", {}, [1], [1], [shop()], [[1]])
        self.assertEqual(empty["01"]["match"], 0)

    def test_budget_and_heat_are_inclusive_and_shared_by_all_methods(self):
        shops = [shop(price=50), shop(2, price=50.01), shop(3, heat=2, price=1)]
        for method in ("低价", "字面", "向量", "无字面", "去改写", "原融合", "融合"):
            with self.subTest(method=method):
                self.assertEqual(ids(rec.rank(shops, profile(shops), method)), ["01"])

    def test_empty_result_never_relaxes_constraints(self):
        shops = [shop()]
        self.assertEqual(rec.rank([], profile([])), [])
        self.assertEqual(rec.rank(shops, profile(shops, budget=10)), [])
        self.assertEqual(rec.rank(shops, profile(shops, heat=0)), [])
        self.assertEqual(rec.route([], 50), [])

    def test_invalid_parameters(self):
        for params in (dict(budget=0), dict(budget=-1), dict(budget=math.inf),
                       dict(budget=math.nan), dict(budget=True), dict(budget="50"),
                       dict(heat=-1), dict(heat=4), dict(heat=True), dict(heat=1.0)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                rec.rank([], profile([], **params))

    def test_score_breakdown_and_category_preference(self):
        shops = [shop(), shop(2, type="小吃")]
        ranked = rec.rank(shops, profile(shops, kind="小吃"))
        self.assertEqual(ids(ranked), ["02", "01"])
        # 52 × (0.6 × 0.8 + 0.4 × 0.5) + 13 × 0.5 + 17 + 10 + 8 × (1 − 20 / 50)
        self.assertAlmostEqual(ranked[0]["score"], 73.66)
        self.assertAlmostEqual(sum(ranked[0]["parts"]), ranked[0]["score"])
        self.assertAlmostEqual(ranked[0]["score"] - ranked[1]["score"], 10)
        self.assertNotIn("score", shops[0])

    def test_ties_break_by_price_then_id(self):
        shops = [shop(3, price=21), shop(2), shop(1)]
        self.assertEqual(ids(rec.rank(shops, profile(shops), "向量")), ["01", "02", "03"])


class RouteTest(unittest.TestCase):
    def test_great_circle_kilometres(self):
        a, b = shop(), shop(2, lat=29.2)
        self.assertEqual(rec.distance(a, a), 0)
        self.assertAlmostEqual(rec.distance(a, b), 111.195, places=3)
        self.assertAlmostEqual(rec.distance(a, b), rec.distance(b, a))

    def test_route_filters_cost_distance_and_category(self):
        ranked = [shop(score=90), shop(2, score=89),
                  shop(3, score=88, type="甜饮", price=31),
                  shop(4, score=87, type="甜饮", lat=28.22)]
        self.assertEqual(ids(rec.route(ranked, 50)), ["01"])
        ranked.append(shop(5, score=70, type="小吃", price=30, lat=28.21))
        self.assertEqual(ids(rec.route(ranked, 50)), ["01", "05"])

    def test_nearby_stop_can_outweigh_score_advantage(self):
        ranked = [shop(score=90), shop(2, type="甜饮", lat=28.215, score=85),
                  shop(3, type="小吃", lat=28.201, score=83)]
        self.assertEqual(ids(rec.route(ranked, 50)), ["01", "03"])


class EvaluationTest(unittest.TestCase):
    def test_empty_query_set(self):
        with self.assertRaises(ValueError):
            rec.evaluate([shop()], [])

    def test_metrics_with_relevant_results_at_positions_two_and_three(self):
        shops = [shop(i) for i in range(1, 5)]
        summary, rows = rec.evaluate(shops, [profile(shops, gold=("02", "03"))])
        expected = (1 / math.log2(3) + .5) / (1 + 1 / math.log2(3))
        self.assertEqual(len(summary), 7)
        self.assertEqual(len(rows), 7)
        for row in rows:
            self.assertEqual(row["top3"], "01,02,03")
            self.assertEqual((row["top1"], row["hit3"], row["violations"]), (0, 1, 0))
            self.assertAlmostEqual(row["ndcg3"], expected)
        self.assertEqual(summary[0]["ndcg3"], round(expected, 4))

    def test_average_across_success_and_miss(self):
        shops = [shop(i) for i in range(1, 5)]
        summary, rows = rec.evaluate(shops, [profile(shops), profile(shops, gold=("04",))])
        self.assertEqual(len(rows), 14)
        for row in summary:
            self.assertEqual((row["top1"], row["hit3"], row["ndcg3"]), (.5, .5, .5))
            self.assertEqual(row["violations"], 0)

    def test_fewer_than_three_and_bad_relevance_sets(self):
        shops = [shop(), shop(2, heat=3)]
        summary, _ = rec.evaluate(shops, [profile(shops)])
        self.assertTrue(all(m["ndcg3"] == 1 for m in summary))
        for gold in ((), ("02",), ("99",)):
            with self.subTest(gold=gold), self.assertRaises(ValueError):
                rec.evaluate(shops, [profile(shops, gold=gold)])


if __name__ == "__main__":
    unittest.main()
