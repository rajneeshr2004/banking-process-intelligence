import unittest,csv,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data/dashboard_ready"
def rows(name):
    with (DATA/name).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))
class ReleaseTests(unittest.TestCase):
    def test_application_totals(self):
        self.assertEqual(sum(int(r["applications"]) for r in rows("application_outcome_cube.csv")),31509)
    def test_task_counts(self):
        r=rows("workflow_duration_by_activity.csv")
        self.assertEqual(sum(int(x["total_inferred_task_instances"]) for x in r),149104)
        self.assertEqual(sum(int(x["unclosed_task_instances"]) for x in r),174)
    def test_lifecycle_count(self):
        self.assertEqual(sum(int(r["transition_count"]) for r in rows("workflow_transition_overall.csv")),619719)
    def test_model_definitions(self):
        r=rows("regression_robustness_comparison.csv")
        self.assertEqual({x["definition"] for x in r},{"original","strict","one_second"})
        self.assertTrue(all(x["model_converged"].lower()=="true" for x in r))
    def test_metadata_rows(self):
        meta=json.loads((DATA/"metadata.json").read_text(encoding="utf-8"))
        for name,info in meta["tables"].items():
            with self.subTest(table=name): self.assertEqual(len(rows(name)),info["rows"])
if __name__=="__main__": unittest.main()
