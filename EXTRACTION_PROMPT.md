# Extraction Prompt Design

## System Prompt Rationale

```
You are a medical data extraction specialist for Indian lab reports.
Your sole job: extract structured data from lab report images with precision.
```

**Why this framing?**  
Giving Claude a narrow, explicit role ("sole job") reduces drift toward summarising or interpreting. "Indian lab reports" primes it for the specific formatting conventions (e.g. Hindi headers, mixed units, NABL accreditation boxes).

---

## The 10 Rules

1. **Extract EVERY test result** – prevents selective extraction of only "clean" rows.
2. **Keep values exactly as printed** – stops normalisation (`>180` → `180`), which destroys clinical meaning.
3. **Units exactly as printed** – Indian labs mix SI and conventional units freely. We don't want silent conversion.
4. **Reference range exactly as printed** – same reason. Normalisation is a post-processing concern, not extraction.
5. **Flag extraction** – H/L/\*/HIGH/LOW are clinically important and often missed.
6. **Confidence levels (high/medium/low)** – lets downstream consumers decide whether to surface a warning to the user. We don't block on low confidence; we flag it.
7. **Category from section header** – makes downstream grouping trivial without another LLM call.
8. **Patient/lab metadata** – null-safe; we don't require it.
9. **Mixed-language handling** – acknowledges the reality of Indian reports without trying to OCR Hindi ourselves.
10. **Never hallucinate** – explicit instruction reduces confabulation on low-quality images.

---

## User Prompt

```
Extract all lab test results from this report image(s).
Return JSON with this exact structure: { ... }
```

**Why so short?**  
All the behavioural rules are in the system prompt. The user turn just gives the schema + trigger. This makes the system prompt reusable across different user messages (e.g. "re-extract page 2 only") without duplication.

**Why inline JSON schema in user message (not system)?**  
Anthropic's Claude models attend more reliably to schema structure when it appears in the user turn, close to the images. Putting it in system prompt risks it being "forgotten" in a long context.

---

## What we deliberately did NOT put in the prompt

- **Validation logic** – sanity bounds are applied *after* extraction in Python. Putting them in the prompt ("haemoglobin must be between 3 and 25") risks the model *correcting* values to fit bounds rather than reporting what it sees.
- **Unit conversion** – done post-extraction if needed. Not the extractor's job.
- **Differential diagnosis** – completely out of scope.
- **Confidence thresholds** – we don't tell Claude "only mark high if you're 95% sure". We let it calibrate naturally and validate in code.

---

## Temperature

We use the **default temperature (1.0)** rather than 0.  
Rationale: temperature=0 makes Claude slightly *more* likely to repeat the most common pattern (e.g. always writing `g/dL`) rather than reading what's on the page. For extraction tasks where the ground truth is the image, the default is fine; we rely on the explicit rules rather than low temperature for determinism.
