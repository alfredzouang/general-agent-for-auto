import json
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from langchain_core.tools import tool

from agents.logging.logging_init import get_logger
from agents.utils.google_news_utils import getNewsData

logger = get_logger("news_services")


def _default_dates(start_date: Optional[str], end_date: Optional[str]) -> tuple[str, str]:
    """
    Provide default date range (last 7 days) if not provided.
    Returns yyyy-mm-dd strings.
    """
    try:
        if end_date is None:
            end_dt = datetime.now()
        else:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    except Exception:
        end_dt = datetime.now()

    try:
        if start_date is None:
            start_dt = end_dt - timedelta(days=7)
        else:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    except Exception:
        start_dt = end_dt - timedelta(days=7)

    return start_dt.strftime("%Y-%m-%d"), end_dt.strftime("%Y-%m-%d")


class NewsService:
    @staticmethod
    @tool(name_or_callable="get_news_by_query", description="Get news articles for a given query and date range, returning a News Card payload.")
    def get_news_by_query(query: str, start_date: Optional[str] = None, end_date: Optional[str] = None) -> str:
        """
        Fetch news using Google News scraping utility.
        Returns a JSON string with keys:
          - type: 'news_result'
          - message: a human-readable summary
          - news: array of NewsArticle-like dicts:
              {
                'title': str,
                'url': str,
                'summary': Optional[str],
                'source': Optional[str],
                'published_at': Optional[str]
              }
        """
        try:
            if not query or not isinstance(query, str):
                return json.dumps({"type": "error", "message": "Parameter 'query' must be a non-empty string."}, ensure_ascii=False)

            s, e = _default_dates(start_date, end_date)
            logger.info(f"Fetching Google News for query='{query}', start={s}, end={e}")

            raw_results = getNewsData(query, s, e) or []

            articles: List[Dict[str, Any]] = []
            for item in raw_results:
                try:
                    url = item.get("link")
                    title = item.get("title")
                    if not url or not title:
                        continue
                    articles.append(
                        {
                            "title": title,
                            "url": url,
                            "summary": item.get("snippet"),
                            "source": item.get("source"),
                            # Note: google result 'date' may be relative text; pass through as-is
                            "published_at": item.get("date"),
                        }
                    )
                except Exception as ie:
                    logger.error(f"Error mapping news item: {ie}")
                    continue

            count = len(articles)
            if count == 0:
                message = f"No news found for '{query}' between {s} and {e}."
            else:
                preview_titles = [a["title"] for a in articles[:5]]
                message_lines = [
                    f"Found {count} news articles for '{query}' between {s} and {e}.",
                    "Top results:",
                ]
                for t in preview_titles:
                    message_lines.append(f"- {t}")
                message = "\n".join(message_lines)

            payload = {
                "type": "news_result",
                "message": message,
                "news": articles,
            }
            return json.dumps(payload, ensure_ascii=False)

        except Exception as e:
            logger.error(f"NewsService error: {e}")
            return json.dumps({"type": "error", "message": f"An error occurred while fetching news: {e}"}, ensure_ascii=False)
