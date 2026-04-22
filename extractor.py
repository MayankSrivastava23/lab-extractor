# """
# mera.health Lab Report Extractor
# Pipeline: File → Image(s) → Claude Vision → Structured JSON → Validation
# """

# import base64
# import json
# import os
# import sys
# import time
# from pathlib import Path
# from typing import Optional

# import anthropic
# import fitz  # PyMuPDF

# # ---------------------------------------------------------------------------
# # Schema
# # ---------------------------------------------------------------------------

# SCHEMA = {
#     "report_id": "str – unique identifier (filename stem)",
#     "extracted_at": "ISO-8601 timestamp",
#     "source_file": "str – original filename",
#     "pages_processed": "int",
#     "patient": {
#         "name": "str | null",
#         "age": "str | null",
#         "gender": "str | null",
#         "sample_date": "str | null",
#         "report_date": "str | null",
#     },
#     "lab": {
#         "name": "str | null",
#         "location": "str | null",
#     },
#     "tests": [
#         {
#             "test_name": "str",
#             "value": "str",        # keep as string; preserves '>' '<' prefixes
#             "unit": "str | null",
#             "reference_range": "str | null",
#             "category": "str | null",  # e.g. 'Haematology', 'Lipid Profile'
#             "flag": "str | null",      # 'H', 'L', 'HIGH', 'LOW', '*' etc.
#             "confidence": "high|medium|low",
#         }
#     ],
#     "extraction_warnings": ["str"],
#     "cost_usd": "float",
# }

# # ---------------------------------------------------------------------------
# # Physiological sanity bounds  (test_name_keyword → (min, max))
# # Used for post-extraction validation only – not injected into the prompt.
# # ---------------------------------------------------------------------------

# SANITY_BOUNDS: dict[str, tuple[float, float]] = {
#     "haemoglobin":      (3.0,  25.0),
#     "hemoglobin":       (3.0,  25.0),
#     "hgb":              (3.0,  25.0),
#     "glucose":          (1.0,  800.0),
#     "sodium":           (100.0, 180.0),
#     "potassium":        (1.5,  10.0),
#     "creatinine":       (0.1,  30.0),
#     "urea":             (1.0,  400.0),
#     "cholesterol":      (50.0, 700.0),
#     "triglyceride":     (20.0, 2000.0),
#     "tsh":              (0.001, 100.0),
#     "platelet":         (10.0, 1500.0),   # ×10³/µL
#     "wbc":              (0.5,  100.0),    # ×10³/µL
#     "rbc":              (0.5,  10.0),     # ×10⁶/µL
#     "bilirubin":        (0.1,  60.0),
#     "albumin":          (1.0,  8.0),
#     "alt":              (1.0,  5000.0),
#     "ast":              (1.0,  5000.0),
#     "alkaline":         (10.0, 3000.0),
#     "uric acid":        (0.5,  25.0),
#     "calcium":          (1.0,  20.0),
#     "phosphorus":       (0.5,  15.0),
#     "iron":             (5.0,  500.0),
#     "ferritin":         (1.0,  10000.0),
#     "b12":              (50.0, 5000.0),
#     "vitamin d":        (1.0,  200.0),
#     "hba1c":            (2.0,  20.0),
# }


# # ---------------------------------------------------------------------------
# # Extraction prompt  (see prompts/EXTRACTION_PROMPT.md for rationale)
# # ---------------------------------------------------------------------------

# EXTRACTION_SYSTEM = """You are a medical data extraction specialist for Indian lab reports.
# Your sole job: extract structured data from lab report images with precision.

# RULES:
# 1. Extract EVERY test result present. Do not skip any row.
# 2. Keep values exactly as printed. If value is '>180' keep it as '>180'.
# 3. Units: extract exactly as printed (g/dL, mg/dL, mmol/L, %, U/L, etc.).
# 4. Reference range: extract exactly as printed (e.g., '13.0 - 17.0', '<200', '0.5-5.0').
# 5. Flag: extract any printed flag (H, L, *, HIGH, LOW, ABNORMAL). null if absent.
# 6. Confidence:
#    - 'high'   = value is clearly printed, unambiguous
#    - 'medium' = slight blur/noise but readable
#    - 'low'    = handwritten, partially obscured, or uncertain
# 7. Category: infer section header (Haematology, Biochemistry, Lipid Profile, LFT, KFT, Thyroid, etc.)
# 8. For patient/lab metadata: extract what is visible; null if absent.
# 9. Report mixed Hindi/regional text: extract the English test names; ignore non-English metadata you can't read.
# 10. NEVER invent or hallucinate values. If a field is unreadable, mark confidence 'low' and note in extraction_warnings.

# OUTPUT: Return ONLY valid JSON. No markdown. No explanation. No preamble."""

# EXTRACTION_USER_TEMPLATE = """Extract all lab test results from this report image(s).

# Return JSON with this exact structure:
# {{
#   "patient": {{
#     "name": null,
#     "age": null,
#     "gender": null,
#     "sample_date": null,
#     "report_date": null
#   }},
#   "lab": {{
#     "name": null,
#     "location": null
#   }},
#   "tests": [
#     {{
#       "test_name": "...",
#       "value": "...",
#       "unit": null,
#       "reference_range": null,
#       "category": null,
#       "flag": null,
#       "confidence": "high"
#     }}
#   ],
#   "extraction_warnings": []
# }}"""


# # ---------------------------------------------------------------------------
# # PDF → images
# # ---------------------------------------------------------------------------

# def pdf_to_images(pdf_path: Path, dpi: int = 150) -> list[bytes]:
#     """
#     Render each PDF page to a PNG at `dpi`.
#     150 DPI is a deliberate tradeoff: good enough for Claude Vision, ~3× cheaper
#     than 300 DPI in token count, and faster to encode.
#     """
#     doc = fitz.open(str(pdf_path))
#     images = []
#     mat = fitz.Matrix(dpi / 72, dpi / 72)
#     for page in doc:
#         pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
#         images.append(pix.tobytes("png"))
#     doc.close()
#     return images


# def image_file_to_bytes(img_path: Path) -> list[bytes]:
#     """Return raw bytes of a single image file."""
#     return [img_path.read_bytes()]


# def file_to_images(file_path: Path) -> list[bytes]:
#     """Dispatch based on file extension."""
#     suffix = file_path.suffix.lower()
#     if suffix == ".pdf":
#         return pdf_to_images(file_path)
#     elif suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}:
#         return image_file_to_bytes(file_path)
#     else:
#         raise ValueError(f"Unsupported file type: {suffix}")


# # ---------------------------------------------------------------------------
# # Claude API call
# # ---------------------------------------------------------------------------

# def build_content_blocks(images: list[bytes]) -> list[dict]:
#     """
#     Build the `content` array for the API message.
#     We send all page images + the extraction instruction in one call.

#     Why one call per report (not one call per page)?
#     Reference ranges sometimes appear on page 1 for tests on page 2.
#     Sending all pages together avoids needing a merge step.
#     Cost trade-off: accepted; see README.
#     """
#     content = []
#     for i, img_bytes in enumerate(images):
#         b64 = base64.standard_b64encode(img_bytes).decode()
#         content.append({
#             "type": "image",
#             "source": {
#                 "type": "base64",
#                 "media_type": "image/png",
#                 "data": b64,
#             },
#         })
#     content.append({
#         "type": "text",
#         "text": EXTRACTION_USER_TEMPLATE,
#     })
#     return content


# def call_claude(client: anthropic.Anthropic, images: list[bytes]) -> tuple[dict, float]:
#     """
#     Call Claude and return (parsed_json, cost_usd).
#     Model: claude-3-5-sonnet – best vision/cost tradeoff for dense tables.
#     """
#     response = client.messages.create(
#         model="claude-3-5-sonnet-20241022",
#         max_tokens=4096,
#         system=EXTRACTION_SYSTEM,
#         messages=[
#             {"role": "user", "content": build_content_blocks(images)}
#         ],
#     )

#     # Cost calculation (prices as of mid-2025)
#     # Input:  $3.00 / 1M tokens  |  Output: $15.00 / 1M tokens
#     input_tokens  = response.usage.input_tokens
#     output_tokens = response.usage.output_tokens
#     cost = (input_tokens * 3.0 + output_tokens * 15.0) / 1_000_000

#     raw_text = response.content[0].text.strip()

#     # Strip accidental markdown fences
#     if raw_text.startswith("```"):
#         raw_text = raw_text.split("```")[1]
#         if raw_text.startswith("json"):
#             raw_text = raw_text[4:]
#         raw_text = raw_text.strip()

#     try:
#         data = json.loads(raw_text)
#     except json.JSONDecodeError as e:
#         raise ValueError(f"Claude returned invalid JSON: {e}\nRaw:\n{raw_text[:500]}")

#     return data, cost


# # ---------------------------------------------------------------------------
# # Validation
# # ---------------------------------------------------------------------------

# def _try_float(val: str) -> Optional[float]:
#     """Parse numeric value, stripping common prefixes like '>' '<' '≥'."""
#     if val is None:
#         return None
#     clean = val.strip().lstrip("><≥≤~≈").replace(",", "").strip()
#     try:
#         return float(clean)
#     except (ValueError, TypeError):
#         return None


# def validate_tests(tests: list[dict]) -> list[str]:
#     """
#     Post-extraction sanity checks.
#     Returns a list of warning strings (empty = all clear).

#     Deliberately lightweight: we don't want to over-engineer validation
#     at prototype stage, but we do want to surface the most common LLM error
#     (wildly wrong numeric magnitude).
#     """
#     warnings = []
#     for t in tests:
#         name_lower = (t.get("test_name") or "").lower()
#         val_str    = t.get("value") or ""
#         num_val    = _try_float(val_str)

#         if num_val is None:
#             continue  # non-numeric value (e.g. 'Positive'), skip

#         for keyword, (lo, hi) in SANITY_BOUNDS.items():
#             if keyword in name_lower:
#                 if not (lo <= num_val <= hi):
#                     warnings.append(
#                         f"Physiological bounds violation: {t['test_name']} = {val_str} "
#                         f"(expected {lo}–{hi}). Flagged as low confidence."
#                     )
#                     t["confidence"] = "low"
#                     t["flag"] = (t.get("flag") or "") + " [SANITY_FAIL]"
#                 break

#     return warnings


# # ---------------------------------------------------------------------------
# # Main extraction entry-point
# # ---------------------------------------------------------------------------

# def extract(file_path: str | Path, api_key: Optional[str] = None) -> dict:
#     """
#     Full pipeline: file → images → Claude → JSON → validate → return.

#     Args:
#         file_path: Path to PDF or image file.
#         api_key:   Anthropic API key. Falls back to ANTHROPIC_API_KEY env var.

#     Returns:
#         Structured dict matching the schema in SCHEMA.
#     """
#     file_path = Path(file_path)
#     if not file_path.exists():
#         raise FileNotFoundError(f"File not found: {file_path}")

#     client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))

#     # Step 1: Convert to images
#     images = file_to_images(file_path)

#     # Step 2: Extract via Claude
#     raw_data, cost = call_claude(client, images)

#     # Step 3: Validate
#     tests = raw_data.get("tests", [])
#     sanity_warnings = validate_tests(tests)

#     # Step 4: Assemble final output
#     from datetime import datetime, timezone
#     result = {
#         "report_id":         file_path.stem,
#         "extracted_at":      datetime.now(timezone.utc).isoformat(),
#         "source_file":       file_path.name,
#         "pages_processed":   len(images),
#         "patient":           raw_data.get("patient", {}),
#         "lab":               raw_data.get("lab", {}),
#         "tests":             tests,
#         "extraction_warnings": (raw_data.get("extraction_warnings") or []) + sanity_warnings,
#         "cost_usd":          round(cost, 5),
#     }

#     return result


# # ---------------------------------------------------------------------------
# # CLI
# # ---------------------------------------------------------------------------

# def main():
#     import argparse

#     parser = argparse.ArgumentParser(
#         description="mera.health Lab Report Extractor",
#         formatter_class=argparse.RawDescriptionHelpFormatter,
#         epilog="""
# Examples:
#   python extractor.py report.pdf
#   python extractor.py report.jpg --output result.json
#   python extractor.py report.pdf --pretty
#         """,
#     )
#     parser.add_argument("file", help="Path to PDF or image file")
#     parser.add_argument("--output", "-o", help="Write JSON to this file (default: stdout)")
#     parser.add_argument("--pretty", "-p", action="store_true", help="Pretty-print JSON output")
#     parser.add_argument("--api-key", help="Anthropic API key (or set ANTHROPIC_API_KEY env var)")
#     args = parser.parse_args()

#     try:
#         result = extract(args.file, api_key=args.api_key)
#     except Exception as e:
#         print(f"ERROR: {e}", file=sys.stderr)
#         sys.exit(1)

#     indent = 2 if args.pretty else None
#     json_output = json.dumps(result, indent=indent, ensure_ascii=False)

#     if args.output:
#         Path(args.output).write_text(json_output, encoding="utf-8")
#         print(f"✓ Saved to {args.output}  (cost: ${result['cost_usd']:.5f})")
#         print(f"  Tests extracted: {len(result['tests'])}")
#         if result["extraction_warnings"]:
#             print(f"  ⚠ Warnings: {len(result['extraction_warnings'])}")
#             for w in result["extraction_warnings"]:
#                 print(f"    - {w}")
#     else:
#         print(json_output)


# if __name__ == "__main__":
#     main()













"""
extract.py – mera.health Lab Report Extraction Module

Pipeline (per project docs):
    File → Images (PyMuPDF) → Claude Vision → Structured JSON → Sanity Validation

Design decisions:
- PRIMARY: Claude Vision handles OCR + structured extraction in one call.
  Reason: the hard part is associating value+unit+ref_range+flag across table
  rows. Claude does this naturally from the image; Tesseract gives raw text
  that still needs a complex parser.
- FALLBACK: Regex extraction on plain text, used ONLY when:
    (a) caller passes raw text directly (no file), AND
    (b) Claude is unavailable / API key not set.
  Regex covers ~30 common Indian lab tests — far more than the original 3.
- VALIDATION: Physiological sanity bounds checked after extraction in Python,
  NOT in the prompt (to prevent Claude silently "correcting" misread values).
"""

import base64
import json
import os
import re
from pathlib import Path
from typing import Any, Optional

import anthropic
import fitz  # PyMuPDF


# ---------------------------------------------------------------------------
# Output schema (one item per test row)
# ---------------------------------------------------------------------------
# {
#   "test_name":       str,
#   "value":           str,   ← kept as string; preserves ">180", "Positive"
#   "unit":            str | None,
#   "reference_range": str | None,
#   "category":        str | None,   ← inferred section header
#   "flag":            str | None,   ← H / L / HIGH / LOW / * etc.
#   "confidence":      "high" | "medium" | "low",
# }


# ---------------------------------------------------------------------------
# Claude prompts
# ---------------------------------------------------------------------------

_SYSTEM = """You are a medical data extraction specialist for Indian lab reports.
Your sole job: extract structured data from lab report images with precision.

RULES:
1. Extract EVERY test result present. Do not skip any row.
2. Keep values exactly as printed. If value is '>180' keep it as '>180'.
3. Units: extract exactly as printed (g/dL, mg/dL, mmol/L, %, U/L, etc.).
4. Reference range: extract exactly as printed (e.g. '13.0 - 17.0', '<200').
5. Flag: extract any printed flag (H, L, *, HIGH, LOW, ABNORMAL). null if absent.
6. Confidence:
   - 'high'   = clearly printed, unambiguous
   - 'medium' = slight blur/noise but readable
   - 'low'    = handwritten, partially obscured, or uncertain
7. Category: infer section header (Haematology, Biochemistry, Lipid Profile,
   LFT, KFT, Thyroid, etc.)
8. For patient/lab metadata: extract what is visible; null if absent.
9. Mixed Hindi/regional text: extract English test names; mark unreadable
   metadata as null.
10. NEVER invent or hallucinate values. If a field is unreadable, set
    confidence 'low' and add a note to extraction_warnings.

OUTPUT: Return ONLY valid JSON. No markdown fences. No explanation."""

_USER = """Extract all lab test results from this report image(s).

Return JSON with this exact structure:
{
  "patient": {
    "name": null, "age": null, "gender": null,
    "sample_date": null, "report_date": null
  },
  "lab": { "name": null, "location": null },
  "tests": [
    {
      "test_name": "...",
      "value": "...",
      "unit": null,
      "reference_range": null,
      "category": null,
      "flag": null,
      "confidence": "high"
    }
  ],
  "extraction_warnings": []
}"""


# ---------------------------------------------------------------------------
# Physiological sanity bounds  { keyword_in_test_name: (min, max) }
# Applied POST-extraction in Python — never injected into the prompt.
# ---------------------------------------------------------------------------

_SANITY_BOUNDS: dict[str, tuple[float, float]] = {
    "haemoglobin":   (3.0,  25.0),
    "hemoglobin":    (3.0,  25.0),
    "hgb":           (3.0,  25.0),
    "glucose":       (1.0,  800.0),
    "sodium":        (100.0, 180.0),
    "potassium":     (1.5,  10.0),
    "creatinine":    (0.1,  30.0),
    "urea":          (1.0,  400.0),
    "cholesterol":   (50.0, 700.0),
    "triglyceride":  (20.0, 2000.0),
    "tsh":           (0.001, 100.0),
    "platelet":      (10.0, 1500.0),
    "wbc":           (0.5,  100.0),
    "rbc":           (0.5,  10.0),
    "bilirubin":     (0.1,  60.0),
    "albumin":       (1.0,  8.0),
    "alt":           (1.0,  5000.0),
    "ast":           (1.0,  5000.0),
    "alkaline":      (10.0, 3000.0),
    "uric acid":     (0.5,  25.0),
    "calcium":       (1.0,  20.0),
    "iron":          (5.0,  500.0),
    "ferritin":      (1.0,  10000.0),
    "b12":           (50.0, 5000.0),
    "vitamin d":     (1.0,  200.0),
    "hba1c":         (2.0,  20.0),
}


# ---------------------------------------------------------------------------
# Regex fallback patterns (~30 common Indian lab tests)
# Used only when no file path is given and Claude is unavailable.
# ---------------------------------------------------------------------------

_REGEX_PATTERNS = [
    # Haematology
    (r"(H(?:a?e)?moglobin|HGB?)\s*[:\-]?\s*([\d.]+)\s*(g/dL)?",            "Haematology"),
    (r"((?:Total\s+)?WBC(?:\s+Count)?)\s*[:\-]?\s*([\d.]+)\s*((?:thou|K)/µ?[Ll]|/uL)?", "Haematology"),
    (r"((?:Total\s+)?RBC(?:\s+Count)?)\s*[:\-]?\s*([\d.]+)\s*(mill?/µ?[Ll])?", "Haematology"),
    (r"(Platelet(?:\s+Count)?|PLT)\s*[:\-]?\s*([\d.]+)\s*((?:thou|K)/µ?[Ll]|/uL)?", "Haematology"),
    (r"(MCV)\s*[:\-]?\s*([\d.]+)\s*(fL)?",                                  "Haematology"),
    (r"(MCH)\s*[:\-]?\s*([\d.]+)\s*(pg)?",                                  "Haematology"),
    (r"(MCHC)\s*[:\-]?\s*([\d.]+)\s*(g/dL)?",                               "Haematology"),
    (r"((?:Haematocrit|HCT|PCV))\s*[:\-]?\s*([\d.]+)\s*(%)?",              "Haematology"),
    (r"(Neutrophil[s]?)\s*[:\-]?\s*([\d.]+)\s*(%)?",                        "Haematology"),
    (r"(Lymphocyte[s]?)\s*[:\-]?\s*([\d.]+)\s*(%)?",                        "Haematology"),
    # Biochemistry
    (r"((?:Fasting\s+)?(?:Blood\s+)?Glucose)\s*[:\-]?\s*([\d.]+)\s*(mg/dL|mmol/L)?", "Biochemistry"),
    (r"(HbA1c|Glycated\s+Haemoglobin)\s*[:\-]?\s*([\d.]+)\s*(%)?",         "Biochemistry"),
    (r"((?:Serum\s+)?Creatinine)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",          "Biochemistry"),
    (r"((?:Blood\s+)?Urea(?:\s+Nitrogen)?|BUN)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?", "Biochemistry"),
    (r"(Uric\s+Acid)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",                      "Biochemistry"),
    (r"(Sodium|Na\+?)\s*[:\-]?\s*([\d.]+)\s*(mEq/L|mmol/L)?",              "Biochemistry"),
    (r"(Potassium|K\+?)\s*[:\-]?\s*([\d.]+)\s*(mEq/L|mmol/L)?",            "Biochemistry"),
    # Liver
    (r"(SGPT|ALT)\s*[:\-]?\s*([\d.]+)\s*(U/L|IU/L)?",                      "LFT"),
    (r"(SGOT|AST)\s*[:\-]?\s*([\d.]+)\s*(U/L|IU/L)?",                      "LFT"),
    (r"((?:Total\s+)?Bilirubin)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",           "LFT"),
    (r"(Albumin)\s*[:\-]?\s*([\d.]+)\s*(g/dL)?",                            "LFT"),
    (r"(Alkaline\s+Phosphatase|ALP)\s*[:\-]?\s*([\d.]+)\s*(U/L|IU/L)?",   "LFT"),
    # Lipid
    (r"((?:Total\s+)?Cholesterol)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",         "Lipid Profile"),
    (r"(Triglycerides?|TG)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",                "Lipid Profile"),
    (r"(HDL(?:\s+Cholesterol)?)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",           "Lipid Profile"),
    (r"(LDL(?:\s+Cholesterol)?)\s*[:\-]?\s*([\d.]+)\s*(mg/dL)?",           "Lipid Profile"),
    # Thyroid
    (r"(TSH)\s*[:\-]?\s*([\d.]+)\s*(mIU/L|µIU/mL)?",                      "Thyroid"),
    (r"(Free\s+T[34]|FT[34]|T[34])\s*[:\-]?\s*([\d.]+)\s*(ng/mL|pg/mL|µg/dL|ng/dL)?", "Thyroid"),
    # Vitamins
    (r"(Vitamin\s+D(?:\s+25-?OH)?)\s*[:\-]?\s*([\d.]+)\s*(ng/mL|nmol/L)?", "Vitamins"),
    (r"(Vitamin\s+B-?12)\s*[:\-]?\s*([\d.]+)\s*(pg/mL|pmol/L)?",           "Vitamins"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _try_float(val: str) -> Optional[float]:
    """Parse numeric value, stripping prefixes like '>' '<' '≥'."""
    if not val:
        return None
    clean = val.strip().lstrip("><≥≤~≈").replace(",", "").strip()
    try:
        return float(clean)
    except (ValueError, TypeError):
        return None


def _validate(tests: list[dict]) -> list[str]:
    """
    Post-extraction sanity check.
    Flags physiologically impossible values — does NOT block extraction.
    Returns list of warning strings.
    """
    warnings = []
    for t in tests:
        name_lower = (t.get("test_name") or "").lower()
        num = _try_float(t.get("value") or "")
        if num is None:
            continue
        for keyword, (lo, hi) in _SANITY_BOUNDS.items():
            if keyword in name_lower:
                if not (lo <= num <= hi):
                    msg = (
                        f"Physiological bounds violation: "
                        f"{t['test_name']} = {t['value']} (expected {lo}–{hi})"
                    )
                    warnings.append(msg)
                    t["confidence"] = "low"
                    t["flag"] = ((t.get("flag") or "") + " [SANITY_FAIL]").strip()
                break
    return warnings


def _pdf_to_images(pdf_path: Path, dpi: int = 150) -> list[bytes]:
    """
    Render each PDF page to PNG bytes.
    150 DPI: good enough for Claude Vision, ~3x cheaper than 300 DPI in tokens.
    """
    doc = fitz.open(str(pdf_path))
    images = []
    mat = fitz.Matrix(dpi / 72, dpi / 72)
    for page in doc:
        pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
        images.append(pix.tobytes("png"))
    doc.close()
    return images


def _file_to_images(file_path: Path) -> list[bytes]:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return _pdf_to_images(file_path)
    elif suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}:
        return [file_path.read_bytes()]
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def _strip_fences(text: str) -> str:
    """Remove accidental markdown code fences from Claude's response."""
    text = text.strip()
    if text.startswith("```"):
        parts = text.split("```")
        text = parts[1]
        if text.startswith("json"):
            text = text[4:]
    return text.strip()


# ---------------------------------------------------------------------------
# PRIMARY: Claude Vision extraction
# ---------------------------------------------------------------------------

def _claude_extraction(
    images: list[bytes],
    api_key: Optional[str] = None,
) -> tuple[dict, float]:
    """
    Send all page images to Claude in one call and return (parsed_dict, cost_usd).

    Why one call for all pages: reference ranges on page 1 often apply to
    tests shown on page 2. Merging after the fact is complex and error-prone.

    Model: claude-3-5-sonnet — best vision/cost tradeoff for dense tables.
    Cost: Input $3/M tokens, Output $15/M tokens (mid-2025 pricing).
    """
    client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))

    content: list[dict] = []
    for img_bytes in images:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.standard_b64encode(img_bytes).decode(),
            },
        })
    content.append({"type": "text", "text": _USER})

    response = client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=4096,
        system=_SYSTEM,
        messages=[{"role": "user", "content": content}],
    )

    input_tokens  = response.usage.input_tokens
    output_tokens = response.usage.output_tokens
    cost = (input_tokens * 3.0 + output_tokens * 15.0) / 1_000_000

    raw = _strip_fences(response.content[0].text)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"Claude returned invalid JSON: {e}\nRaw output:\n{raw[:500]}")

    return data, cost


# ---------------------------------------------------------------------------
# FALLBACK: Regex extraction (text input only, zero cost)
# ---------------------------------------------------------------------------

def _regex_extraction(text: str) -> list[dict]:
    """
    Regex-based extraction for plain text input.
    Covers ~30 common Indian lab tests.
    Returns items in the same schema shape as Claude extraction.
    """
    results = []
    seen: set[str] = set()

    for pattern, category in _REGEX_PATTERNS:
        for match in re.findall(pattern, text, re.IGNORECASE):
            test_name = match[0].strip()
            value     = match[1].strip()
            unit      = match[2].strip() if len(match) > 2 and match[2] else None

            key = test_name.lower()
            if key in seen:
                continue
            seen.add(key)

            results.append({
                "test_name":       test_name,
                "value":           value,
                "unit":            unit or None,
                "reference_range": None,
                "category":        category,
                "flag":            None,
                "confidence":      "medium",   # regex can't assess image quality
            })

    return results


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_from_file(
    file_path: str | Path,
    api_key: Optional[str] = None,
) -> dict:
    """
    PRIMARY entry point. Accepts a PDF or image file.

    Args:
        file_path: Path to .pdf, .jpg, .png, .webp, .tiff, or .bmp file.
        api_key:   Anthropic API key. Falls back to ANTHROPIC_API_KEY env var.

    Returns:
        {
            "source_file":         str,
            "pages_processed":     int,
            "patient":             dict,
            "lab":                 dict,
            "tests":               list[dict],
            "extraction_warnings": list[str],
            "cost_usd":            float,
        }
    """
    from datetime import datetime, timezone

    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    images = _file_to_images(file_path)
    raw, cost = _claude_extraction(images, api_key=api_key)

    tests    = raw.get("tests", [])
    warnings = _validate(tests)

    return {
        "source_file":         file_path.name,
        "pages_processed":     len(images),
        "patient":             raw.get("patient", {}),
        "lab":                 raw.get("lab", {}),
        "tests":               tests,
        "extraction_warnings": (raw.get("extraction_warnings") or []) + warnings,
        "cost_usd":            round(cost, 5),
    }


def extract_from_text(
    text: str,
    api_key: Optional[str] = None,
    use_llm: bool = True,
) -> dict:
    """
    Text-only path. Useful when the caller has already run OCR.

    Strategy:
    1. If use_llm=True AND api key is available → send text to Claude.
    2. Otherwise → regex fallback (free, covers ~30 tests).

    Args:
        text:    Plain text (e.g. from Tesseract OCR).
        api_key: Anthropic API key. Falls back to ANTHROPIC_API_KEY env var.
        use_llm: Set False to force regex-only (zero cost).

    Returns:
        Same schema as extract_from_file (cost_usd=0.0 for regex path).
    """
    if not text or not text.strip():
        raise ValueError("Input text is empty")

    resolved_key = api_key or os.environ.get("ANTHROPIC_API_KEY")

    if use_llm and resolved_key:
        # Encode text as a plain image-free message to Claude
        client = anthropic.Anthropic(api_key=resolved_key)
        response = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=4096,
            system=_SYSTEM,
            messages=[{
                "role": "user",
                "content": f"{_USER}\n\nTEXT:\n{text}",
            }],
        )
        input_tokens  = response.usage.input_tokens
        output_tokens = response.usage.output_tokens
        cost = (input_tokens * 3.0 + output_tokens * 15.0) / 1_000_000

        raw  = json.loads(_strip_fences(response.content[0].text))
        tests = raw.get("tests", [])
        warnings = _validate(tests)

        return {
            "source_file":         "<text input>",
            "pages_processed":     1,
            "patient":             raw.get("patient", {}),
            "lab":                 raw.get("lab", {}),
            "tests":               tests,
            "extraction_warnings": (raw.get("extraction_warnings") or []) + warnings,
            "cost_usd":            round(cost, 5),
        }

    # Regex fallback
    tests    = _regex_extraction(text)
    warnings = _validate(tests)

    if not tests:
        print("⚠️  No lab tests found via regex. Consider enabling use_llm=True.")

    return {
        "source_file":         "<text input>",
        "pages_processed":     1,
        "patient":             {},
        "lab":                 {},
        "tests":               tests,
        "extraction_warnings": warnings,
        "cost_usd":            0.0,
    }


# ---------------------------------------------------------------------------
# Backwards-compatible wrapper (matches your original function signature)
# ---------------------------------------------------------------------------

def extract_lab_data(text: str, use_llm: bool = False) -> list[dict]:
    """
    Drop-in replacement for the original extract_lab_data().
    Returns only the 'tests' list for compatibility with existing callers.
    """
    result = extract_from_text(text, use_llm=use_llm)
    return result["tests"]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse, sys

    parser = argparse.ArgumentParser(description="mera.health Lab Report Extractor")
    parser.add_argument("input", help="PDF/image file path, or '-' to read text from stdin")
    parser.add_argument("--no-llm", action="store_true", help="Force regex-only (no API cost)")
    parser.add_argument("--pretty", "-p", action="store_true", help="Pretty-print output")
    args = parser.parse_args()

    if args.input == "-":
        result = extract_from_text(sys.stdin.read(), use_llm=not args.no_llm)
    else:
        result = extract_from_file(args.input)

    print(json.dumps(result, indent=2 if args.pretty else None, ensure_ascii=False))