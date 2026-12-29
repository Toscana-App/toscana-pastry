import unittest

from changed_areas import AREAS, areas_to_run


class ChangedAreasTest(unittest.TestCase):
    def test_a_change_inside_one_area_runs_only_that_area(self):
        for area in AREAS:
            with self.subTest(area=area):
                self.assertEqual(areas_to_run([f"{area}/src/file"]), {area})

    def test_docs_and_board_run_nothing(self):
        paths = ["docs/specs/security.md", "odd/tasks/x.md", "kanvas.json", "AGENTS.md"]
        self.assertEqual(areas_to_run(paths), set())

    def test_changes_in_two_areas_run_both(self):
        paths = ["backend/src/main.py", "frontend/src/app/page.tsx", "docs/a.md"]
        self.assertEqual(areas_to_run(paths), {"backend", "frontend"})

    def test_git_hooks_run_the_backend_suite_that_tests_them(self):
        self.assertEqual(areas_to_run([".githooks/pre-commit"]), {"backend"})

    def test_a_workflow_change_runs_everything(self):
        self.assertEqual(areas_to_run([".github/workflows/ci.yml"]), set(AREAS))

    def test_an_unknown_path_runs_everything(self):
        self.assertEqual(areas_to_run(["docs/a.md", "new_service/main.py"]), set(AREAS))

    def test_a_markdown_file_inside_an_area_still_runs_it(self):
        self.assertEqual(areas_to_run(["frontend/AGENTS.md"]), {"frontend"})

    def test_an_empty_change_list_runs_everything(self):
        self.assertEqual(areas_to_run([]), set(AREAS))


if __name__ == "__main__":
    unittest.main()
