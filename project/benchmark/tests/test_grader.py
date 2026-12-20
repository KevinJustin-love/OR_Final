import copy
import json
import unittest
from unittest.mock import patch

from benchmark import grader
from benchmark.cases import load_cases, reference_model


class ModelGradingTests(unittest.TestCase):
    def setUp(self):
        self.reference = {
            "variable_ids": ["x", "y"],
            "c": [1, 2],
            "A_ub": [[1, 0], [0, 1]],
            "b_ub": [3, 4],
            "A_eq": [[1, 1]],
            "b_eq": [4],
        }
        reference = patch.object(grader, "reference_model", return_value=self.reference)
        reference.start()
        self.addCleanup(reference.stop)

    def test_scaled_and_reordered_matrix_covers_all_rows(self):
        candidate = {
            "variable_ids": ["y", "x"],
            "c": [2, 1],
            "A_ub": [[2, 0], [0, 3]],
            "b_ub": [8, 9],
            "A_eq": [[-3, -3]],
            "b_eq": [-12],
        }
        score = grader.grade_model({}, json.dumps({"model": candidate}))
        self.assertEqual(score["model"], candidate)
        self.assertTrue(score["strict_row_coverage"])
        self.assertTrue(score["mathematically_equivalent"])
        self.assertTrue(score["passed"])

    def test_omitting_a_redundant_row_preserves_mathematical_equivalence(self):
        candidate = copy.deepcopy(self.reference)
        del candidate["A_ub"][1], candidate["b_ub"][1]
        score = grader.grade_model({}, candidate)
        self.assertFalse(score["strict_row_coverage"])
        self.assertFalse(score["passed"])
        self.assertTrue(score["mathematically_equivalent"])

    def test_two_opposite_inequalities_can_express_a_reference_equality(self):
        candidate = copy.deepcopy(self.reference)
        candidate["A_ub"].extend([[1, 1], [-1, -1]])
        candidate["b_ub"].extend([4, -4])
        candidate["A_eq"] = []
        candidate["b_eq"] = []
        score = grader.grade_model({}, candidate)
        self.assertFalse(score["strict_row_coverage"])
        self.assertTrue(score["mathematically_equivalent"])

    def test_checking_both_directions_detects_tighter_and_looser_models(self):
        candidate = copy.deepcopy(self.reference)
        candidate["A_ub"].append([1, 0])
        candidate["b_ub"].append(2)
        tighter = grader.grade_model({}, candidate)
        self.assertTrue(tighter["strict_row_coverage"])
        self.assertFalse(tighter["mathematically_equivalent"])
        self.assertFalse(tighter["details"]["reference_contained_in_answer"]["passed"])
        self.assertTrue(tighter["details"]["answer_contained_in_reference"]["passed"])

        candidate = copy.deepcopy(self.reference)
        del candidate["A_ub"][0], candidate["b_ub"][0]
        looser = grader.grade_model({}, candidate)
        self.assertFalse(looser["mathematically_equivalent"])
        self.assertTrue(looser["details"]["reference_contained_in_answer"]["passed"])
        self.assertFalse(looser["details"]["answer_contained_in_reference"]["passed"])

    def test_objectives_are_compared_over_the_domain_not_only_at_the_optimum(self):
        candidate = copy.deepcopy(self.reference)
        candidate["c"] = [2, 2]
        candidate["A_eq"].append([1, 0])
        candidate["b_eq"].append(0)
        self.reference["A_eq"].append([1, 0])
        self.reference["b_eq"].append(0)
        same_values = grader.grade_model({}, candidate)
        self.assertFalse(same_values["objective_coefficients_match"])
        self.assertTrue(same_values["mathematically_equivalent"])

        self.reference["A_eq"].pop()
        self.reference["b_eq"].pop()
        candidate["A_eq"].pop()
        candidate["b_eq"].pop()
        candidate["c"] = [0, 5]
        self.assertEqual(grader.solve_matrix(candidate)["objective"], 5)
        self.assertEqual(grader.solve_matrix(self.reference)["objective"], 5)
        different_values = grader.grade_model({}, candidate)
        self.assertFalse(different_values["mathematically_equivalent"])
        self.assertGreater(different_values["details"]["objective_difference_range"][1], 0)

    def test_stop_reason_remains_distinct_from_json_validity(self):
        truncated = grader.grade_model({}, '{"model":', stop_reason="truncated")
        self.assertEqual(truncated["answer_status"], "truncated")
        self.assertFalse(truncated["format_valid"])
        self.assertIsNone(truncated["model"])

        for reason in ("timeout", "provider_error", "tools_used", "no_answer"):
            result = grader.grade_model({}, self.reference, stop_reason=reason)
            self.assertEqual(result["answer_status"], reason)
            self.assertTrue(result["format_valid"])
            self.assertFalse(result["answer_complete"])
            self.assertFalse(result["passed"])

        malformed = grader.grade_model({}, '{"model":', stop_reason="completed")
        self.assertEqual(malformed["answer_status"], "invalid_format")
        self.assertFalse(malformed["format_valid"])

    def test_rejects_duplicate_keys_and_nonfinite_matrix_coefficients(self):
        duplicate = grader.grade_model({}, '{"c":[0],"c":[1]}')
        self.assertIn("duplicate JSON key", duplicate["reasons"][0])
        candidate = copy.deepcopy(self.reference)
        candidate["c"][0] = float("inf")
        nonfinite = grader.grade_model({}, candidate)
        self.assertFalse(nonfinite["format_valid"])
        self.assertIsNone(nonfinite["model"])


class CaseSolutionTests(unittest.TestCase):
    def test_reference_results_pass_business_grading_and_serialize(self):
        for key, case in load_cases().items():
            with self.subTest(case=key):
                matrix = reference_model(case)
                model_grade = grader.grade_model(case, matrix)
                self.assertTrue(model_grade["passed"])
                solved = grader.solve_matrix(matrix)
                score = grader.grade_solution(case, json.dumps({"solution": solved}), model=matrix)
                self.assertTrue(score["passed"])
                self.assertTrue(score["consistent_with_matrix"])
                self.assertEqual(score["solution_status"], case["reference"]["status"])
                json.dumps([model_grade, score], allow_nan=False)

    def test_infeasible_submitted_matrix_is_distinct_from_business_infeasibility(self):
        case = next(case for case in load_cases().values() if case["reference"]["status"] == "optimal")
        matrix = reference_model(case)
        matrix["A_ub"].append([1] + [0] * (len(matrix["c"]) - 1))
        matrix["b_ub"].append(-1)
        solved = grader.solve_matrix(matrix)
        self.assertEqual(solved["status"], "infeasible")
        score = grader.grade_solution(case, solved, model=matrix)
        self.assertEqual(score["matrix_status"], "infeasible")
        self.assertEqual(score["reference_status"], "optimal")
        self.assertTrue(score["consistent_with_matrix"])
        self.assertFalse(score["passed"])

    def test_missing_claimed_objective_and_wrong_objective_are_distinct(self):
        case = next(case for case in load_cases().values() if case["reference"]["status"] == "optimal")
        solved = grader.solve_matrix(reference_model(case))
        no_objective = dict(solved, objective=None)
        malformed = grader.grade_solution(case, no_objective)
        self.assertEqual(malformed["answer_status"], "invalid_format")
        self.assertIsNone(malformed["objective_error"])
        self.assertIn("objective", malformed["reasons"][0])

        score = grader.grade_solution(case, dict(solved, objective=solved["objective"] + 1))
        self.assertTrue(score["format_valid"])
        self.assertTrue(score["business_check"]["passed"])
        self.assertAlmostEqual(score["objective_error"], 0)
        self.assertAlmostEqual(score["claimed_objective_error"], 1)
        self.assertFalse(score["passed"])


if __name__ == "__main__":
    unittest.main()
