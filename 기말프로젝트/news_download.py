import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

# --------------------------------------------------
# Paths
# --------------------------------------------------
os.makedirs("data", exist_ok=True)

DATA_DIR = Path("data")
OUTPUT_FILE = DATA_DIR / "sector_news.csv"


# --------------------------------------------------
# Sector news queries
# 섹터 키워드 + 대표 종목 ticker 조합
# --------------------------------------------------
SECTOR_NEWS_QUERIES = {
    "Data Centers": 'data center REIT AI demand OR EQIX OR DLR',
    "Healthcare": 'healthcare REIT senior housing OR WELL OR VTR',
    "Industrial": 'industrial REIT logistics warehouse OR PLD OR FR',
    "Lodging / Resorts": 'hotel REIT travel demand OR HST OR RHP',
    "Office": 'office REIT vacancy rate OR BXP OR KRC',
    "Residential": 'residential REIT apartment rent OR AVB OR EQR',
    "Retail": 'retail REIT shopping center consumer spending OR SPG OR REG',
    "Self Storage": 'self storage REIT demand OR PSA OR EXR',
    "Specialty": 'specialty REIT cell tower casino net lease OR AMT OR CCI OR O',
}


def clean_text(text):
    if text is None:
        return ""
    return " ".join(str(text).replace("\n", " ").replace("\r", " ").split())


def fetch_google_news_rss(query, max_articles=5):
    """
    Google News RSS 기반 기사 수집.
    별도 API key 없이 동작.
    """
    encoded_query = urllib.parse.quote(query)

    url = (
        "https://news.google.com/rss/search?"
        f"q={encoded_query}"
        "&hl=en-US"
        "&gl=US"
        "&ceid=US:en"
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        xml_data = response.read()

    root = ET.fromstring(xml_data)

    channel = root.find("channel")
    if channel is None:
        return []

    items = channel.findall("item")

    articles = []

    for item in items[:max_articles]:
        title = clean_text(item.findtext("title"))
        link = clean_text(item.findtext("link"))
        published = clean_text(item.findtext("pubDate"))
        description = clean_text(item.findtext("description"))

        source_node = item.find("source")
        source = clean_text(source_node.text if source_node is not None else "")

        articles.append(
            {
                "title": title,
                "source": source,
                "published": published,
                "link": link,
                "summary": description,
            }
        )

    return articles


def build_sector_news():
    rows = []

    for sector, query in SECTOR_NEWS_QUERIES.items():
        print(f"Fetching news for {sector}...")

        try:
            articles = fetch_google_news_rss(query, max_articles=5)

            for article in articles:
                rows.append(
                    {
                        "sector": sector,
                        "query": query,
                        "title": article["title"],
                        "source": article["source"],
                        "published": article["published"],
                        "summary": article["summary"],
                        "link": article["link"],
                    }
                )

            time.sleep(1)

        except Exception as e:
            print(f"Error fetching {sector}: {e}")
            rows.append(
                {
                    "sector": sector,
                    "query": query,
                    "title": None,
                    "source": None,
                    "published": None,
                    "summary": f"Error: {e}",
                    "link": None,
                }
            )

    df = pd.DataFrame(rows)

    # 중복 기사 제거
    df = df.drop_duplicates(subset=["title", "link"])

    df.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

    print(f"Saved: {OUTPUT_FILE}")
    print(df.head())

    return df


if __name__ == "__main__":
    build_sector_news()