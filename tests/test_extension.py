"""用虚拟门店和二维向量检验食材证据与七种排序，不运行模型。"""
import unittest

from src import recommend as rec


def sample(code, dish, **fields):
    return {**dict(id=code, dish=dish, type='湘菜', heat=1, price=25, taste='鲜香'), **fields}


def request(shops, text, kind='不限'):
    exp = dict(kind=kind, flavor='模型另写的牛肉和虾')
    features = rec.features(text, exp, [1, 0], [0, 1], shops, [[.8, .6]] * len(shops))
    return dict(text=text, features=features, heat=1, budget=50, exp=exp)


class FoodTest(unittest.TestCase):
    def test_directional_rules_and_repeated_mentions(self):
        dried = sample('X', '凉拌香干')
        for cue, expected in [('豆制品', ['豆制品']), ('豆腐', []), ('豆干豆干', ['豆干'])]:
            self.assertEqual(rec.menu_matches(rec.requested_foods(cue), dried), expected)
        self.assertEqual(rec.requested_foods('凤爪和鸡脚'), ['鸡爪'])

    def test_similar_names_do_not_substitute_ingredients(self):
        for cue, menu in [('鱼', '鱼香茄子'), ('豆腐', '凉拌米豆腐'), ('鸡肉', '蒸鸡蛋'),
                          ('牛肉', '牛蛙'), ('鸡肉', '素鸡'), ('水产', '酥松小贝')]:
            with self.subTest(cue=cue, menu=menu):
                self.assertFalse(rec.menu_matches(rec.requested_foods(cue), sample('X', menu)))

    def test_simple_negation_is_not_a_positive_cue(self):
        self.assertEqual(rec.requested_foods('不吃虾，想吃牛腩'), ['牛肉'])
        self.assertEqual(rec.requested_foods('花生过敏，别加蒜蓉'), [])
        self.assertEqual(rec.requested_foods('不想吃鱼，改吃排骨'), ['排骨'])

    def test_only_use_query_and_menu_evidence(self):
        shops = [sample('X', '冬瓜汤', name='牛肉大虾店', taste='大虾风味')]
        f = request(shops, '虾')['features']['X']
        self.assertEqual(f['wanted'], ['虾'])
        self.assertEqual(f['found'], [])

    def test_multi_concept_credit(self):
        shops = [sample('X', '蒜泥白肉'), sample('Y', '蒜蓉烤扇贝'), sample('Z', '葱花饼')]
        q = request(shops, '海鲜加蒜末')
        ranked = rec.rank(shops, q)
        self.assertEqual([(r['id'], r['parts'][3]) for r in ranked],
                         [('Y', 10), ('X', 5), ('Z', 0)])
        self.assertEqual(q['features']['Y']['found'], ['海鲜', '蒜'])
        self.assertEqual([r['parts'][3] for r in rec.rank(shops, q, '原融合')], [10, 10, 10])
        self.assertTrue(all(abs(r['score'] - sum(r['parts'])) < 1e-6 for r in ranked))

    def test_no_rule_uses_original_category_score(self):
        shops = [sample('A', '糖油粑粑', type='小吃'), sample('B', '清炒冬瓜')]
        q = request(shops, '想试试清淡风味', '小吃')
        self.assertFalse(q['features']['A']['wanted'])
        self.assertEqual(rec.rank(shops, q), rec.rank(shops, q, '原融合'))

    def test_food_bonus_never_breaks_filter_or_dominates_semantics(self):
        shops = [sample('A', '牛肉', price=51), sample('B', '牛肉', heat=2),
                 sample('C', '牛肉'), sample('D', '炒豆芽')]
        q = request(shops, '牛肉')
        q['features']['C'].update(plain=0, rich=0)
        q['features']['D'].update(plain=1, rich=1)
        self.assertEqual([r['id'] for r in rec.rank(shops, q)], ['D', 'C'])
        for method in rec.METHODS:
            hits = rec.rank(shops, q, method)
            self.assertEqual({r['id'] for r in hits}, {'C', 'D'})
            for r in hits:
                self.assertAlmostEqual(r['score'], sum(r['parts']), places=5)

    def test_label_cannot_affect_any_ranker(self):
        shops = [sample('A', '肉末豆腐'), sample('B', '酸汤鱼片')]
        q = request(shops, '河鲜')
        for method in rec.METHODS:
            self.assertEqual(rec.rank(shops, {**q, 'gold': ['A']}, method),
                             rec.rank(shops, {**q, 'gold': ['B']}, method))


if __name__ == '__main__':
    unittest.main()
