import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

import database
from indexer import normalize_text
from search import _best_page_match, search_documents


class SearchMatchingTests(unittest.TestCase):
    def test_delete_source_removes_only_the_registered_source(self):
        with TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "test.db"
            database.init_db(database_path)
            self.assertTrue(database.add_source("https://example.edu/actas", database_path))
            source = database.list_sources(database_path)[0]

            self.assertTrue(database.delete_source(source["id"], database_path))
            self.assertFalse(database.delete_source(source["id"], database_path))
            self.assertEqual(database.list_sources(database_path), [])

    def test_exact_phrase_scores_above_typo(self):
        exact_score, exact_excerpt = _best_page_match(
            "El consejo aprobó el presupuesto anual para la facultad.",
            "aprobo el presupuesto",
        )
        typo_score, _ = _best_page_match(
            "El consejo aprobó el presupuesto anual para la facultad.",
            "aprobo el presupuetso",
        )

        self.assertGreater(exact_score, typo_score)
        self.assertIn("aprobó el presupuesto", exact_excerpt)

    def test_empty_page_has_no_match(self):
        score, excerpt = _best_page_match("", "acta")

        self.assertEqual(score, 0)
        self.assertEqual(excerpt, "")

    def test_search_reads_persisted_page_and_source_metadata(self):
        with TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "test.db"
            database.init_db(database_path)
            self.assertTrue(database.add_source("https://example.edu/actas", database_path))
            self.assertFalse(database.add_source("https://example.edu/actas", database_path))
            document_id = database.save_document(
                original_url="https://example.edu/files/acta.pdf",
                source_url="https://example.edu/actas",
                link_text="SESIÓN 047",
                original_filename="acta.pdf",
                local_path="storage/pdfs/acta.pdf",
                sha256="sample-hash",
                database_path=database_path,
            )
            text = "El consejo aprobó el presupuesto anual."
            database.save_pages(
                document_id,
                [(1, text, normalize_text(text))],
                None,
                database_path,
            )

            results = search_documents("presupuetso anual", database_path)

            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["title"], "SESIÓN 047")
            self.assertEqual(results[0]["url"], "https://example.edu/files/acta.pdf")
            self.assertIn("presupuesto anual", results[0]["excerpt"])


if __name__ == "__main__":
    unittest.main()
