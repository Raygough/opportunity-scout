"""
Opportunity Scout — 100% Free Version
Uses Gemini 2.5 Flash (free tier, no credit card) + direct site scraping.
Emails Ray a digest of new hackathons, fellowships, scholarships, and startup
programs every 2 days via GitHub Actions.
"""

import os
import json
import hashlib
import smtplib
import requests
from datetime import datetime
from pathlib import Path
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import google.generativeai as genai

# ── Config ────────────────────────────────────────────────────────────────────

GEMINI_API_KEY  = os.environ["GEMINI_API_KEY"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]
SENDER_EMAIL    = os.environ["SENDER_EMAIL"]
GMAIL_APP_PW    = os.environ["GMAIL_APP_PASSWORD"]

SEEN_FILE = Path("seen_opportunities.json")

# ── Scrape targets ────────────────────────────────────────────────────────────
# Mix of conventional sources, Reddit JSON feeds (no API key needed — just
# append .json to any subreddit URL), and early-signal community pages.
# Reddit feeds return the 25 hottest/newest posts; Gemini scans for opps.

SOURCES = [

    # ── Hackathons ─────────────────────────────────────────────────────────
    {
        "url": "https://devpost.com/hackathons?open_to[]=undergraduate&status[]=upcoming",
        "label": "Devpost — upcoming undergraduate hackathons",
    },
    {
        "url": "https://mlh.io/seasons/2026/events",
        "label": "MLH — official collegiate hackathon season",
    },

    # ── Fellowships & elite cohort programs ───────────────────────────────
    {
        "url": "https://www.mltfellows.org/career-prep/",
        "label": "MLT Career Prep Fellowship (top-tier, Ivy-friendly)",
    },
    {
        "url": "https://www.seofellowship.org/tech",
        "label": "SEO Tech Developer Program",
    },
    {
        "url": "https://fellows.kleinerperkins.com/",
        "label": "Kleiner Perkins Fellows (engineering + design)",
    },
    {
        "url": "https://www.8vc.com/fellows",
        "label": "8VC Fellowship (VC-backed, technical students)",
    },
    {
        "url": "https://neo.com/scholars",
        "label": "Neo Scholar (early-stage builders)",
    },
    {
        "url": "https://www.endeavor.org/",
        "label": "Endeavor — high-impact entrepreneur programs",
    },

    # ── Startup & VC programs ─────────────────────────────────────────────
    {
        "url": "https://www.startupschool.org/",
        "label": "Y Combinator Startup School",
    },
    {
        "url": "https://founders.inc/canopy",
        "label": "Founders Inc. Canopy (early-stage builders)",
    },

    # ── Research (AI/ML + hardware focus) ────────────────────────────────
    {
        "url": "https://www.nsfgrfp.org/",
        "label": "NSF Graduate Research Fellowship Program",
    },
    {
        "url": "https://studentresearchers.withgoogle.com/",
        "label": "Google Student Researcher Program",
    },
    {
        "url": "https://machinelearning.apple.com/updates/apple-scholars-aiml",
        "label": "Apple Scholars in AI/ML",
    },
    {
        "url": "https://www.microsoft.com/en-us/research/academic-program/research-fellows/",
        "label": "Microsoft Research Fellows",
    },

    # ── Scholarships (open to all universities) ───────────────────────────
    {
        "url": "https://buildyourfuture.withgoogle.com/scholarships",
        "label": "Google Scholarships (CS focus, all universities)",
    },
    {
        "url": "https://www.palantir.com/students/scholarship/",
        "label": "Palantir Scholarship for STEM diversity",
    },

    # ── Reddit — early signal, often posted before official announcements ─
    # Reddit's public .json endpoint requires no API key.
    {
        "url": "https://www.reddit.com/r/cscareerquestions/search.json?q=fellowship+OR+hackathon+OR+scholarship+OR+opportunity&sort=new&restrict_sr=1&limit=25",
        "label": "Reddit r/cscareerquestions — new fellowship/hackathon posts",
    },
    {
        "url": "https://www.reddit.com/r/MachineLearning/search.json?q=fellowship+OR+grant+OR+program+OR+competition&sort=new&restrict_sr=1&limit=25",
        "label": "Reddit r/MachineLearning — new program/competition posts",
    },
    {
        "url": "https://www.reddit.com/r/hackathon/new.json?limit=25",
        "label": "Reddit r/hackathon — newest posts",
    },
    {
        "url": "https://www.reddit.com/r/compsci/search.json?q=fellowship+OR+internship+OR+program+OR+scholarship&sort=new&restrict_sr=1&limit=25",
        "label": "Reddit r/compsci — new opportunity posts",
    },

    # ── Hacker News — early signal for startup programs & AI research ─────
    # HN's Algolia search API is free and requires no key.
    {
        "url": "https://hn.algolia.com/api/v1/search_by_date?query=fellowship+OR+hackathon+OR+scholarship&tags=story&hitsPerPage=20",
        "label": "Hacker News — recent fellowship/hackathon stories",
    },
    {
        "url": "https://hn.algolia.com/api/v1/search_by_date?query=AI+grant+OR+AI+fellowship+OR+research+program&tags=story&hitsPerPage=20",
        "label": "Hacker News — recent AI grant/research program stories",
    },

    # ── NSBE (Ray's org) ──────────────────────────────────────────────────
    {
        "url": "https://www.nsbe.org/career-center/scholarships-and-awards/",
        "label": "NSBE scholarships and awards (Ray is a member)",
    },

]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# ── Profile ───────────────────────────────────────────────────────────────────

PROFILE = """
Ray is a Computer Science & Engineering student at Yale University (Ivy League).
- Skills: Python, C, React, Verilog/FPGA, data structures, computer vision
- Interests: AI/ML, game development, hardware, systems programming
- Affiliations: NSBE (National Society of Black Engineers) member and leader
- Background: built React tools, FPGA projects, C data structures, computer vision research
- Goals: stack resume with prestigious, selective, LinkedIn-worthy opportunities
  that open doors at top companies and programs
- NOT relevant: HBCU-specific programs (Ray attends Yale)
- Target categories: hackathons, fellowships, scholarships (open to all universities),
  startup/VC programs, AI/ML research, corporate cohorts, conferences
"""

SYSTEM_PROMPT = """You are an elite opportunity scout. You are given raw text scraped
from opportunity websites, Reddit posts, and Hacker News stories. Extract every
distinct, actionable opportunity you can find and return them as a JSON array.

Each item must have exactly these keys:
  name        - full program name
  org         - sponsoring organization
  type        - one of: hackathon | fellowship | scholarship | startup | research | conference
  deadline    - deadline string, "Rolling", or "Unknown"
  why_fit     - 1 sentence on why this fits Ray (Yale CS, NSBE, AI/ML, hardware, Ivy League)
  apply_url   - direct application URL if present, else the source page URL
  prestige    - "High" or "Medium" (your honest assessment of selectivity / brand value)
  linkedin    - punchy first-person post Ray could share if accepted
               (start with "Honored..." or "Excited..." — keep it under 20 words)

Rules:
- EXCLUDE any program that is HBCU-exclusive (Ray attends Yale, not an HBCU)
- Only include real, actionable opportunities (not blog posts, job listings, or general info)
- Skip anything clearly expired or past its deadline
- For Reddit/HN sources, only extract if it's clearly an opportunity announcement,
  not just a discussion thread about opportunities in general
- Return ONLY a valid JSON array — no markdown fences, no preamble, no commentary
"""

# ── Scraping ──────────────────────────────────────────────────────────────────

def scrape(url: str, label: str) -> str:
    """Fetch a page or API and return trimmed text Gemini can read."""
    import re
    try:
        r = requests.get(url, headers=HEADERS, timeout=14)
        r.raise_for_status()
        content_type = r.headers.get("Content-Type", "")

        # ── Reddit JSON (.json endpoint) ──────────────────────────────────
        if "json" in content_type or url.endswith(".json") or ".json?" in url:
            try:
                data = r.json()
                lines = []

                # Reddit search/listing response
                if isinstance(data, dict) and "data" in data:
                    posts = data["data"].get("children", [])
                    for p in posts:
                        d = p.get("data", {})
                        title = d.get("title", "")
                        body  = d.get("selftext", "")[:300]
                        link  = d.get("url", "")
                        lines.append(f"TITLE: {title}\nBODY: {body}\nURL: {link}\n")

                # Hacker News Algolia response
                elif isinstance(data, dict) and "hits" in data:
                    for h in data["hits"]:
                        title = h.get("title", h.get("story_title", ""))
                        url_  = h.get("url", "")
                        text_ = h.get("story_text", "")[:200]
                        lines.append(f"TITLE: {title}\nURL: {url_}\nSNIPPET: {text_}\n")

                text = "\n".join(lines) if lines else str(data)[:4000]
                return f"[Source: {label}]\n{text[:6000]}"
            except Exception:
                pass  # Fall through to HTML stripping

        # ── Regular HTML page ─────────────────────────────────────────────
        text = re.sub(r"<[^>]+>", " ", r.text)
        text = re.sub(r"\s+", " ", text).strip()
        return f"[Source: {label}]\n{text[:6000]}"

    except Exception as e:
        print(f"  ⚠️  Could not scrape {label}: {e}")
        return f"[Source: {label}]\n(unavailable)"

# ── Gemini call ───────────────────────────────────────────────────────────────

def extract_opportunities(scraped_chunks: list[str]) -> list[dict]:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name="gemini-2.5-flash",
        system_instruction=SYSTEM_PROMPT,
    )

    combined = "\n\n".join(scraped_chunks)
    prompt = (
        f"Here is Ray's profile:\n{PROFILE}\n\n"
        f"Here is the scraped content from {len(scraped_chunks)} opportunity sources:\n\n"
        f"{combined}\n\n"
        "Extract all opportunities and return the JSON array."
    )

    print("🤖 Sending to Gemini 2.5 Flash...")
    response = model.generate_content(prompt)
    raw = response.text.strip().lstrip("```json").lstrip("```").rstrip("```").strip()

    try:
        opps = json.loads(raw)
        print(f"✅ Extracted {len(opps)} opportunities")
        return opps
    except json.JSONDecodeError as e:
        print(f"⚠️  JSON parse error: {e}\nRaw (first 500): {raw[:500]}")
        return []

# ── Dedup ─────────────────────────────────────────────────────────────────────

def load_seen() -> set:
    if SEEN_FILE.exists():
        return set(json.loads(SEEN_FILE.read_text()))
    return set()

def save_seen(seen: set):
    SEEN_FILE.write_text(json.dumps(list(seen)))

def opp_id(opp: dict) -> str:
    key = (opp.get("name", "") + opp.get("org", "")).lower().strip()
    return hashlib.md5(key.encode()).hexdigest()[:10]

# ── HTML report ───────────────────────────────────────────────────────────────

TYPE_EMOJI = {
    "hackathon":   "⚡",
    "fellowship":  "🏛️",
    "scholarship": "💰",
    "startup":     "🚀",
    "research":    "🔬",
    "conference":  "🎤",
}

def build_html_report(new_opps: list[dict], date_str: str) -> str:
    if not new_opps:
        return "<p>No new opportunities found this cycle. Check back in 2 days.</p>"

    grouped: dict[str, list] = {}
    for opp in new_opps:
        t = opp.get("type", "other")
        grouped.setdefault(t, []).append(opp)

    sections = []
    for t, items in grouped.items():
        emoji = TYPE_EMOJI.get(t, "📌")
        cards = []
        for o in items:
            high     = o.get("prestige") == "High"
            p_color  = "#16a34a" if high else "#ca8a04"
            p_bg     = "#f0fdf4" if high else "#fefce8"
            cards.append(f"""
            <div style="border:1px solid #e5e7eb;border-radius:10px;
                        padding:16px 20px;margin-bottom:12px;">
              <div style="display:flex;justify-content:space-between;
                          align-items:flex-start;gap:12px;">
                <div>
                  <p style="margin:0 0 2px;font-size:16px;font-weight:600;
                             color:#111;">{o.get('name','')}</p>
                  <p style="margin:0;font-size:13px;color:#6b7280;">
                    {o.get('org','')}</p>
                </div>
                <span style="font-size:11px;font-weight:600;color:{p_color};
                             background:{p_bg};padding:3px 8px;border-radius:20px;
                             white-space:nowrap;">
                  {o.get('prestige','').upper()}
                </span>
              </div>
              <p style="margin:10px 0 4px;font-size:13px;color:#374151;">
                🎯 {o.get('why_fit','')}</p>
              <p style="margin:0 0 10px;font-size:12px;color:#9ca3af;">
                ⏰ Deadline: {o.get('deadline','Unknown')}</p>
              <p style="margin:0 0 10px;font-size:12px;color:#6b7280;
                        font-style:italic;">
                "{o.get('linkedin','')}"</p>
              <a href="{o.get('apply_url','#')}"
                 style="display:inline-block;background:#111;color:#fff;
                        padding:7px 16px;border-radius:6px;font-size:12px;
                        font-weight:500;text-decoration:none;">
                Apply →
              </a>
            </div>""")

        sections.append(f"""
        <h2 style="font-size:15px;font-weight:600;color:#111;margin:28px 0 12px;
                   padding-bottom:6px;border-bottom:2px solid #f3f4f6;">
          {emoji} {t.capitalize()}s
          <span style="font-size:12px;font-weight:400;color:#9ca3af;">
            ({len(items)} new)
          </span>
        </h2>
        {"".join(cards)}
        """)

    return f"""<!DOCTYPE html><html><body
      style="margin:0;padding:0;background:#f9fafb;
             font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
    <div style="max-width:620px;margin:32px auto;background:#fff;
                border-radius:14px;border:1px solid #e5e7eb;overflow:hidden;">
      <div style="background:#111;padding:28px 32px;">
        <p style="margin:0 0 4px;font-size:11px;color:#6b7280;
                  letter-spacing:.08em;text-transform:uppercase;">
          Opportunity Scout</p>
        <h1 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#fff;">
          Your {date_str} digest</h1>
        <p style="margin:0;font-size:13px;color:#9ca3af;">
          {len(new_opps)} new opportunities across {len(grouped)} categories</p>
      </div>
      <div style="padding:24px 32px 32px;">
        {"".join(sections)}
        <div style="margin-top:32px;padding-top:20px;
                    border-top:1px solid #f3f4f6;text-align:center;">
          <p style="margin:0;font-size:12px;color:#d1d5db;">
            Next report in ~2 days · Powered by Gemini 2.5 Flash · 100% free
          </p>
        </div>
      </div>
    </div>
    </body></html>"""

# ── Email ─────────────────────────────────────────────────────────────────────

def send_email(html: str, subject: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = SENDER_EMAIL
    msg["To"]      = RECIPIENT_EMAIL
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(SENDER_EMAIL, GMAIL_APP_PW)
        server.sendmail(SENDER_EMAIL, RECIPIENT_EMAIL, msg.as_string())
    print(f"📧 Report sent to {RECIPIENT_EMAIL}")

# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    # 1. Scrape all sources
    print(f"🌐 Scraping {len(SOURCES)} opportunity sources...")
    chunks = [scrape(s["url"], s["label"]) for s in SOURCES]

    # 2. Extract with Gemini
    opps = extract_opportunities(chunks)
    if not opps:
        print("Nothing extracted — exiting.")
        return

    # 3. Dedup
    seen     = load_seen()
    new_opps = [o for o in opps if opp_id(o) not in seen]
    print(f"📋 {len(new_opps)} new (unseen) after dedup")

    for o in opps:
        seen.add(opp_id(o))
    save_seen(seen)

    # 4. Build + send report
    date_str = datetime.now().strftime("%b %d, %Y")
    html     = build_html_report(new_opps, date_str)
    subject  = f"🎯 Opportunity Scout — {len(new_opps)} new opps ({date_str})"
    send_email(html, subject)
    print("✅ Done.")

if __name__ == "__main__":
    main()
