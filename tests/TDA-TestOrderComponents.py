"""Checks physical requirements of sales shortcuts and direct sales."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('components', Path(__file__).resolve().parents[1] / 'src' / 'TDA-OrderComponents.py')
components = importlib.util.module_from_spec(spec)
spec.loader.exec_module(components)


class OrderComponentsTests(unittest.TestCase):
    def test_assortment_and_direct_order_are_added_without_alternates(self):
        bom = {'KIT': [('FIR', 1, 'EACH', 0), ('ORNAMENT', 10, 'EACH', 0),
                       ('SPRUCE', 1, 'EACH', 1)]}
        actual = components.required_items(
            [{'productId': 'KIT', 'quantity': 2}, {'productId': 'FIR', 'quantity': 3}],
            lambda product: bom.get(product, []))
        self.assertEqual(actual, [{'productId': 'FIR', 'quantity': '5', 'unit': 'EACH'},
                                  {'productId': 'ORNAMENT', 'quantity': '20', 'unit': 'EACH'}])

    def test_nested_bom_quantities_are_multiplied(self):
        bom = {'KIT': [('SUBKIT', 2, 'EACH', 0)], 'SUBKIT': [('FIR', 3, 'EACH', 0)]}
        self.assertEqual(components.required_items([{'productId': 'KIT', 'quantity': 2}], lambda p: bom.get(p, [])),
                         [{'productId': 'FIR', 'quantity': '12', 'unit': 'EACH'}])

    def test_cyclic_bom_is_rejected(self):
        bom = {'KIT': [('SUBKIT', 1, 'EACH', 0)], 'SUBKIT': [('KIT', 1, 'EACH', 0)]}
        with self.assertRaisesRegex(ValueError, 'Cyclic BOM'):
            components.required_items([{'productId': 'KIT', 'quantity': 1}], lambda p: bom.get(p, []))


if __name__ == '__main__':
    unittest.main()
