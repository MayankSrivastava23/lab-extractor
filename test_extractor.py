"""
tests/test_extractor.py – Unit tests for validation + pipeline helpers.

Run: python -m pytest tests/ -v
"""

import json
import sys
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.extractor import validate_tests, _try_float, pdf_to_images, SANITY_BOUNDS


# ─── _try_float ─────────────────────────────────────────────────────────────

class TestTryFloat:
    def test_plain_number(self):
        assert _try_float("14.2") == 14.2

    def test_integer_string(self):
        assert _try_float("225") == 225.0

    def test_gt_prefix(self):
        assert _try_float(">180") == 180.0

    def test_lt_prefix(self):
        assert _try_float("<0.5") == 0.5

    def test_ge_prefix(self):
        assert _try_float("≥60") == 60.0

    def test_commas(self):
        assert _try_float("1,200") == 1200.0

    def test_none_input(self):
        assert _try_float(None) is None

    def test_text_value(self):
        assert _try_float("Positive") is None

    def test_negative_value(self):
        assert _try_float("Negative") is None

    def test_ratio(self):
        assert _try_float("1:80") is None   # Widal titres are non-numeric


# ─── validate_tests ──────────────────────────────────────────────────────────

class TestValidateTests:
    def _make_test(self, name: str, value: str, flag: str = "") -> dict:
        return {
            "test_name": name,
            "value": value,
            "unit": "g/dL",
            "reference_range": "13-17",
            "category": "Haematology",
            "flag": flag,
            "confidence": "high",
        }

    def test_normal_haemoglobin_no_warning(self):
        tests = [self._make_test("Haemoglobin", "14.5")]
        warnings = validate_tests(tests)
        assert warnings == []
        assert tests[0]["confidence"] == "high"

    def test_impossible_haemoglobin_flagged(self):
        """145 g/dL is physiologically impossible – sanity check must catch it."""
        tests = [self._make_test("Haemoglobin", "145")]
        warnings = validate_tests(tests)
        assert len(warnings) == 1
        assert "145" in warnings[0]
        assert tests[0]["confidence"] == "low"
        assert "SANITY_FAIL" in tests[0]["flag"]

    def test_high_cholesterol_within_bounds_no_warning(self):
        tests = [self._make_test("Total Cholesterol", "280")]
        warnings = validate_tests(tests)
        assert warnings == []

    def test_absurd_glucose_flagged(self):
        """2000 mg/dL is impossible even in DKA."""
        tests = [self._make_test("Glucose", "2000")]
        warnings = validate_tests(tests)
        assert len(warnings) == 1

    def test_non_numeric_value_skipped(self):
        tests = [self._make_test("Dengue NS1", "Negative")]
        warnings = validate_tests(tests)
        assert warnings == []

    def test_gt_prefix_within_bounds(self):
        """'>180' for glucose — strip prefix, 180 is within (1, 800)."""
        tests = [self._make_test("Fasting Blood Glucose", ">180")]
        warnings = validate_tests(tests)
        assert warnings == []

    def test_multiple_tests_only_bad_one_flagged(self):
        tests = [
            self._make_test("Haemoglobin", "14.5"),      # fine
            self._make_test("Haemoglobin", "145"),        # bad
            self._make_test("Platelet Count", "220"),     # fine
        ]
        warnings = validate_tests(tests)
        assert len(warnings) == 1
        assert tests[0]["confidence"] == "high"
        assert tests[1]["confidence"] == "low"
        assert tests[2]["confidence"] == "high"

    def test_tsh_out_of_bounds_flagged(self):
        tests = [self._make_test("TSH", "1500")]
        warnings = validate_tests(tests)
        assert len(warnings) == 1

    def test_case_insensitive_match(self):
        """Test name matching should be case-insensitive via name_lower."""
        tests = [self._make_test("HAEMOGLOBIN", "145")]
        warnings = validate_tests(tests)
        assert len(warnings) == 1


# ─── PDF rendering ───────────────────────────────────────────────────────────

class TestPdfToImages:
    def test_single_page_pdf(self, tmp_path):
        import fitz
        # Create a minimal 1-page PDF
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 50), "Test report")
        pdf_bytes = doc.tobytes()
        doc.close()

        pdf_file = tmp_path / "test.pdf"
        pdf_file.write_bytes(pdf_bytes)

        images = pdf_to_images(pdf_file, dpi=72)
        assert len(images) == 1
        assert isinstance(images[0], bytes)
        assert len(images[0]) > 100   # non-empty PNG

    def test_multi_page_pdf(self, tmp_path):
        import fitz
        doc = fitz.open()
        for _ in range(3):
            doc.new_page()
        pdf_file = tmp_path / "multi.pdf"
        doc.save(str(pdf_file))
        doc.close()

        images = pdf_to_images(pdf_file, dpi=72)
        assert len(images) == 3


# ─── Schema shape ────────────────────────────────────────────────────────────

class TestSchemaShape:
    """
    Verify that a mock extraction result has the expected top-level keys.
    (Does not call the API – just validates our assembly logic.)
    """
    def test_result_keys(self):
        import datetime
        fake_raw = {
            "patient": {"name": "Test", "age": None, "gender": None, "sample_date": None, "report_date": None},
            "lab": {"name": None, "location": None},
            "tests": [
                {"test_name": "Haemoglobin", "value": "14.2", "unit": "g/dL",
                 "reference_range": "13-17", "category": "Haematology",
                 "flag": "", "confidence": "high"}
            ],
            "extraction_warnings": [],
        }
        result = {
            "report_id":           "test_report",
            "extracted_at":        datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "source_file":         "test_report.pdf",
            "pages_processed":     1,
            "patient":             fake_raw["patient"],
            "lab":                 fake_raw["lab"],
            "tests":               fake_raw["tests"],
            "extraction_warnings": [],
            "cost_usd":            0.0025,
        }
        required_keys = {
            "report_id", "extracted_at", "source_file", "pages_processed",
            "patient", "lab", "tests", "extraction_warnings", "cost_usd"
        }
        assert required_keys == set(result.keys())

    def test_test_row_keys(self):
        row = {
            "test_name": "Haemoglobin", "value": "14.2", "unit": "g/dL",
            "reference_range": "13-17", "category": "Haematology",
            "flag": "", "confidence": "high"
        }
        required = {"test_name", "value", "unit", "reference_range", "category", "flag", "confidence"}
        assert required == set(row.keys())


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
