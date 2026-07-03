import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Load .env
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

API_KEY = os.getenv("NEWSDATA_API_KEY")


def fetch_news():

    url = "https://newsdata.io/api/1/latest"

    params = {
        "apikey": API_KEY,
        "language": "en",
        "country": "in"
    }

    response = requests.get(url, params=params)

    if response.status_code != 200:
        print("Error:", response.status_code)
        return None

    return response.json()


if __name__ == "__main__":
    news = fetch_news()

    if news:
        print(news)