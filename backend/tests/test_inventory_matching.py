import unittest

from src.modules.inventory.service import InventoryMatchingService


class InventoryMatchingServiceTests(unittest.TestCase):
    def test_matches_inventory_to_tenders_with_keyword_similarity(self) -> None:
        service = InventoryMatchingService()
        inventory_items = [
            {"name": "Industrial UPS", "description": "Power backup for offices", "quantity": 8},
            {"name": "Power Cable", "description": "Copper cable for electrical installations", "quantity": 100},
        ]
        tenders = [
            {"title": "Supply of industrial UPS", "description": "Procurement of UPS systems and cables"},
            {"title": "Water pump installation", "description": "Installation of water pumping equipment"},
        ]

        matches = service.match_items_to_tenders(inventory_items, tenders, top_k=5)

        self.assertTrue(matches)
        self.assertGreater(matches[0]["score"], 0.0)
        self.assertEqual(matches[0]["tender"]["title"], "Supply of industrial UPS")


if __name__ == "__main__":
    unittest.main()
