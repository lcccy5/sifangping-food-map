"""用虚构条目检查网页字段和人工记录是否严格分开。"""
import unittest
from web_review import match, reviewed

class WebReviewTest(unittest.TestCase):
    def setUp(self):
        self.shop = dict(id='01', name='示例茶铺(东街店)', address='示例路2号',
                         price=15, url='https://example.org/a')
        self.page = dict(id='01', name='示例茶铺（东街店）', address='示例路 2 号',
                         averagePrice=15, url='https://example.org/a')
        self.row = {'编号':'01','门店':self.shop['name'],'资料地址':'示例路2号',
                    '参考人均':'15','主来源':self.shop['url'],'人工地址核验':'一致',
                    '人工价格核验':'一致','证据编号或链接':self.shop['url'],'核验日期':'2020-05-01'}

    def test_web_match_does_not_fill_in_manual_record(self):
        self.assertEqual(match(self.shop,self.page), (True,True,True))
        self.assertFalse(reviewed(self.shop,None))
        self.assertFalse(reviewed(self.shop,{**self.row,'人工价格核验':'待核'}))

    def test_proof_date(self):
        self.assertTrue(reviewed(self.shop,self.row))
        for key,value in [('证据编号或链接',''),('核验日期','没有日期'),('核验日期','2999-01-01')]:
            self.assertFalse(reviewed(self.shop,{**self.row,key:value}))

    def test_source_change_requires_fresh_check(self):
        for key,value in [('price',18),('name','示例茶铺(西街店)'),('address','示例路3号'),('url','https://example.org/b')]:
            self.assertFalse(reviewed({**self.shop,key:value},self.row))

    def test_keep_differences(self):
        self.assertEqual(match(self.shop,{**self.page,'averagePrice':11}), (True,True,False))
        self.assertEqual(match(self.shop,{**self.page,'address':'示例路12号'}), (True,False,True))
        self.assertFalse(match(self.shop,{**self.page,'name':'示例茶铺(西街店)'})[0])

if __name__=='__main__':
    unittest.main()
