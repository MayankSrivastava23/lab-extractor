# mera.health Lab Report Extractor

Extracts structured lab data from Indian lab reports (PDF / images) using Claude Vision.

---

## Quick Start

```bash
pip install anthropic PyMuPDF python-dotenv

# Single report
export ANTHROPIC_API_KEY=sk-ant-...
python src/extractor.py report.pdf --pretty --output result.json

# Batch (whole folder)
python batch_extract.py ./samples/ --output-dir ./output/

# Tests
python -m pytest tests/ -v
```

Output JSON schema: `test_name | value | unit | reference_range | flag | category | confidence`

---

## 1. Problem Decomposition

**Pipeline:** `File → Images (PyMuPDF) → Claude Vision → JSON → Sanity Validation`

I deliberately **did not** build a separate OCR stage. Here's why:

- Claude Sonnet's vision is already strong OCR + structured extraction in one call. Adding Tesseract/AWS Textract would add latency, cost, and a brittle intermediate representation (raw text from a tabular lab report is often garbage).
- The hard part is not reading the text — it's correctly associating *value + unit + reference range + flag* from a row that may span 5 columns, be partially printed under a header, or have a handwritten annotation. Claude does this naturally from the image.
- **The one call is: all pages of one report sent together.** This avoids a page-merging step (reference ranges sometimes appear on page 1 for tests shown on page 2).

What I chose NOT to build: a separate document-classification stage ("is this a CBC or a lipid panel?"). Claude infers the category from section headers, which is sufficient for extraction.

---

## 2. Trust Calibration

I don't trust the LLM output blindly. Two layers of validation:

**Layer 1 — Prompt-level:** Explicit rules in the system prompt (keep values exactly as printed, use `confidence: low` for ambiguous reads, populate `extraction_warnings` for unreadable fields). This makes the model self-report uncertainty rather than silently fill gaps.

**Layer 2 — Code-level sanity bounds** (`validate_tests` in `src/extractor.py`): 25 common tests have physiological min/max bounds. After extraction, any numeric value outside bounds gets:
- `confidence` downgraded to `"low"`
- `flag` appended with `[SANITY_FAIL]`
- A human-readable warning added to `extraction_warnings`

Example caught: `Haemoglobin: 145 g/dL` → flagged (bounds: 3–25 g/dL).

**What I deliberately did NOT do:** I did not put the sanity bounds *inside the prompt*. Reason: if you tell Claude "haemoglobin must be between 3 and 25", it may silently correct a misread `145` to `14.5` rather than reporting the error. Better to extract faithfully and validate in code.

---

## 3. Cost Awareness

**Model:** `claude-3-5-sonnet-20241022`
- Input tokens: ~$3.00/M | Output tokens: ~$15.00/M

**Typical per-report cost:**
| Report type | Pages | Est. input tokens | Est. output tokens | Cost |
|-------------|-------|------------------|--------------------|------|
| 1-page CBC  | 1     | ~1,800           | ~600               | ~$0.014 |
| 3-page comp | 3     | ~4,500           | ~1,200             | ~$0.031 |

**At 10,000 reports/day:**
- Avg ~$0.020/report → ~**$200/day** (~$6,000/month)
- This is entirely acceptable for a health product. Infra cost would dwarf it.

**Cost levers if needed:**
1. Switch to `claude-haiku-3-5` for simple single-page reports (5–10× cheaper, slightly lower accuracy on blurry scans).
2. Render PDFs at 100 DPI instead of 150 (reduces image token count ~2.3×, small accuracy tradeoff).
3. Route "clean digital PDF" reports (detected by PyMuPDF text layer presence) to a pure-text extraction path — no image tokens at all.

---

## 4. What I Chose NOT to Do

| Skipped | Why |
|---------|-----|
| Separate Tesseract OCR stage | Claude Vision is better on tabular layouts; Tesseract adds complexity for marginal gain |
| Unit normalisation (mg/dL → mmol/L) | Out of scope for extraction; should be a downstream transform |
| Parallel API calls | Rate limits + prototype scale; easy to add with `asyncio` if needed |
| Database / persistence | Not asked for; `output/*.json` files are the deliverable |
| Docker / deployment infra | Explicitly out of scope |
| Per-page extraction + merge | Adds complexity; Claude handles multi-page fine with all images in one call |
| Fine-tuned model | Cost and maintenance overhead; prompt engineering is sufficient at this scale |
| Hindi/regional language OCR | Punted — English test names are extractable; metadata in regional script is marked null |

---

## 5. Failure Modes

**Worst case 1 — Handwritten or low-quality phone photos**
The system will return `confidence: low` for affected rows and add extraction warnings. The core failure mode is misread digits (e.g., `1` vs `7`, or `0.8` vs `0.6`). With more time: add a second verification pass using a different prompt ("does this value look plausible for this test?") as a cheap cheap O(1) sanity check beyond physical bounds.

**Worst case 2 — Non-standard multi-column formats**
Some labs (especially smaller regional ones) use side-by-side column layouts where two panels are printed next to each other on the same page. Claude may intermix rows from the two panels. Fix: detect layout type before extraction (a cheap binary classification call or simple heuristic from the image aspect ratio of the content region) and use a layout-specific prompt.

---

## 6. Production Notes

- **PII handling:** Patient names/DOB should be redacted or encrypted at rest before storing JSON. The extractor deliberately extracts them for downstream clinical use but they must be treated as PHI.
- **Audit trail:** In production, store the `extracted_at` timestamp, `model` version, and `cost_usd` per extraction for compliance and cost attribution.
- **Retry logic:** Add exponential backoff on `anthropic.APIStatusError` (rate limit / 5xx). Not added here to keep the prototype readable.
- **Streaming:** For a web service, stream the Claude response to reduce perceived latency; the first tokens (~100ms) can confirm extraction is proceeding.
- **Model pinning:** Always pin to a specific model version string (`claude-3-5-sonnet-20241022`), never `latest`. Model updates can silently change extraction behaviour.
