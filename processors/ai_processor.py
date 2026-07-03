import json
import os
import sys
import time
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from google import genai
from docx import Document  # type: ignore
from typing import List, Literal
from pydantic import BaseModel

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# ==========================
# Pydantic Schemas for Structured Output
# ==========================

class LocationInfo(BaseModel):
    city: str
    state: str

class ProcessedArticle(BaseModel):
    index: int
    processed_text: str
    category: Literal["World", "Technology", "Finance", "Science", "Health", "Culture", "Breaking", "Politics"]
    people: List[str]
    location: LocationInfo

# ==========================
# Load Environment Variables
# ==========================

env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)

# ==========================
# Gemini Client
# ==========================

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

# ==========================
# Read TV9 Persona DOCX
# ==========================

def load_tv9_persona():

    doc_path = (
        Path(__file__).parent.parent
        / "prompts"
        / "No1_Persona-Suite-v1.docx"
    )

    document = Document(doc_path)

    text = []

    for para in document.paragraphs:
        if para.text.strip():
            text.append(para.text.strip())

    return "\n".join(text)


tv9_prompt = load_tv9_persona()

print("✅ Loaded TV9 Persona DOCX")

def clean_location_field(val):
    if not val:
        return ""
    v = str(val).strip()
    if v.lower() in ("unknown", "unknown city", "unknown state", "n/a", "none", "null", "not available", "not specified"):
        return ""
    return v

if len(sys.argv) > 1:
    timestamp_str = sys.argv[1]
else:
    now = datetime.now()
    timestamp_str = f"{now.day}-{now.month}-{str(now.year)[2:]}_{now.strftime('%H-%M')}"

# ==========================
# Load Raw News and Existing Processed News
# ==========================

output_dir = Path(__file__).parent.parent / "output"
raw_path = output_dir / f"raw_news_{timestamp_str}.json"

if not raw_path.exists() and output_dir.exists():
    raw_files = sorted(output_dir.glob("raw_news_*.json"), key=os.path.getmtime)
    if raw_files:
        raw_path = raw_files[-1]

with open(raw_path, "r", encoding="utf-8") as file:
    raw_news = json.load(file)

print(f"✅ Loaded {len(raw_news)} raw articles from {raw_path.name}.")

existing_processed_news = []
if output_dir.exists():
    processed_files = sorted(output_dir.glob("processed_news_*.json"), key=os.path.getmtime)
    available_files = [f for f in processed_files if timestamp_str not in f.name]
    if available_files:
        latest_file = available_files[-1]
        try:
            with open(latest_file, "r", encoding="utf-8") as file:
                existing_processed_news = json.load(file)
            print(f"✅ Loaded {len(existing_processed_news)} existing processed articles from {latest_file.name}.")
        except Exception as e:
            print(f"⚠️ Error loading existing processed news from {latest_file.name}: {e}")

# ==========================
# Process Articles in a Single Batch Call
# ==========================

processed_news = []
new_processed_news = []

if len(raw_news) == 0:
    print("ℹ️ No new articles to process. Keeping existing news.")
    processed_news = existing_processed_news
else:
    articles_batch = []
    for idx, article in enumerate(raw_news):
        articles_batch.append({
            "index": idx,
            "id": article.get("id"),
            "raw_text": article.get("raw_text")
        })

    formatted_articles_json = json.dumps(articles_batch, indent=2, ensure_ascii=False)

    prompt = f"""
{tv9_prompt}

Rewrite the following list of news articles according to the above persona. 
Translate/rewrite the text to Telugu as described in the persona.

For each article:
- Extract the specific Indian city and state if they are explicitly mentioned in the article.
- If the city or state is not explicitly mentioned, set it to an empty string ("") instead of "Unknown" or "N/A".
- Classify the article strictly into one of these categories: "World", "Technology", "Finance", "Science", "Health", "Culture", "Breaking", "Politics".
- If the article does not fit cleanly (e.g. Sports, Entertainment), categorize it under "Culture" or "World".

Process each article independently, and return the output as a valid JSON array of objects in the same order as the input.

News Articles to Process:
{formatted_articles_json}
"""

    ai_results = None
    max_retries = 3
    for attempt in range(max_retries):
        try:
            print(f"📡 Sending batch of {len(raw_news)} articles to Gemini API (Attempt {attempt+1}/{max_retries})...")
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "response_schema": list[ProcessedArticle]  # type: ignore
                }
            )

            if not response.text:
                raise ValueError("Empty response received from Gemini API")
            response_text = response.text.strip()
            ai_results = json.loads(response_text)
            break
        except Exception as e:
            print(f"⚠️ Batch processing error: {e}")
            if "RESOURCE_EXHAUSTED" in str(e) or "quota" in str(e).lower():
                print("Switching model to gemini-1.5-flash due to rate limits...")
                try:
                    response = client.models.generate_content(
                        model="gemini-1.5-flash",
                        contents=prompt,
                        config={
                            "response_mime_type": "application/json",
                            "response_schema": list[ProcessedArticle]  # type: ignore
                        }
                    )
                    if not response.text:
                        raise ValueError("Empty response received from Gemini API")
                    response_text = response.text.strip()
                    ai_results = json.loads(response_text)
                    break
                except Exception as ex:
                    print(f"⚠️ Fallback to gemini-1.5-flash failed: {ex}")
            
            if attempt < max_retries - 1:
                print("Waiting 5 seconds before retrying...")
                time.sleep(5)
            else:
                print("❌ Failed to process articles in batch after all attempts.")

    if ai_results:
        results_by_index = {item.get("index"): item for item in ai_results if "index" in item}

        for idx, article in enumerate(raw_news):
            ai_data = results_by_index.get(idx) or {}
            
            final_article = {
                "id": article.get("id"),
                "raw_text": article.get("raw_text"),
                "processed_text": ai_data.get("processed_text", ""),
                "sender": True,
                "source": article.get("source"),
                "category": ai_data.get("category", ""),
                "people": ai_data.get("people", []),
                "timestamp": datetime.now().isoformat(),
                "location": {
                    "city": clean_location_field(ai_data.get("location", {}).get("city", "")) if ai_data.get("location") else "",
                    "state": clean_location_field(ai_data.get("location", {}).get("state", "")) if ai_data.get("location") else ""
                },
                "url": article.get("article_url")
            }
            new_processed_news.append(final_article)

    # Combine new articles at the top of existing articles
    processed_news = new_processed_news + existing_processed_news

    # Cap at latest 50 articles
    MAX_ARTICLES = 50
    if len(processed_news) > MAX_ARTICLES:
        print(f"ℹ️ Capping news list to latest {MAX_ARTICLES} articles (trimmed {len(processed_news) - MAX_ARTICLES}).")
        processed_news = processed_news[:MAX_ARTICLES]

# ==========================
# Save JSON and TXT
# ==========================

# Save JSON (timestamped)
output_path_json_ts = output_dir / f"processed_news_{timestamp_str}.json"
with open(output_path_json_ts, "w", encoding="utf-8") as file:
    json.dump(
        processed_news,
        file,
        indent=4,
        ensure_ascii=False
    )

# Build TXT content
txt_content = []
txt_content.append("=" * 80 + "\n")
txt_content.append("TV9 PERSONA PROCESSED NEWS REPORT\n")
txt_content.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
txt_content.append("=" * 80 + "\n\n")

for idx, article in enumerate(processed_news, 1):
    category = article.get("category") or "General"
    city = article.get("location", {}).get("city") or ""
    state = article.get("location", {}).get("state") or ""
    location = f"{city}, {state}".strip(", ")
    location_str = f" [{location}]" if location else ""

    txt_content.append(f"{idx}. [{category}]{location_str}\n")
    txt_content.append("-" * 80 + "\n")
    txt_content.append(f"{article.get('processed_text', '')}\n\n")
    txt_content.append(f"Original Source: {article.get('source', 'Unknown')}\n")
    if article.get("url"):
        txt_content.append(f"Link: {article.get('url')}\n")
    txt_content.append("=" * 80 + "\n\n")

full_txt = "".join(txt_content)

# Save TXT (timestamped)
output_path_txt_ts = output_dir / f"processed_news_{timestamp_str}.txt"
with open(output_path_txt_ts, "w", encoding="utf-8") as file:
    file.write(full_txt)

if len(raw_news) > 0:
    print(f"\n✅ Successfully processed {len(new_processed_news)} new articles. Total stored: {len(processed_news)}.")
else:
    print(f"\n✅ No updates needed. Total articles maintained: {len(processed_news)}.")
print(f"✅ Saved to output/processed_news_{timestamp_str}.json")
print(f"✅ Saved to output/processed_news_{timestamp_str}.txt")