import json
import sys
from pathlib import Path
from datetime import datetime, timezone

from collectors.newsdata_collector import fetch_news

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')


def convert_news():

    response = fetch_news()

    if response is None:
        return

    articles = response.get("results", [])

    # Load existing processed article IDs from all archived processed files
    output_dir = Path(__file__).parent.parent / "output"
    processed_ids = set()
    if output_dir.exists():
        for file_path in output_dir.glob("processed_news_*.json"):
            try:
                with open(file_path, "r", encoding="utf-8") as file:
                    existing_news = json.load(file)
                    processed_ids.update(item.get("id") for item in existing_news if item.get("id"))
            except Exception as e:
                print(f"⚠️ Error reading existing processed news from {file_path.name}: {e}")

    # Filter out already processed articles
    new_articles = [art for art in articles if art.get("article_id") not in processed_ids]
    print(f"ℹ️ Found {len(new_articles)} new articles out of {len(articles)} total fetched.")

    raw_news = []

    for article in new_articles:

        raw_news.append({

            "id": article.get("article_id"),

            "raw_text":
                f"{article.get('title', '')}\n\n{article.get('description', '')}",

            "processed_text": "",

            "sender": True,

            "source": article.get("source_name"),

            "category":
                article.get("category", [""])[0]
                if article.get("category")
                else "",

            "people": [],

            "location": {

                "city": "",

                "state": "",

                "country":
                    article.get("country", [""])[0]
                    if article.get("country")
                    else ""

            },

            "language": article.get("language"),

            "keywords": [],

            "image_url": article.get("image_url"),

            "article_url": article.get("link"),

            "published_at": article.get("pubDate"),

            "timestamp": datetime.now(timezone.utc).isoformat(),

            "status": "raw"

        })

    # Ensure output directory exists
    output_dir = Path(__file__).parent.parent / "output"
    output_dir.mkdir(exist_ok=True)

    if len(sys.argv) > 1:
        timestamp_str = sys.argv[1]
    else:
        now = datetime.now()
        timestamp_str = f"{now.day}-{now.month}-{str(now.year)[2:]}_{now.strftime('%H-%M')}"

    # Save raw news (timestamped)
    with open(output_dir / f"raw_news_{timestamp_str}.json", "w", encoding="utf-8") as file:
        json.dump(raw_news, file, indent=4, ensure_ascii=False)

    print(f"✅ {len(raw_news)} new articles saved to output/raw_news_{timestamp_str}.json")


if __name__ == "__main__":

    convert_news()