"""
Opportunity Scout — Agentic Version
Gemini decides what to search → Tavily searches live web → Gemini extracts opportunities.
No hardcoded URLs. Finds freshly posted programs the way you'd discover them on social.
100% free: Gemini 2.5 Flash (free tier) + Tavily (1000 searches/month free).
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
TAVILY_API_KEY  = os.environ["TAVILY_API_KEY"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]
SENDER_EMAIL    = os.environ["SENDER_EMAIL"]
GMAIL_APP_PW    = os.environ["GMAIL_APP_PASSWORD"]
SEEN_FILE       = Path("seen_opportunities.json")

# ── Profile ───────────────────────────────────────────────────────────────────

PROFILE = """
Ray is a Computer Science & Engineering student at Yale University (Ivy League).
- Skills: Python, C, React, Verilog/FPGA, data structures, computer vision, AI/ML
- Interests: AI/ML, game development, hardware, systems programming
- Affiliations: NSBE (National Society of Black Engineers) — member and leader
- Goals: stack resume with prestigious, selective, LinkedIn-worthy opportunities
- NOT relevant: HBCU-exclusive programs (Ray attends Yale, not an HBCU)
- Target: hackathons, fellowships, scholarships open to all universities,
  startup/VC programs, AI/ML research, corporate cohorts, conferences, sophmore-year
  student programs, apprenticeships
"""

# ── Step 1: Gemini generates search queries ───────────────────────────────────

QUERY_PROMPT = f"""You are an opportunity scout agent for this student:
{PROFILE}

Generate 12 diverse, specific search queries to find FRESHLY ANNOUNCED opportunities
that would be perfect for Ray. Think like someone searching for things they just saw
posted on LinkedIn, Twitter, or heard about from a friend — programs that just opened
applications, new hackathons just announced, fellowships with upcoming deadlines.

Mix these angles:
- Recently announced hackathons (e.g. "2026 AI hackathon applications open")
- Fellowships opening now (e.g. "engineering fellowship applications open 2026")  
- Startup/VC programs for students (e.g. "student startup program apply 2026")
- Scholarships with current deadlines (e.g. "CS scholarship open applications 2026")
- Corporate cohort programs (e.g. "Google fellowship program 2026 apply now")
- Research opportunities (e.g. "AI research program undergrad 2026 applications")
- Under-the-radar programs (e.g. "new fellowship program CS students 2026")
- Programs announced on LinkedIn recently (e.g. "fellowship program now accepting applications")

Return ONLY a JSON array of 12 query strings. No other text.
Example: ["query one", "query two", ...]
"""

def generate_search_queries(client) -> list[str]:
    print("🧠 Gemini generating search queries...")
    for attempt in range(1, 4):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=QUERY_PROMPT,
            )
            raw = response.text.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
            queries = json.loads(raw)
            print(f"  Generated {len(queries)} queries")
            return queries
        except Exception as e:
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                wait = 30 * attempt
                print(f"  503 on attempt {attempt}, retrying in {wait}s...")
                time.sleep(wait)
            else:
                print(f"  Query generation error: {e}")
                break
    # Fallback queries if Gemini fails
    return [
        "engineering fellowship applications open 2026",
        "AI hackathon 2026 apply now students",
        "CS undergraduate fellowship 2026 accepting applications",
        "startup program students 2026 apply",
        "tech scholarship open applications 2026",
        "software engineering fellowship now accepting 2026",
        "new hackathon announced 2026 undergraduate",
        "venture capital student program 2026",
        "AI research fellowship 2026 applications open",
        "coding competition prize money 2026",
        "diversity tech fellowship 2026 apply",
        "student innovation program 2026 applications",
        "software engineering summer internship 2027",
        "early career launchpad 2027",
        "2027 swe internship"
    ]

# ── Step 2: Tavily searches the live web ──────────────────────────────────────

def tavily_search(query: str) -> list[dict]:
    """Search Tavily and return list of {title, url, content} results."""
    try:
        r = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": TAVILY_API_KEY,
                "query": query,
                "search_depth": "basic",
                "max_results": 5,
                "include_raw_content": False,
            },
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
        return data.get("results", [])
    except Exception as e:
        print(f"  ⚠️  Tavily search failed for '{query}': {e}")
        return []

def run_all_searches(queries: list[str]) -> list[str]:
    """Run all queries. Returns list of text chunks (one per 3 queries) for batched extraction."""
    print(f"🔍 Running {len(queries)} Tavily searches...")
    chunks = []
    current_chunk = []

    for i, query in enumerate(queries, 1):
        results = tavily_search(query)
        if results:
            block = [f"[Search {i}: '{query}']"]
            for r in results:
                block.append(
                    f"TITLE: {r.get('title','')}\n"
                    f"URL: {r.get('url','')}\n"
                    f"SNIPPET: {r.get('content','')[:300]}"
                )
            current_chunk.append("\n".join(block))
            print(f"  Search {i}/{len(queries)}: {len(results)} results")
        else:
            print(f"  Search {i}/{len(queries)}: no results")

        # Bundle every 3 searches into one chunk for Gemini
        if len(current_chunk) == 3 or i == len(queries):
            chunks.append("\n\n".join(current_chunk))
            current_chunk = []

        if i < len(queries):
            time.sleep(1)

    return chunks

# ── Step 3: Gemini extracts opportunities from search results ─────────────────

EXTRACT_SYSTEM = """You are an elite opportunity scout for an ambitious Yale CS student.
You receive web search results containing links and snippets about various programs.

Extract every distinct, actionable opportunity and return a JSON array.
Each item must have exactly these keys:
  name        - full program name
  org         - sponsoring organization
  type        - one of: hackathon | fellowship | scholarship | startup | research | conference
  deadline    - deadline string if mentioned, "Rolling", or "Unknown"
  why_fit     - 1 sentence on why this fits Ray (Yale CS, NSBE, AI/ML, hardware)
  apply_url   - most direct application URL from the search results
  prestige    - "High" or "Medium" based on org reputation and selectivity
  linkedin    - punchy first-person post Ray could share if accepted, under 20 words
               (start with "Honored to..." or "Excited to...")

Rules:
- ONLY include real opportunities with actual application processes
- EXCLUDE HBCU-exclusive programs (Ray attends Yale)
- EXCLUDE expired programs with clearly past deadlines
- EXCLUDE generic job postings — only programs, fellowships, hackathons, scholarships
- If the same program appears in multiple search results, include it ONCE with best URL
- Return ONLY a valid JSON array — no markdown fences, no preamble, no commentary
"""

def extract_from_chunk(client, chunk: str, chunk_num: int, total: int) -> list[dict]:
    """Extract opportunities from one chunk of search results."""
    prompt = (
        f"Student profile:\n{PROFILE}\n\n"
        f"Web search results:\n{chunk}\n\n"
        "Extract all actionable opportunities. Return JSON array only."
    )

    for attempt in range(1, 5):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                config=types.GenerateContentConfig(
                    system_instruction=EXTRACT_SYSTEM
                ),
                contents=prompt,
            )
            raw = response.text.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
            result = json.loads(raw)
            print(f"  Chunk {chunk_num}/{total}: {len(result)} opportunities")
            return result

        except json.JSONDecodeError:
            print(f"  Chunk {chunk_num}/{total}: JSON parse error on attempt {attempt}")
            time.sleep(10)

        except Exception as e:
            if "503" in str(e) or "UNAVAILABLE" in str(e):
                wait = 30 * attempt
                print(f"  Chunk {chunk_num}/{total}: 503 attempt {attempt}, retrying in {wait}s...")
                time.sleep(wait)
            else:
                print(f"  Chunk {chunk_num}/{total}: error — {e}")
                return []

    print(f"  Chunk {chunk_num}/{total}: all retries exhausted")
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
        grouped.setdefault(opp.get("type", "other"), []).append(opp)

    sections = []
    for t, items in grouped.items():
        emoji = TYPE_EMOJI.get(t, "📌")
        cards = "".join([f"""
        <div style="border:1px solid #e5e7eb;border-radius:10px;
                    padding:16px 20px;margin-bottom:12px;">
          <div style="display:flex;justify-content:space-between;
                      align-items:flex-start;gap:12px;">
            <div>
              <p style="margin:0 0 2px;font-size:16px;font-weight:600;
                         color:#111;">{o.get('name','')}</p>
              <p style="margin:0;font-size:13px;color:#6b7280;">{o.get('org','')}</p>
            </div>
            <span style="font-size:11px;font-weight:600;
                         color:{'#16a34a' if o.get('prestige')=='High' else '#ca8a04'};
                         background:{'#f0fdf4' if o.get('prestige')=='High' else '#fefce8'};
                         padding:3px 8px;border-radius:20px;white-space:nowrap;">
              {o.get('prestige','').upper()}
            </span>
          </div>
          <p style="margin:10px 0 4px;font-size:13px;color:#374151;">
            🎯 {o.get('why_fit','')}</p>
          <p style="margin:0 0 10px;font-size:12px;color:#9ca3af;">
            ⏰ Deadline: {o.get('deadline','Unknown')}</p>
          <p style="margin:0 0 10px;font-size:12px;color:#6b7280;font-style:italic;">
            "{o.get('linkedin','')}"</p>
          <a href="{o.get('apply_url','#')}"
             style="display:inline-block;background:#111;color:#fff;
                    padding:7px 16px;border-radius:6px;font-size:12px;
                    font-weight:500;text-decoration:none;">
            Apply →
          </a>
        </div>""" for o in items])

        sections.append(f"""
        <h2 style="font-size:15px;font-weight:600;color:#111;margin:28px 0 12px;
                   padding-bottom:6px;border-bottom:2px solid #f3f4f6;">
          {emoji} {t.capitalize()}s
          <span style="font-size:12px;font-weight:400;color:#9ca3af;">
            ({len(items)} new)
          </span>
        </h2>{cards}""")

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
            Next report in ~2 days · Gemini + Tavily · 100% free</p>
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

    # Step 1: Gemini generates search queries tailored to Ray's profile
    queries = generate_search_queries(client)
    time.sleep(30)

    # Step 2: Tavily searches the live web — returns results in chunks of 3 queries
    chunks = run_all_searches(queries)

    if not chunks:
        print("No search results — exiting.")
        return

    # Step 3: Gemini extracts opportunities from each chunk separately
    # (smaller prompts = fewer 503s on free tier)
    print(f"\n🤖 Extracting from {len(chunks)} chunks...")
    all_opps = []
    for i, chunk in enumerate(chunks, 1):
        opps = extract_from_chunk(client, chunk, i, len(chunks))
        all_opps.extend(opps)
        if i < len(chunks):
            print("  ⏳ Waiting 30s...")
            time.sleep(30)

    print(f"\n✅ Total extracted: {len(all_opps)}")

    # Dedup against previously seen
    new_opps = [o for o in all_opps if opp_id(o) not in seen]
    print(f"📋 {len(new_opps)} new after dedup")
    for o in all_opps:
        seen.add(opp_id(o))
    save_seen(seen)

    if not new_opps:
        print("Nothing new this cycle.")
        return

    date_str = datetime.now().strftime("%b %d, %Y")
    html     = build_html_report(new_opps, date_str)
    subject  = f"🎯 Opportunity Scout — {len(new_opps)} new opps ({date_str})"
    send_email(html, subject)
    print("✅ Done.")

if __name__ == "__main__":
    main()
