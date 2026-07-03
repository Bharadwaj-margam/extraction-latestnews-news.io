import json
import os
import time
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from google import genai
from docx import Document  # type: ignore
from typing import List
from pydantic import BaseModel

# ==========================
# Pydantic Schemas for Structured Output
# ==========================

class LocationInfo(BaseModel):
    city: str
    state: str

class ProcessedArticle(BaseModel):
    index: int
    processed_text: str
    category: str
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
# ==========================
# Load Raw News and Existing Processed News
# ==========================

raw_path = Path(__file__).parent.parent / "output" / "raw_news.json"

with open(raw_path, "r", encoding="utf-8") as file:
    raw_news = json.load(file)

print(f"✅ Loaded {len(raw_news)} raw articles.")

output_dir = Path(__file__).parent.parent / "output"
output_path_json = output_dir / "processed_news.json"
output_path_txt = output_dir / "processed_news.txt"

existing_processed_news = []
if output_path_json.exists():
    try:
        with open(output_path_json, "r", encoding="utf-8") as file:
            existing_processed_news = json.load(file)
    except Exception as e:
        print(f"⚠️ Error loading existing processed news: {e}")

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
                    "city": ai_data.get("location", {}).get("city", "") if ai_data.get("location") else "",
                    "state": ai_data.get("location", {}).get("state", "") if ai_data.get("location") else ""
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

# Save JSON
with open(output_path_json, "w", encoding="utf-8") as file:
    json.dump(
        processed_news,
        file,
        indent=4,
        ensure_ascii=False
    )

# Save TXT (Detailed Report Format)
with open(output_path_txt, "w", encoding="utf-8") as file:
    file.write("=" * 80 + "\n")
    file.write("TV9 PERSONA PROCESSED NEWS REPORT\n")
    file.write(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    file.write("=" * 80 + "\n\n")

    for idx, article in enumerate(processed_news, 1):
        category = article.get("category") or "General"
        city = article.get("location", {}).get("city") or ""
        state = article.get("location", {}).get("state") or ""
        location = f"{city}, {state}".strip(", ")
        location_str = f" [{location}]" if location else ""

        file.write(f"{idx}. [{category}]{location_str}\n")
        file.write("-" * 80 + "\n")
        file.write(f"{article.get('processed_text', '')}\n\n")
        file.write(f"Original Source: {article.get('source', 'Unknown')}\n")
        if article.get("url"):
            file.write(f"Link: {article.get('url')}\n")
        file.write("=" * 80 + "\n\n")

if len(raw_news) > 0:
    print(f"\n✅ Successfully processed {len(new_processed_news)} new articles. Total stored: {len(processed_news)}.")
else:
    print(f"\n✅ No updates needed. Total articles maintained: {len(processed_news)}.")
print("✅ Saved to output/processed_news.json")
print("✅ Saved to output/processed_news.txt")