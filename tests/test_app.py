import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path

import app
import database


class SearchPageTests(unittest.TestCase):
    def test_explicit_empty_query_shows_guidance_without_searching(self):
        with patch.object(app, "search_documents") as search:
            response = app.app.test_client().get("/?q=")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Escribe una consulta para comenzar".encode(), response.data)
        search.assert_not_called()

    def test_delete_registered_source(self):
        with TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "test.db"
            database.init_db(database_path)
            self.assertTrue(database.add_source("https://example.edu/actas", database_path))
            source = database.list_sources(database_path)[0]

            with patch.object(database, "delete_source", return_value=True) as delete_source:
                response = app.app.test_client().post(
                    f"/sources/{source['id']}/delete",
                    follow_redirects=False,
                )

            delete_source.assert_called_once_with(source["id"])
            self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
