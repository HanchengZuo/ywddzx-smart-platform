import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from pptx import Presentation
from pptx.util import Inches

import app
import non_oil_key_rules as rules
import non_oil_report_presentation as ppt
from ai_prompts import build_non_oil_key_issue_classification_prompt


class KeyRuleTests(unittest.TestCase):
    def test_manual_then_external_then_ai(self):
        policy = rules.defaults()
        policy['standards']['月度盘点'] = ['5018', '5018', '5019']
        policy['standards']['商品过期'] = ['5a000']
        policy['standards']['团购问题'] = ['5020']
        policy = rules.normalize(policy)
        self.assertEqual(policy['standards']['月度盘点'], ['5018', '5019'])
        rows = [{'id': n, 'standard_id': code} for n, code in enumerate(
            [5018, 5019, 3000005000, 5020, 5031], 1)]
        saved = {1: {'classification_source': 'manual', 'effective_category': '商品过期'},
                 2: {'classification_source': 'ai', 'effective_category': '重点商品'}}
        mapped = rules.effective_map(rows, saved, policy)
        self.assertEqual([mapped[i]['effective_category'] for i in range(1, 5)],
                         ['商品过期', '月度盘点', '商品过期', '团购问题'])
        pending = app.build_non_oil_key_issue_classification_context(rows, mapped)['issues']
        self.assertEqual([item['issue_id'] for item in pending], [5])
        self.assertEqual(rules.effective_map(rows, saved, rules.defaults()), saved)
        policy['standards']['团购问题'] = ['5019']
        with self.assertRaises(ValueError):
            rules.normalize(policy)

    def test_product_change_uses_new_prompt_and_fallback(self):
        policy = rules.defaults()
        policy['products'] = ['冷萃咖啡']
        prompt = build_non_oil_key_issue_classification_prompt(policy)
        self.assertIn('冷萃咖啡', prompt)
        self.assertNotIn('茅台', prompt)
        rows = [{'id': 1, 'description': '冷萃咖啡未陈列'}, {'id': 2, 'description': '茅台未陈列'}]
        self.assertFalse(rules.effective_map(rows, {1: {'classification_source': 'ai'}}, policy))
        ctx = {**policy, 'issues': [{'issue_id': row['id']} for row in rows]}
        decisions = app.build_non_oil_key_issue_classification_decisions(rows, ctx, None)
        self.assertEqual(decisions[1]['category'], '重点商品')
        self.assertEqual(decisions[2]['category'], app.NON_OIL_KEY_ISSUE_EXCLUDED)

    def test_crlf_and_legacy_copy(self):
        self.assertEqual(ppt._wrap_scope_cell('第一行\r\n第二行\r第三行_x000D_\n第四行', 4, 12),
                         ['第一行', '第二行', '第三行', '第四行'])
        with TemporaryDirectory() as directory:
            source = Path(directory) / 'source.pptx'
            target = Path(directory) / 'target.pptx'
            deck = Presentation()
            shape = deck.slides.add_slide(deck.slide_layouts[6]).shapes.add_textbox(
                Inches(1), Inches(1), Inches(4), Inches(3))
            shape.text = '抽盘如下：\r\n说明'
            deck.save(source)
            ppt.copy_existing_non_oil_presentation({'presentation': {'ppt_path': str(source)}}, target)
            with ZipFile(target) as z:
                self.assertNotIn(b'_x000D_', z.read('ppt/slides/slide1.xml'))
            self.assertEqual(Presentation(target).slides[0].shapes[0].text, '抽盘如下：\n说明')
