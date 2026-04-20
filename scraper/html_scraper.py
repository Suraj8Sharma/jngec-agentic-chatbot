"""
JNGEC Comprehensive HTML Scraper
Scrapes all student-relevant pages from jngec.ac.in
Author: Suraj Sharma
"""

import requests
import urllib3
from bs4 import BeautifulSoup
from datetime import datetime
import json
import os

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
#header is important to avoid 403 forbidden errors on some pages that block non-browser user agents
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; JNGECBot/1.0)"
}

BASE_URL = "https://www.jngec.ac.in"

# ─────────────────────────────────────────────
# ALL PAGES TO SCRAPE — organized by category
# ─────────────────────────────────────────────
PAGES = [

    # ── GENERAL / HOMEPAGE ──
    {"label": "home",                   "slug": "/"},
    {"label": "about",                  "slug": "/about.php"},
    {"label": "contact",                "slug": "/contact.php"},
    {"label": "downloads",              "slug": "/downloads/"},

    # ── NOTICES & TENDERS ──
    {"label": "notices",                "slug": "/notices.php"},
    {"label": "active_tenders",         "slug": "/tenders.php"},

    # ── ACADEMICS ──
    {"label": "academics_home",         "slug": "/academics/"},
    {"label": "fee_structure",          "slug": "/academics/fee.php"},
    {"label": "syllabus",               "slug": "/academics/syllabus.php"},
    {"label": "academic_calendar",      "slug": "/academics/academic-calendar.php"},
    {"label": "time_table",             "slug": "/academics/timetable.php"},
    {"label": "exam_schedule",          "slug": "/academics/exam-schedule.php"},
    {"label": "results",                "slug": "/academics/results.php"},
    {"label": "anti_ragging",           "slug": "/academics/anti-ragging.php"},

    # ── ADMISSIONS ──
    {"label": "admissions",             "slug": "/admissions/"},
    {"label": "admission_courses",      "slug": "/admissions/courses.php"},
    {"label": "admission_counsellors",  "slug": "/admissions/counsellors.php"},
    {"label": "admission_procedure",    "slug": "/admissions/procedure.php"},

    # ── DEPARTMENTS ──
    # Mechanical
    {"label": "dept_mechanical",        "slug": "/department/mechanical/about.php"},
    {"label": "dept_mech_faculty",      "slug": "/department/mechanical/faculty.php"},
    {"label": "dept_mech_syllabus",     "slug": "/department/mechanical/syllabus.php"},
    {"label": "dept_mech_labs",         "slug": "/department/mechanical/labs.php"},

    # Textile
    {"label": "dept_textile",           "slug": "/text/about.php"},
    {"label": "dept_textile_faculty",   "slug": "/department/textile/faculty.php"},
    {"label": "dept_textile_syllabus",  "slug": "/department/textile/syllabus.php"},

    # Electronics & Communication
    {"label": "dept_ece",               "slug": "/department/ece/about.php"},
    {"label": "dept_ece_faculty",       "slug": "/department/ece/faculty.php"},
    {"label": "dept_ece_syllabus",      "slug": "/department/ece/syllabus.php"},
    {"label": "dept_ece_labs",          "slug": "/department/ece/labs.php"},

    # Civil
    {"label": "dept_civil",             "slug": "/department/civil/about.php"},
    {"label": "dept_civil_faculty",     "slug": "/department/civil/faculty.php"},
    {"label": "dept_civil_syllabus",    "slug": "/department/civil/syllabus.php"},
    {"label": "dept_civil_labs",        "slug": "/department/civil/labs.php"},
    {"label": "dept_civil_forms",       "slug": "/department/civil/forms.php"},
    {"label": "dept_civil_alumni",      "slug": "/department/civil/Alumni-Corner.php"},

    # CSE / AI & ML
    {"label": "dept_cse",               "slug": "/department/cse/about.php"},
    {"label": "dept_cse_faculty",       "slug": "/department/cse/faculty.php"},
    {"label": "dept_cse_syllabus",      "slug": "/department/cse/syllabus.php"},

    # ── FACILITIES ──
    {"label": "library",                "slug": "/facilities/library.php"},
    {"label": "computer_centre",        "slug": "/facilities/computer-centre.php"},
    {"label": "hostel",                 "slug": "/facilities/hostel.php"},
    {"label": "canteen",                "slug": "/facilities/canteen.php"},
    {"label": "smart_classrooms",       "slug": "/facilities/smart-classrooms.php"},
    {"label": "conference_hall",        "slug": "/facilities/conference-hall.php"},
    {"label": "guest_house",            "slug": "/facilities/guest-house.php"},
    {"label": "sports",                 "slug": "/facilities/sports.php"},

    # ── ADMINISTRATION ──
    {"label": "administration",         "slug": "/administration/"},
    {"label": "principal",              "slug": "/administration/principal.php"},
    {"label": "faculty_list",           "slug": "/administration/faculty.php"},
    {"label": "staff_list",             "slug": "/administration/staff.php"},

    # ── STUDENT CORNER ──
    {"label": "student_corner",         "slug": "/students/"},
    {"label": "scholarships",           "slug": "/students/scholarships.php"},
    {"label": "grievance",              "slug": "/students/grievance.php"},
    {"label": "ncc",                    "slug": "/students/ncc.php"},
    {"label": "student_clubs",          "slug": "/students/clubs.php"},

    # ── NIRF / AICTE / APPROVALS ──
    {"label": "nirf",                   "slug": "/nirf.php"},
    {"label": "aicte_approval",         "slug": "/academics/aicte-approval.php"},
    {"label": "hptu_affiliation",       "slug": "/academics/hptu-affiliation.php"},

    # ── ALUMNI ──
    {"label": "alumni",                 "slug": "/JNGEC%20Alumni.php"},

    # ── STARTUP / INCUBATION ──
    {"label": "startup_cell",           "slug": "/startup/"},
]


def scrape_page(label: str, slug: str) -> dict | None:
    url = BASE_URL + slug
    try:
        response = requests.get(url, headers=HEADERS, timeout=15, verify=False)
        # Skip pages that don't exist (404, 403, etc.)
        if response.status_code != 200:
            print(f"  [SKIP] {label} → HTTP {response.status_code}")
            return None
    except requests.RequestException as e:
        print(f"  [ERROR] {label} → {e}")
        return None
    #soup has basically the cleaned html content of the pages
    soup = BeautifulSoup(response.text, "html.parser")

    # Remove non-content tags
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "iframe"]):
        tag.decompose()

    # Extract clean text
    text = soup.get_text(separator="\n", strip=True)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    clean_text = "\n".join(lines)

    # Skip pages that came back empty or are just the nav/footer boilerplate
    if len(clean_text) < 100:
        print(f"  [SKIP] {label} → too little content ({len(clean_text)} chars)")
        return None

    # Collect PDF / document links on this page
    pdf_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if any(href.lower().endswith(ext) for ext in [".pdf", ".doc", ".docx"]):
            full_url = href if href.startswith("http") else BASE_URL + "/" + href.lstrip("/")
            pdf_links.append({"url": full_url, "text": a.get_text(strip=True)})

    return {
        "source_url":  url,
        "label":       label,
        "text":        clean_text,
        "pdf_links":   pdf_links,
        "scraped_at":  datetime.utcnow().isoformat(),
    }


def scrape_all() -> list[dict]:
    print(f"\n{'='*55}")
    print(f"  JNGEC Scraper — {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC")
    print(f"  Target: {len(PAGES)} pages")
    print(f"{'='*55}\n")

    results = []
    skipped = 0

    for page in PAGES:
        print(f"[→] Scraping: {page['label']}")
        data = scrape_page(page["label"], page["slug"])
        if data:
            results.append(data)
            print(f"  ✓ {len(data['text'])} chars | {len(data['pdf_links'])} PDF links")
        else:
            skipped += 1

    print(f"\n{'='*55}")
    print(f"  Done. Scraped: {len(results)} pages | Skipped: {skipped}")
    print(f"{'='*55}\n")
    return results


if __name__ == "__main__":
    results = scrape_all()

    # Save data to files
    os.makedirs("data/raw", exist_ok=True)
    for r in results:
        filename = f"data/raw/{r['label']}.json"
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(r, f, indent=4, ensure_ascii=False)
        print(f"Saved: {filename}")

    # Quick preview
    print("\n── PREVIEW (first 300 chars per page) ──\n")
    for r in results:
        print(f"[{r['label']}] {r['source_url']}")
        print(r['text'][:300])
        if r['pdf_links']:
            print(f"  PDFs: {[p['url'] for p in r['pdf_links'][:3]]}")
        print()