"""Find new US internships for one summer from companies' public job feeds.

Usage: python3 checker.py [output folder]
Reads companies.json and writes jobs.json (every match ever seen) and
latest.md (what is new in this run) to the output folder.
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

YEAR = "2027"
MAX_POSTING = 8000

INTERN = re.compile(r"\b(interns?|internships?|co-?ops?)\b", re.I)
OTHER_TERM = re.compile(r"\b(winter|spring|fall|autumn|off[- ]cycle)\b", re.I)
GRAD = re.compile(r"\b(ph\.?d|doctoral|master['’]?s|mba)\b|\bMS\b|\bM\.S\.", re.I)
UNDERGRAD = re.compile(r"\b(undergrad(uate)?s?|bachelor['’]?s?|UG|BS|BA|B\.S\.)\b", re.I)

# The first tag whose pattern matches the title wins. No match means skipped.
ROLES = [
    ("AI/ML", r"\b(ai|ml|machine learning|deep learning|llm|nlp|applied scientist|research (engineer|scientist|intern))\b"),
    ("Quant", r"\b(quant\w*|trad(er|ing)|algorithm\w*|systematic)\b"),
    ("Data", r"\b(data|analytics)\b"),
    ("SWE", r"\b(software|engineer(ing)?|developer|swe|full[- ]?stack|front[- ]?end|back[- ]?end|platform|infrastructure|security|programmer)\b"),
]
NOT_FOR_ME = re.compile(
    r"\b(marketing|sales|recruit\w*|legal|accounting|human resources|hardware|"
    r"mechanical|electrical|fpga|asic|designer|product design|writer)\b", re.I)

STATES = ("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV "
          "NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC").split()
US_NAMES = re.compile(
    r"\b(united states|usa|u\.s\.a?\.?|new york|nyc|san francisco|sf|bay area|chicago|seattle|boston|"
    r"austin|houston|dallas|los angeles|san diego|san jose|palo alto|menlo park|mountain view|"
    r"redwood city|sunnyvale|santa clara|bellevue|atlanta|denver|miami|philadelphia|bala cynwyd|"
    r"greenwich|stamford|washington|pittsburgh|california|texas|illinois|massachusetts|connecticut)\b", re.I)
US_CODE = re.compile(r"(\bUS\b|,\s*(%s)\b)" % "|".join(STATES))
ABROAD = re.compile(
    r"\b(canada|toronto|montreal|vancouver|mexico|united kingdom|uk|london|bristol|ireland|dublin|"
    r"germany|berlin|munich|france|paris|netherlands|amsterdam|switzerland|zurich|poland|warsaw|"
    r"spain|israel|tel aviv|india|bengaluru|bangalore|mumbai|gurugram|hyderabad|singapore|"
    r"hong kong|china|shanghai|japan|tokyo|korea|seoul|australia|sydney|brazil|qatar|doha)\b", re.I)


def is_us(location):
    """True if any listed place is in the US, or if no real place is given."""
    places = [p.strip() for p in re.split(r"[;•|/\n]|\bor\b", location or "") if p.strip()]
    if not places or all(re.fullmatch(r"remote|hybrid|on-?site", p, re.I) for p in places):
        return True
    for place in places:
        if re.search(r"\bunited states\b|\bUSA\b", place, re.I):
            return True
        if not ABROAD.search(place) and (US_NAMES.search(place) or US_CODE.search(place)):
            return True
    return False


def right_term(title, posting):
    """Keep summers of YEAR, and postings that never say which term they are for."""
    years = set(re.findall(r"\b20[2-3]\d\b", title))
    if years and YEAR not in years:
        return False
    if OTHER_TERM.search(title) and not re.search(r"\bsummer\b", title, re.I):
        return False
    if not years:
        summers = set(re.findall(r"\bsummer (?:of )?(20[2-3]\d)\b", posting, re.I))
        if summers and YEAR not in summers:
            return False
    return True


def role_tag(title):
    if NOT_FOR_ME.search(title):
        return None
    return next((tag for tag, pattern in ROLES if re.search(pattern, title, re.I)), None)


def rejection(job):
    """Why a job is not wanted, or None if it is."""
    title = job["title"]
    if not (INTERN.search(title) or INTERN.search(job["type"])):
        return "not an internship"
    if not is_us(job["location"]):
        return "outside the US"
    if not right_term(title, job["posting"]):
        return "different term"
    if GRAD.search(title) and not UNDERGRAD.search(title):
        return "graduate students only"
    if not role_tag(title):
        return "different kind of role"
    return None


def plain(text):
    """Greenhouse sends HTML that is itself escaped, so unescape before removing tags."""
    text = html.unescape(text or "")
    text = re.sub(r"(?i)<(br|/p|/li|/h\d|/div)[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def get_json(url, tries=3):
    request = urllib.request.Request(url, headers={"User-Agent": "job-checker"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code < 500 and error.code != 429 or attempt == tries - 1:
                raise
        except (OSError, ValueError):
            if attempt == tries - 1:
                raise
        time.sleep(3 * (attempt + 1))


def greenhouse(board):
    data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
    for job in data["jobs"]:
        # Some firms, such as Jane Street, only say "internship" in a custom type field.
        types = [str(m.get("value") or "") for m in job.get("metadata") or []
                 if "type" in (m.get("name") or "").lower()]
        yield {
            "id": str(job["id"]), "title": job["title"].strip(), "url": job["absolute_url"],
            "location": (job.get("location") or {}).get("name") or "", "type": " ".join(types),
            "posted": (job.get("first_published") or "")[:10], "posting": plain(job.get("content")),
        }


def ashby(board):
    data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
    for job in data["jobs"]:
        if job.get("isListed") is False:
            continue
        places = [job.get("location")] + [p.get("location") for p in job.get("secondaryLocations") or []]
        yield {
            "id": job["id"], "title": job["title"].strip(), "url": job["jobUrl"],
            "location": "; ".join(p for p in places if p), "type": job.get("employmentType") or "",
            "posted": (job.get("publishedAt") or "")[:10], "posting": (job.get("descriptionPlain") or "").strip(),
        }


SOURCES = {"greenhouse": greenhouse, "ashby": ashby}


def check(companies, known, today, sources=SOURCES):
    """Update `known` in place. Returns new job keys, warnings and near misses."""
    new, warnings, skipped = [], [], []
    for company in companies:
        name, prefix = company["name"], f"{company['source']}-{company['board']}-"
        try:
            jobs = list(sources[company["source"]](company["board"]))
        except Exception as error:  # one broken feed must not stop the others
            warnings.append(f"{name}: could not read the feed ({type(error).__name__}: {error})")
            continue
        if not jobs:
            warnings.append(f"{name}: the feed is empty")
            continue
        live = set()
        for job in jobs:
            reason = rejection(job)
            if reason:
                if reason == "different kind of role":
                    skipped.append(f"{name}: {job['title']}")
                continue
            key = prefix + job["id"]
            live.add(key)
            if key not in known:
                new.append(key)
            known[key] = {
                "company": name, "title": job["title"], "url": job["url"], "location": job["location"],
                "posted": job["posted"], "found": known.get(key, {}).get("found", today),
                "tags": list(dict.fromkeys(company.get("tags", []) + [role_tag(job["title"])])),
                "termStated": YEAR in job["title"] or YEAR in job["posting"],
                "open": True, "posting": job["posting"][:MAX_POSTING],
            }
        for key, job in known.items():
            if key.startswith(prefix) and key not in live and job["open"]:
                job["open"], job["closed"] = False, today
    return new, warnings, skipped


def report(known, new, warnings, skipped, today):
    clean = lambda s: re.sub(r"([\[\]|<>*_`])", r"\\\1", s)
    lines = [f"# {today}: {len(new)} new, {sum(j['open'] for j in known.values())} open", ""]
    for key in sorted(new, key=lambda k: known[k]["posted"], reverse=True):
        job = known[key]
        note = "" if job["termStated"] else " (term not stated, check it)"
        lines.append(f"- **{clean(job['company'])}**: [{clean(job['title'])}]({job['url']}), "
                     f"{clean(job['location'])}, posted {job['posted'] or 'date unknown'}{note}")
    if warnings:
        lines += ["", "## Problems", ""] + [f"- {clean(w)}" for w in warnings]
    if skipped:
        lines += ["", "## US internships skipped as a different kind of role", ""] + [f"- {clean(s)}" for s in skipped]
    return "\n".join(lines) + "\n"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")
    out.mkdir(parents=True, exist_ok=True)
    companies = json.loads((Path(__file__).parent / "companies.json").read_text())
    store = out / "jobs.json"
    known = json.loads(store.read_text())["jobs"] if store.exists() else {}
    now = datetime.now(timezone.utc)
    new, warnings, skipped = check(companies, known, now.date().isoformat())
    text = report(known, new, warnings, skipped, now.date().isoformat())
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write(text)
    if len(warnings) == len(companies):
        sys.exit("Every feed failed, so nothing was saved.")
    store.write_text(json.dumps({"checked": now.isoformat(timespec="seconds"), "jobs": known}, indent=1, ensure_ascii=False))
    (out / "latest.md").write_text(text)


if __name__ == "__main__":
    main()
