"""
generate_samples.py – Creates 10 synthetic lab report PDFs for testing.

These are text-based PDFs (not scanned) so they can be tested without real patient data.
In production you'd use the actual mera.health sample reports.
"""

from pathlib import Path
import fitz  # PyMuPDF


def add_header(page, lab_name: str, lab_addr: str, title: str):
    page.insert_text((40, 40),  lab_name,  fontsize=16, fontname="helv", color=(0.1, 0.3, 0.7))
    page.insert_text((40, 60),  lab_addr,  fontsize=9,  fontname="helv", color=(0.4, 0.4, 0.4))
    page.insert_text((40, 85),  title,     fontsize=12, fontname="helv", color=(0, 0, 0))
    page.draw_line((40, 95), (555, 95), color=(0.1, 0.3, 0.7), width=1.5)


def add_patient_info(page, name, age, gender, ref_no, date):
    y = 105
    page.insert_text((40,  y), f"Patient : {name}",    fontsize=9, fontname="helv")
    page.insert_text((220, y), f"Age/Sex : {age}/{gender}", fontsize=9, fontname="helv")
    page.insert_text((380, y), f"Ref No  : {ref_no}",  fontsize=9, fontname="helv")
    page.insert_text((40,  y+14), f"Date   : {date}", fontsize=9, fontname="helv")
    page.draw_line((40, y+28), (555, y+28), color=(0.8, 0.8, 0.8), width=0.5)


def add_section(page, y: float, title: str) -> float:
    page.insert_text((40, y), title, fontsize=10, fontname="helv", color=(0.1, 0.3, 0.7))
    page.draw_line((40, y+12), (555, y+12), color=(0.85, 0.9, 1.0), width=6)
    page.insert_text((40, y+8), title, fontsize=10, fontname="helv", color=(0.1, 0.3, 0.7))
    return y + 22


def add_table_header(page, y: float) -> float:
    cols = [40, 220, 310, 370, 460, 520]
    hdrs = ["Test Name", "Value", "Unit", "Ref Range", "Flag", "Method"]
    for col, hdr in zip(cols, hdrs):
        page.insert_text((col, y), hdr, fontsize=8, fontname="helv", color=(0.3, 0.3, 0.3))
    page.draw_line((40, y+10), (555, y+10), color=(0.7, 0.7, 0.7), width=0.5)
    return y + 16


def add_row(page, y: float, row: tuple, alt: bool = False) -> float:
    if alt:
        page.draw_rect(fitz.Rect(38, y-8, 556, y+6), color=None, fill=(0.97, 0.97, 0.97))
    cols = [40, 220, 310, 370, 460, 520]
    flag_color = (0.8, 0, 0) if row[4] in ("H", "L", "HIGH", "LOW", "*") else (0, 0, 0)
    for i, (col, val) in enumerate(zip(cols, row)):
        color = flag_color if i == 4 else (0, 0, 0)
        page.insert_text((col, y), str(val or ""), fontsize=8, fontname="helv", color=color)
    return y + 14


REPORTS = [
    # ── Report 1: Standard CBC ─────────────────────────────────────────────
    {
        "filename": "report_01_cbc.pdf",
        "lab": "PathCare Laboratories Pvt. Ltd.",
        "addr": "Plot 12, Sector 44, Gurugram, Haryana – 122003 | NABL Accredited",
        "title": "COMPLETE BLOOD COUNT (CBC) WITH DIFFERENTIAL",
        "patient": ("Rahul Sharma", "34 Yrs", "M", "PCL-2024-08821", "15/03/2024"),
        "sections": [
            ("HAEMATOLOGY", [
                ("Haemoglobin",          "14.2",  "g/dL",   "13.0-17.0",   "",   "Cyanmet"),
                ("Total RBC Count",       "5.1",  "mill/µL","4.5-5.5",     "",   "Impedance"),
                ("Haematocrit (PCV)",     "43.5",  "%",      "40-50",       "",   "Calculated"),
                ("MCV",                   "85.3",  "fL",     "83-101",      "",   "Impedance"),
                ("MCH",                   "27.8",  "pg",     "27-32",       "",   "Calculated"),
                ("MCHC",                  "32.6",  "g/dL",   "31.5-34.5",   "",   "Calculated"),
                ("RDW-CV",                "13.4",  "%",      "11.6-14.0",   "",   "Calculated"),
                ("Total WBC Count",       "7.2",  "thou/µL","4.0-11.0",    "",   "Impedance"),
                ("Neutrophils",           "62",    "%",      "40-80",       "",   "Diff"),
                ("Lymphocytes",           "28",    "%",      "20-40",       "",   "Diff"),
                ("Monocytes",             "7",     "%",      "2-10",        "",   "Diff"),
                ("Eosinophils",           "3",     "%",      "1-6",         "",   "Diff"),
                ("Basophils",             "0",     "%",      "0-2",         "",   "Diff"),
                ("Platelet Count",        "225",  "thou/µL","150-400",     "",   "Impedance"),
                ("MPV",                   "9.8",  "fL",     "7.5-12.5",    "",   "Impedance"),
            ]),
        ],
    },

    # ── Report 2: Lipid Profile ─────────────────────────────────────────────
    {
        "filename": "report_02_lipid.pdf",
        "lab": "Dr. Lal PathLabs Ltd.",
        "addr": "Block E, Sector 18, Noida, UP – 201301 | ISO 9001:2015",
        "title": "LIPID PROFILE",
        "patient": ("Sunita Agarwal", "52 Yrs", "F", "DLL-99023", "22/04/2024"),
        "sections": [
            ("LIPID PROFILE", [
                ("Total Cholesterol",     "238",  "mg/dL",  "<200",        "H",  "Enzymatic"),
                ("Triglycerides",         "185",  "mg/dL",  "<150",        "H",  "Enzymatic"),
                ("HDL Cholesterol",       "38",   "mg/dL",  ">40",         "L",  "Enzymatic"),
                ("LDL Cholesterol",       "163",  "mg/dL",  "<100",        "H",  "Calculated"),
                ("VLDL Cholesterol",      "37",   "mg/dL",  "<30",         "H",  "Calculated"),
                ("LDL / HDL Ratio",       "4.3",  "ratio",  "<3.5",        "H",  "Calculated"),
                ("Total Chol / HDL",      "6.3",  "ratio",  "<4.5",        "H",  "Calculated"),
                ("Non-HDL Cholesterol",   "200",  "mg/dL",  "<130",        "H",  "Calculated"),
            ]),
        ],
    },

    # ── Report 3: LFT ──────────────────────────────────────────────────────
    {
        "filename": "report_03_lft.pdf",
        "lab": "Metropolis Healthcare Ltd.",
        "addr": "34, Turner Road, Bandra West, Mumbai – 400050",
        "title": "LIVER FUNCTION TEST (LFT)",
        "patient": ("Arun Pillai", "45 Yrs", "M", "MHL-TUR-44521", "10/05/2024"),
        "sections": [
            ("LIVER FUNCTION TEST", [
                ("Total Bilirubin",       "1.8",  "mg/dL",  "0.3-1.2",     "H",  "Diazo"),
                ("Direct Bilirubin",      "0.9",  "mg/dL",  "0.0-0.4",     "H",  "Diazo"),
                ("Indirect Bilirubin",    "0.9",  "mg/dL",  "0.2-0.8",     "H",  "Calculated"),
                ("SGOT (AST)",            "54",   "U/L",    "10-40",        "H",  "IFCC"),
                ("SGPT (ALT)",            "78",   "U/L",    "7-56",         "H",  "IFCC"),
                ("Alkaline Phosphatase",  "112",  "U/L",    "44-147",       "",   "IFCC"),
                ("GGT",                   "62",   "U/L",    "8-61",         "H",  "IFCC"),
                ("Total Protein",         "7.2",  "g/dL",   "6.4-8.3",     "",   "Biuret"),
                ("Albumin",               "4.1",  "g/dL",   "3.5-5.0",     "",   "BCG"),
                ("Globulin",              "3.1",  "g/dL",   "2.3-3.5",     "",   "Calculated"),
                ("A/G Ratio",             "1.32", "ratio",  "1.0-2.0",     "",   "Calculated"),
            ]),
        ],
    },

    # ── Report 4: Thyroid Profile ──────────────────────────────────────────
    {
        "filename": "report_04_thyroid.pdf",
        "lab": "SRL Diagnostics",
        "addr": "SCO 189-190, Sector 34A, Chandigarh – 160022",
        "title": "THYROID FUNCTION TEST",
        "patient": ("Priya Menon", "38 Yrs", "F", "SRL-CHD-10089", "03/06/2024"),
        "sections": [
            ("THYROID PROFILE", [
                ("T3 (Triiodothyronine)", "1.45", "ng/mL",  "0.80-2.00",   "",   "CLIA"),
                ("T4 (Thyroxine)",        "8.2",  "µg/dL",  "5.1-14.1",    "",   "CLIA"),
                ("TSH",                   "6.82", "mIU/L",  "0.35-5.50",   "H",  "CLIA"),
                ("Free T3",               "3.2",  "pg/mL",  "2.3-4.2",     "",   "CLIA"),
                ("Free T4",               "1.02", "ng/dL",  "0.89-1.76",   "",   "CLIA"),
            ]),
        ],
    },

    # ── Report 5: KFT / Renal ──────────────────────────────────────────────
    {
        "filename": "report_05_kft.pdf",
        "lab": "Thyrocare Technologies Ltd.",
        "addr": "D-37/1, TTC Industrial Area, Turbhe, Navi Mumbai – 400703",
        "title": "KIDNEY FUNCTION TEST (KFT) / RENAL PROFILE",
        "patient": ("Mohammed Ismail", "61 Yrs", "M", "TCL-NM-55672", "18/07/2024"),
        "sections": [
            ("KIDNEY FUNCTION TEST", [
                ("Blood Urea Nitrogen",   "22",   "mg/dL",  "7-20",        "H",  "Urease"),
                ("Serum Creatinine",      "1.4",  "mg/dL",  "0.7-1.2",     "H",  "Jaffe"),
                ("eGFR",                  "58",   "mL/min/1.73m²","≥60",   "L",  "CKD-EPI"),
                ("Uric Acid",             "7.8",  "mg/dL",  "3.4-7.0",     "H",  "Enzymatic"),
                ("Sodium",                "138",  "mEq/L",  "136-145",     "",   "ISE"),
                ("Potassium",             "4.2",  "mEq/L",  "3.5-5.1",     "",   "ISE"),
                ("Chloride",              "101",  "mEq/L",  "98-107",      "",   "ISE"),
                ("Bicarbonate",           "24",   "mEq/L",  "22-29",       "",   "ISE"),
                ("Calcium",               "9.1",  "mg/dL",  "8.5-10.5",    "",   "Arsenazo"),
                ("Phosphorus",            "3.8",  "mg/dL",  "2.5-4.5",     "",   "Enzymatic"),
            ]),
        ],
    },

    # ── Report 6: Diabetes Panel ───────────────────────────────────────────
    {
        "filename": "report_06_diabetes.pdf",
        "lab": "Niramaya Diagnostics",
        "addr": "12-B, Vasant Kunj, New Delhi – 110070",
        "title": "DIABETES MONITORING PANEL",
        "patient": ("Kavitha Reddy", "55 Yrs", "F", "NIRAM-DL-3310", "30/08/2024"),
        "sections": [
            ("GLYCAEMIC PROFILE", [
                ("Fasting Blood Glucose", "142",  "mg/dL",  "70-99",       "H",  "GOD-POD"),
                ("Post Prandial Glucose", "218",  "mg/dL",  "70-140",      "H",  "GOD-POD"),
                ("HbA1c",                 "8.2",  "%",      "4.0-5.6",     "H",  "HPLC"),
                ("eAG (est. Avg Glucose)","188",  "mg/dL",  "70-99",       "H",  "Calculated"),
                ("Fasting Insulin",       "18.5", "µIU/mL", "2.6-24.9",    "",   "CLIA"),
                ("HOMA-IR",               "6.5",  "",       "<2.5",         "H",  "Calculated"),
                ("C-Peptide (Fasting)",   "3.1",  "ng/mL",  "0.8-3.85",    "",   "CLIA"),
            ]),
        ],
    },

    # ── Report 7: Vitamin Panel ────────────────────────────────────────────
    {
        "filename": "report_07_vitamins.pdf",
        "lab": "Apollo Diagnostics",
        "addr": "Unit 5, Jubilee Hills, Hyderabad – 500033 | CAP Accredited",
        "title": "VITAMIN & MICRONUTRIENT PANEL",
        "patient": ("Vikram Nair", "29 Yrs", "M", "APD-HYD-78234", "12/09/2024"),
        "sections": [
            ("VITAMINS", [
                ("Vitamin D (25-OH)",     "18.2", "ng/mL",  "30-100",      "L",  "CLIA"),
                ("Vitamin B12",           "189",  "pg/mL",  "200-900",     "L",  "CLIA"),
                ("Folic Acid",            "5.8",  "ng/mL",  "3.0-17.0",    "",   "CLIA"),
                ("Vitamin B1 (Thiamine)", "64",   "nmol/L", "66-200",      "L",  "HPLC"),
                ("Vitamin C",             "48",   "µmol/L", "23-114",      "",   "Colorimetric"),
            ]),
            ("MINERALS", [
                ("Serum Iron",            "72",   "µg/dL",  "60-170",      "",   "Ferrozine"),
                ("TIBC",                  "398",  "µg/dL",  "250-370",     "H",  "Colorimetric"),
                ("Transferrin Saturation","18",   "%",      "20-50",       "L",  "Calculated"),
                ("Serum Ferritin",        "12",   "ng/mL",  "30-400",      "L",  "CLIA"),
                ("Zinc",                  "88",   "µg/dL",  "70-120",      "",   "Colorimetric"),
                ("Magnesium",             "2.1",  "mg/dL",  "1.7-2.5",     "",   "Xylidyl blue"),
            ]),
        ],
    },

    # ── Report 8: Multi-page (CBC + LFT + Lipid) ──────────────────────────
    {
        "filename": "report_08_comprehensive.pdf",
        "lab": "Vijaya Diagnostic Centre",
        "addr": "6-3-903/A/1, Raj Bhavan Road, Somajiguda, Hyderabad – 500082",
        "title": "COMPREHENSIVE HEALTH CHECKUP",
        "patient": ("Deepa Krishnamurthy", "47 Yrs", "F", "VDC-SOMA-192837", "25/10/2024"),
        "sections": [
            ("HAEMATOLOGY", [
                ("Haemoglobin",           "10.8", "g/dL",   "12.0-16.0",   "L",  "Cyanmet"),
                ("Total WBC",             "9.8",  "thou/µL","4.0-11.0",    "",   "Impedance"),
                ("Platelet Count",        "320",  "thou/µL","150-400",     "",   "Impedance"),
                ("MCV",                   "72.5", "fL",     "83-101",      "L",  "Impedance"),
                ("MCH",                   "23.4", "pg",     "27-32",       "L",  "Calculated"),
            ]),
            ("LIVER FUNCTION TEST", [
                ("Total Bilirubin",       "0.8",  "mg/dL",  "0.3-1.2",     "",   "Diazo"),
                ("SGPT (ALT)",            "32",   "U/L",    "7-56",        "",   "IFCC"),
                ("SGOT (AST)",            "28",   "U/L",    "10-40",       "",   "IFCC"),
                ("Alkaline Phosphatase",  "98",   "U/L",    "44-147",      "",   "IFCC"),
                ("Total Protein",         "7.8",  "g/dL",   "6.4-8.3",     "",   "Biuret"),
                ("Albumin",               "4.5",  "g/dL",   "3.5-5.0",     "",   "BCG"),
            ]),
            ("LIPID PROFILE", [
                ("Total Cholesterol",     "192",  "mg/dL",  "<200",        "",   "Enzymatic"),
                ("Triglycerides",         "145",  "mg/dL",  "<150",        "",   "Enzymatic"),
                ("HDL Cholesterol",       "42",   "mg/dL",  ">40",         "",   "Enzymatic"),
                ("LDL Cholesterol",       "121",  "mg/dL",  "<100",        "H",  "Calculated"),
            ]),
        ],
    },

    # ── Report 9: Inflammatory / Infection Markers ─────────────────────────
    {
        "filename": "report_09_infection.pdf",
        "lab": "Suraksha Diagnostics",
        "addr": "P-7, CIT Road, Scheme VII M, Kankurgachi, Kolkata – 700054",
        "title": "INFECTION & INFLAMMATORY MARKERS",
        "patient": ("Suresh Banerjee", "42 Yrs", "M", "SURAK-KOL-60041", "07/11/2024"),
        "sections": [
            ("INFECTION MARKERS", [
                ("CRP (C-Reactive Protein)","32.4","mg/L",   "<5.0",        "H",  "Turbidimetry"),
                ("ESR (1hr)",              "68",   "mm/hr",  "0-15",        "H",  "Westergren"),
                ("Procalcitonin",          "0.18", "ng/mL",  "<0.5",        "",   "CLIA"),
                ("Widal Test (O)",         "1:80", "titre",  "Negative",    "H",  "Widal"),
                ("Widal Test (H)",         "1:160","titre",  "Negative",    "H",  "Widal"),
                ("Dengue NS1 Antigen",     "Negative","",   "Negative",    "",   "ELISA"),
                ("Malaria Antigen (Pf/Pv)","Negative","",   "Negative",    "",   "Rapid"),
            ]),
            ("HAEMATOLOGY", [
                ("Total WBC",              "14.2", "thou/µL","4.0-11.0",   "H",  "Impedance"),
                ("Neutrophils",            "82",   "%",      "40-80",       "H",  "Diff"),
                ("Lymphocytes",            "12",   "%",      "20-40",       "L",  "Diff"),
                ("Band Forms",             "6",    "%",      "0-5",         "H",  "Manual"),
            ]),
        ],
    },

    # ── Report 10: Hormone / Fertility Panel ───────────────────────────────
    {
        "filename": "report_10_hormones.pdf",
        "lab": "Cloudnine Diagnostics",
        "addr": "1533, 16th Main, Sector 2, HSR Layout, Bengaluru – 560102",
        "title": "FEMALE HORMONE PANEL (Day 2-3 FSH/LH/Estradiol)",
        "patient": ("Ananya Joshi", "32 Yrs", "F", "CLOUD-BLR-22198", "14/12/2024"),
        "sections": [
            ("REPRODUCTIVE HORMONES", [
                ("FSH",                   "7.8",  "mIU/mL", "3.0-10.0",    "",   "ECLIA"),
                ("LH",                    "5.2",  "mIU/mL", "2.0-15.0",    "",   "ECLIA"),
                ("Estradiol (E2)",        "48",   "pg/mL",  "19.5-144.2",  "",   "ECLIA"),
                ("Progesterone",          "0.8",  "ng/mL",  "0.1-0.9",     "",   "ECLIA"),
                ("Prolactin",             "24.5", "ng/mL",  "4.79-23.3",   "H",  "ECLIA"),
                ("AMH",                   "2.8",  "ng/mL",  "1.0-3.5",     "",   "ECLIA"),
                ("Total Testosterone",    "38",   "ng/dL",  "8-60",        "",   "ECLIA"),
                ("DHEA-S",                "168",  "µg/dL",  "35-430",      "",   "ECLIA"),
                ("17-OH Progesterone",    "1.2",  "ng/mL",  "0.3-3.0",     "",   "ECLIA"),
            ]),
        ],
    },
]


def make_pdf(report: dict, out_dir: Path):
    doc  = fitz.open()
    page = doc.new_page(width=595, height=842)   # A4

    add_header(page, report["lab"], report["addr"], report["title"])
    add_patient_info(page, *report["patient"])

    y = 148
    for section_title, rows in report["sections"]:
        if y > 780:
            page = doc.new_page(width=595, height=842)
            y = 40

        y = add_section(page, y, section_title)
        y = add_table_header(page, y)

        for i, row in enumerate(rows):
            if y > 810:
                page = doc.new_page(width=595, height=842)
                y = 40
                y = add_table_header(page, y)
            y = add_row(page, y, row, alt=(i % 2 == 0))

        y += 10

    # Footer
    page.insert_text((40, 820),
        "*** This is a computer-generated report. No signature required. ***",
        fontsize=7, fontname="helv", color=(0.5, 0.5, 0.5))

    out_path = out_dir / report["filename"]
    doc.save(str(out_path))
    doc.close()
    print(f"  Created: {out_path}")


def main():
    out_dir = Path(__file__).parent / "samples"
    out_dir.mkdir(exist_ok=True)
    print(f"Generating {len(REPORTS)} sample lab reports → {out_dir}/\n")
    for r in REPORTS:
        make_pdf(r, out_dir)
    print(f"\nDone. {len(REPORTS)} files written.")


if __name__ == "__main__":
    main()
