import unittest
from unittest.mock import patch

import app


class SearchPageTests(unittest.TestCase):
    def test_explicit_empty_query_shows_guidance_without_searching(self):
        with patch.object(app, "search_documents") as search:
            response = app.app.test_client().get("/?q=")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Escribe una consulta para comenzar".encode(), response.data)
        search.assert_not_called()


if __name__ == "__main__":
    unittest.main()
