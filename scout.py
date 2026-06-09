"""
Opportunity Scout — 100% Free Version
Uses google-genai (current SDK) + Gemini 2.5 Flash free tier.
Scrapes verified working sources, batches them to stay under rate limits,
and emails Ray a digest every 2 days via GitHub Actions.
"""

import os, json, hashlib, smtplib, time, requests, re
from datetime import datetime
from pathlib import Path
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from google import genai
from google.genai import types

# ── Config ────────────────────────────────────────────────────────────────────

GEMINI_API_KEY  = os.environ["GEMINI_API_KEY"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]
SENDER_EMAIL    = os.environ["SENDER_EMAIL"]
GMAIL_APP_PW    = os.environ["GMAIL_APP_PASSWORD"]
SEEN_FILE       = Path("seen_opportunities.json")

# ── Sources (verified working as of June 2026) ────────────────────────────────
# Batched into groups of ~4 to stay well under Gemini's free tier RPM limit.
# Each batch gets its own API call with a delay between them.

SOURCE_BATCHES = [

    # Batch 1 — Hackathons
    [
        {
            "url": "https://devpost.com/hackathons?open_to[]=undergraduate&status[]=upcoming",
            "label": "Devpost — upcoming undergraduate hackathons",
        },
        {
            "url": "https://www.mlh.com/seasons/2026/events",
            "label": "MLH — official 2026 collegiate hackathon season",
        },
        {
            "url": "https://devpost.com/c/artificial-intelligence",
            "label": "Devpost — AI/ML hackathons",
        },
    ],

    # Batch 2 — Elite fellowships
    [
        {
            "url": "https://www.kleinerperkins.com/fellows/",
            "label": "Kleiner Perkins Fellows (opens Sept each year, very prestigious)",
        },
        {
            "url": "https://neo.com/scholars",
            "label": "Neo Scholar — top CS undergrad builder program",
        },
        {
            "url": "https://www.mltfellows.org/career-prep/",
            "label": "MLT Career Prep Fellowship",
        },
        {
            "url": "https://fellows.breyer.com/",
            "label": "Breyer Capital Fellows — VC-backed student program",
        },
    ],

    # Batch 3 — Startup & VC programs
    [
        {
            "url": "https://www.startupschool.org/",
            "label": "Y Combinator Startup School",
        },
        {
            "url": "https://www.bvcp.vc/",
            "label": "Black Venture Capital Consortium program",
        },
        {
            "url": "https://www.correlation-one.com/data-science-for-all",
            "label": "Correlation One DS4A — data science fellowship",
        },
    ],

    # Batch 4 — Scholarships open to all universities
    [
        {
            "url": "https://buildyourfuture.withgoogle.com/scholarships",
            "label": "Google Scholarships — CS focus, all universities",
        },
        {
            "url": "https://www.palantir.com/students/scholarship/",
            "label": "Palantir Scholarship for STEM students",
        },
        {
            "url": "https://www.microsoft.com/en-us/diversity/programs/scholarships",
            "label": "Microsoft Scholarships",
        },
    ],

    # Batch 5 — Research & AI-specific programs
    [
        {
            "url": "https://research.google/programs-and-events/",
            "label": "Google Research programs and events",
        },
        {
            "url": "https://www.ai2incubator.com/",
            "label": "AI2 Incubator — Allen Institute for AI programs",
        },
        {
            "url": "https://www.nsbe.org/career-center/scholarships-and-awards/",
            "label": "NSBE scholarships and awards (Ray is a member/leader)",
        },
    ],

    # Batch 6 — Early signal: Hacker News (free API, no key needed)
    # These often surface new programs days before they appear on job boards.
    [
        {
            "url": "https://hn.algolia.com/api/v1/search_by_date?query=fellowship+scholarship+hackathon&tags=story&hitsPerPage=30",
            "label": "Hacker News — recent fellowship/scholarship/hackathon stories",
        },
        {
            "url": "https://hn.algolia.com/api/v1/search_by_date?query=AI+grant+research+program+student&tags=story&hitsPerPage=30",
            "label": "Hacker News — recent AI grant and research program stories",
        },
    ],
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# ── Profile ───────────────────────────────────────────────────────────────────

PROFILE = """
Ray is a Computer Science & Engineering student at Yale University (Ivy League).
- Skills: Python, C, React, Verilog/FPGA, data structures, computer vision, AI/ML
- Interests: AI/ML, game development, hardware, systems programming
- Affiliations: NSBE (National Society of Black Engineers) — member and leader
- Goals: stack resume with prestigious, selective, LinkedIn-worthy opportunities
- NOT relevant: HBCU-exclusive programs (Ray attends Yale, not an HBCU)
- Target: hackathons, fellowships, scholarships open to all universities,
  startup/VC programs, AI/ML research, corporate cohorts, conferences
"""

SYSTEM_PROMPT = """You are an elite opportunity scout for an ambitious Yale CS student.
You receive scraped text from opportunity websites and Hacker News.

Extract every distinct, actionable opportunity and return a JSON array.
Each item must have exactly these keys:
  name        - full program name
  org         - sponsoring organization
  type        - one of: hackathon | fellowship | scholarship | startup | research | conference
  deadline    - deadline string, "Rolling", or "Unknown"
  why_fit     - 1 sentence on why this fits Ray (Yale CS, NSBE, AI/ML, hardware)
  apply_url   - direct application URL if present, else source page URL
  prestige    - "High" or "Medium"
  linkedin    - punchy first-person line Ray could post if accepted, under 20 words
               (start with "Honored to..." or "Excited to...")

Rules:
- EXCLUDE HBCU-exclusive programs
- EXCLUDE expired opportunities with past deadlines
- EXCLUDE generic job postings and internship listings
- For HN: only extract if it's clearly an opportunity announcement, not a discussion
- Return ONLY valid JSON array — no markdown fences, no preamble, no extra text
"""

# ── Scraping ──────────────────────────────────────────────────────────────────

def scrape(url: str, label: str) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=14)
        r.raise_for_status()
        content_type = r.headers.get("Content-Type", "")

        # Hacker News Algolia JSON API
        if "json" in content_type and "hn.algolia" in url:
            data = r.json()
            lines = []
            for h in data.get("hits", []):
                title = h.get("title") or h.get("story_title", "")
                link  = h.get("url", "")
                snip  = (h.get("story_text") or "")[:150]
                if title:
                    lines.append(f"TITLE: {title}\nURL: {link}\n{snip}")
            text = "\n\n".join(lines)
            return f"[Source: {label}]\n{text[:5000]}"

        # Regular HTML page
        text = re.sub(r"<[^>]+>", " ", r.text)
        text = re.sub(r"\s+", " ", text).strip()
        return f"[Source: {label}]\n{text[:5000]}"

    except Exception as e:
        print(f"  ⚠️  {label}: {e}")
        return f"[Source: {label}]\n(unavailable)"

# ── Gemini extraction ─────────────────────────────────────────────────────────

def extract_from_batch(client, batch_chunks: list[str], batch_num: int) -> list[dict]:
    combined = "\n\n".join(batch_chunks)
    prompt = (
        f"Profile:\n{PROFILE}\n\n"
        f"Scraped content:\n{combined}\n\n"
        "Extract all actionable opportunities. Return JSON array only."
    )
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
            contents=prompt,
        )
        raw = response.text.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        result = json.loads(raw)
        print(f"  Batch {batch_num}: extracted {len(result)} opportunities")
        return result
    except json.JSONDecodeError:
        print(f"  Batch {batch_num}: JSON parse error, skipping")
        return []
    except Exception as e:
        print(f"  Batch {batch_num}: API error — {e}")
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
            high    = o.get("prestige") == "High"
            p_color = "#16a34a" if high else "#ca8a04"
            p_bg    = "#f0fdf4" if high else "#fefce8"
            cards.append(f"""
            <div style="border:1px solid #e5e7eb;border-radius:10px;padding:16px 20px;margin-bottom:12px;">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
                <div>
                  <p style="margin:0 0 2px;font-size:16px;font-weight:600;color:#111;">{o.get('name','')}</p>
                  <p style="margin:0;font-size:13px;color:#6b7280;">{o.get('org','')}</p>
                </div>
                <span style="font-size:11px;font-weight:600;color:{p_color};background:{p_bg};
                             padding:3px 8px;border-radius:20px;white-space:nowrap;">
                  {o.get('prestige','').upper()}
                </span>
              </div>
              <p style="margin:10px 0 4px;font-size:13px;color:#374151;">🎯 {o.get('why_fit','')}</p>
              <p style="margin:0 0 10px;font-size:12px;color:#9ca3af;">⏰ Deadline: {o.get('deadline','Unknown')}</p>
              <p style="margin:0 0 10px;font-size:12px;color:#6b7280;font-style:italic;">"{o.get('linkedin','')}"</p>
              <a href="{o.get('apply_url','#')}"
                 style="display:inline-block;background:#111;color:#fff;padding:7px 16px;
                        border-radius:6px;font-size:12px;font-weight:500;text-decoration:none;">
                Apply →
              </a>
            </div>""")

        sections.append(f"""
        <h2 style="font-size:15px;font-weight:600;color:#111;margin:28px 0 12px;
                   padding-bottom:6px;border-bottom:2px solid #f3f4f6;">
          {emoji} {t.capitalize()}s
          <span style="font-size:12px;font-weight:400;color:#9ca3af;">({len(items)} new)</span>
        </h2>{"".join(cards)}""")

    return f"""<!DOCTYPE html><html><body
      style="margin:0;padding:0;background:#f9fafb;
             font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
    <div style="max-width:620px;margin:32px auto;background:#fff;
                border-radius:14px;border:1px solid #e5e7eb;overflow:hidden;">
      <div style="background:#111;padding:28px 32px;">
        <p style="margin:0 0 4px;font-size:11px;color:#6b7280;
                  letter-spacing:.08em;text-transform:uppercase;">Opportunity Scout</p>
        <h1 style="margin:0 0 6px;font-size:22px;font-weight:700;color:#fff;">
          Your {date_str} digest</h1>
        <p style="margin:0;font-size:13px;color:#9ca3af;">
          {len(new_opps)} new opportunities across {len(grouped)} categories</p>
      </div>
      <div style="padding:24px 32px 32px;">
        {"".join(sections)}
        <div style="margin-top:32px;padding-top:20px;border-top:1px solid #f3f4f6;text-align:center;">
          <p style="margin:0;font-size:12px;color:#d1d5db;">
            Next report in ~2 days · Powered by Gemini 2.5 Flash · 100% free</p>
        </div>
      </div>
    </div></body></html>"""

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
    client = genai.Client(api_key=GEMINI_API_KEY)
    seen   = load_seen()
    all_opps = []

    print(f"🌐 Processing {len(SOURCE_BATCHES)} batches...")

    for i, batch in enumerate(SOURCE_BATCHES, 1):
        print(f"\nBatch {i}/{len(SOURCE_BATCHES)}")
        chunks = [scrape(s["url"], s["label"]) for s in batch]
        opps   = extract_from_batch(client, chunks, i)
        all_opps.extend(opps)

        # 30s delay between batches to stay under free tier RPM (5 req/min)
        if i < len(SOURCE_BATCHES):
            print("  ⏳ Waiting 30s before next batch...")
            time.sleep(30)

    print(f"\n✅ Total extracted: {len(all_opps)}")

    # Dedup
    new_opps = [o for o in all_opps if opp_id(o) not in seen]
    print(f"📋 {len(new_opps)} new after dedup")
    for o in all_opps:
        seen.add(opp_id(o))
    save_seen(seen)

    if not new_opps:
        print("Nothing new to report.")
        return

    date_str = datetime.now().strftime("%b %d, %Y")
    html     = build_html_report(new_opps, date_str)
    subject  = f"🎯 Opportunity Scout — {len(new_opps)} new opps ({date_str})"
    send_email(html, subject)
    print("✅ Done.")

if __name__ == "__main__":
    main()
