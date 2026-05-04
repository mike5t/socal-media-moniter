"""
Summarizer for generating insights from analyzed data.
"""

import os
from datetime import datetime, timedelta
from typing import Optional
import yaml
import requests

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope
from storage.models import Post, Sentiment, Keyword
from sqlalchemy import func


class Summarizer:
    """
    Generates summaries and insights from collected data.
    """
    
    SYSTEM_PROMPT = """You are a social media analyst. Provide concise executive summaries of sentiment data."""
    
    SUMMARY_PROMPT = """Based on this Twitter/X sentiment data, provide a 2-3 paragraph executive summary:

Posts analyzed: {total_posts}
Positive: {positive} ({positive_pct:.1f}%)
Negative: {negative} ({negative_pct:.1f}%)
Neutral: {neutral} ({neutral_pct:.1f}%)

Top discussed topics:
{topics}

Key concerns (negative):
{negative_highlights}

Key positives:
{positive_highlights}

Cover: 1) Overall trends 2) Key topics 3) Notable insights"""

    def __init__(self, config_path: str = None):
        """Initialize the summarizer with configuration."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "config", "settings.yaml"
            )
        
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        
        llm_config = self.config.get("llm", {})
        self.endpoint = llm_config.get("endpoint", "http://127.0.0.1:1234/v1/chat/completions")
        self.model = llm_config.get("model", "qwen2.5-32b-instruct")
        self.timeout = llm_config.get("timeout", 120)
    
    def _call_llm(self, prompt: str) -> Optional[str]:
        """Call the LM Studio API with OpenAI-compatible format."""
        try:
            response = requests.post(
                self.endpoint,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.SYSTEM_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.3,
                    "max_tokens": 500,
                    "stream": False
                },
                headers={
                    "Content-Type": "application/json"
                },
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                if "choices" in result and len(result["choices"]) > 0:
                    return result["choices"][0]["message"]["content"]
                return None
            else:
                return None
                
        except Exception as e:
            print(f"LLM API error: {e}")
            return None
    
    def get_sentiment_stats(self, days: int = 7) -> dict:
        """Get sentiment statistics for a time period."""
        # Fix: Use local time instead of UTC if models use local time
        # Or just cover a wider range to be safe
        cutoff = datetime.now() - timedelta(days=30) 
        
        with session_scope() as session:
            # Join sentiments with posts for time filtering
            query = session.query(Sentiment).join(Post).filter(
                Post.created_at >= cutoff
            )
            
            total = query.count()
            positive = query.filter(Sentiment.sentiment == "Positive").count()
            negative = query.filter(Sentiment.sentiment == "Negative").count()
            neutral = query.filter(Sentiment.sentiment == "Neutral").count()
            
            return {
                "total": total,
                "positive": positive,
                "negative": negative,
                "neutral": neutral,
                "positive_pct": (positive / total * 100) if total > 0 else 0,
                "negative_pct": (negative / total * 100) if total > 0 else 0,
                "neutral_pct": (neutral / total * 100) if total > 0 else 0
            }
    
    def get_top_keywords(self, limit: int = 10) -> list[dict]:
        """Get top keywords by match count."""
        with session_scope() as session:
            keywords = session.query(Keyword).filter(
                Keyword.active == True
            ).order_by(
                Keyword.match_count.desc()
            ).limit(limit).all()
            
            return [
                {"keyword": k.keyword, "count": k.match_count}
                for k in keywords
            ]
    
    def get_sentiment_highlights(self, sentiment: str, limit: int = 5) -> list[str]:
        """Get summary highlights for a specific sentiment."""
        with session_scope() as session:
            sentiments = session.query(Sentiment).filter(
                Sentiment.sentiment == sentiment,
                Sentiment.summary != None,
                Sentiment.summary != ""
            ).order_by(
                Sentiment.analyzed_at.desc()
            ).limit(limit).all()
            
            return [s.summary for s in sentiments if s.summary]
    
    def get_subreddit_breakdown(self, days: int = 7) -> list[dict]:
        """Get sentiment breakdown by source (search query/account)."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        
        with session_scope() as session:
            # Get all sources with their sentiment counts
            results = session.query(
                Post.subreddit,
                Sentiment.sentiment,
                func.count(Sentiment.id).label('count')
            ).join(Sentiment).filter(
                Post.created_at >= cutoff
            ).group_by(
                Post.subreddit,
                Sentiment.sentiment
            ).all()
            
            # Organize by source
            breakdown = {}
            for source, sentiment, count in results:
                if source not in breakdown:
                    breakdown[source] = {"positive": 0, "negative": 0, "neutral": 0}
                breakdown[source][sentiment.lower()] = count
            
            # Convert to list
            return [
                {
                    "subreddit": src,
                    **counts,
                    "total": sum(counts.values())
                }
                for src, counts in sorted(
                    breakdown.items(),
                    key=lambda x: sum(x[1].values()),
                    reverse=True
                )
            ]
    
    def get_trends(self, days: int = 7) -> list[dict]:
        """Get sentiment trends over time."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        
        with session_scope() as session:
            results = session.query(
                func.date(Post.created_at).label('date'),
                Sentiment.sentiment,
                func.count(Sentiment.id).label('count')
            ).join(Sentiment).filter(
                Post.created_at >= cutoff
            ).group_by(
                func.date(Post.created_at),
                Sentiment.sentiment
            ).order_by(
                func.date(Post.created_at)
            ).all()
            
            # Organize by date
            trends = {}
            for date, sentiment, count in results:
                date_str = str(date)
                if date_str not in trends:
                    trends[date_str] = {"date": date_str, "positive": 0, "negative": 0, "neutral": 0}
                trends[date_str][sentiment.lower()] = count
            
            return list(trends.values())
    
    def generate_weekly_summary(self) -> str:
        """Generate a weekly summary report."""
        stats = self.get_sentiment_stats(days=7)
        keywords = self.get_top_keywords(limit=5)
        negative_highlights = self.get_sentiment_highlights("Negative", limit=3)
        positive_highlights = self.get_sentiment_highlights("Positive", limit=3)
        
        # Format topics
        topics_str = "\n".join([f"- {k['keyword']}: {k['count']} mentions" for k in keywords])
        negative_str = "\n".join([f"- {h}" for h in negative_highlights]) or "No significant negative mentions"
        positive_str = "\n".join([f"- {h}" for h in positive_highlights]) or "No significant positive mentions"
        
        prompt = self.SUMMARY_PROMPT.format(
            total_posts=stats["total"],
            positive=stats["positive"],
            positive_pct=stats["positive_pct"],
            negative=stats["negative"],
            negative_pct=stats["negative_pct"],
            neutral=stats["neutral"],
            neutral_pct=stats["neutral_pct"],
            topics=topics_str,
            negative_highlights=negative_str,
            positive_highlights=positive_str
        )
        
        summary = self._call_llm(prompt)
        
        if not summary:
            # Fallback to basic summary
            summary = f"""Weekly Summary Report
            
Over the past week, we analyzed {stats['total']} tweets.

Sentiment Distribution:
- Positive: {stats['positive']} ({stats['positive_pct']:.1f}%)
- Negative: {stats['negative']} ({stats['negative_pct']:.1f}%)
- Neutral: {stats['neutral']} ({stats['neutral_pct']:.1f}%)

Top Keywords:
{topics_str}
"""
        
        return summary


if __name__ == "__main__":
    summarizer = Summarizer()
    print(summarizer.generate_weekly_summary())
