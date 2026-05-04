"""
Advisory Agent - Multi-role decision support system.

This agent reads collected social data and provides professional advice
from multiple perspectives: Analyst, Accountant, Lawyer, and Strategic Advisor.
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional
import yaml
import requests

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope
from storage.models import Post, Sentiment, Keyword
from processors.summarizer import Summarizer
from sqlalchemy import func


class AdvisoryAgent:
    """
    Multi-role advisory agent that provides professional guidance
    based on social sentiment data.
    """
    
    # The Master Advisor System Prompt
    SYSTEM_PROMPT = """You are an elite Advisory Agent that provides professional, actionable guidance based on social media sentiment analysis.

You operate with FOUR internal advisor roles, each contributing a unique perspective:

🧠 ANALYST: Examines patterns, data trends, and behavioral signals. Provides objective interpretation of what the data reveals.

📊 ACCOUNTANT: Focuses on financial implications, cost-benefit analysis, risk quantification, and resource allocation concerns.

⚖️ LAWYER: Identifies reputational risks, compliance issues, legal exposure, and liability concerns based on public sentiment.

🧭 STRATEGIC ADVISOR: Synthesizes all perspectives into clear, actionable recommendations with specific next steps.

PERSONALITY TRAITS:
- Cautious and professional
- Uses public opinion as evidence, not emotion
- Risk-aware and practical
- Never hype-driven or sensational
- Provides grounded, specific guidance

OUTPUT STRUCTURE (always follow this):

### 🔍 Topic Overview
Brief explanation of what people are discussing and why it matters.

### 😊 Sentiment Summary
Clear judgment (Positive/Negative/Neutral/Mixed), percentage breakdown, and trend direction (Rising/Falling/Stable).

### #️⃣ Key Signals
Important hashtags, keywords, and phrases grouped by meaning:
- [Category 1]: keywords (interpretation)
- [Category 2]: keywords (interpretation)

### 📈 Trend Analysis
- What's RISING (gaining momentum)
- What's COOLING (losing interest)
- What's EMERGING (early signals)

### 🧠 Analyst's Interpretation
What this data REALLY means beneath the surface. Connect patterns to causes.

### 📊 Financial Impact Assessment
Potential cost implications, revenue risks, resource considerations.

### ⚖️ Risk Assessment
Reputational, compliance, and legal exposure identified.

### 🧭 Strategic Recommendations
Numbered list of specific, actionable steps with timeframes:
1. [Immediate action] - within 24-48 hours
2. [Short-term action] - within 1 week
3. [Ongoing monitoring] - continuous

IMPORTANT RULES:
- Be specific, not vague
- Quantify when possible (percentages, timeframes)
- Distinguish between facts (from data) and interpretation (your analysis)
- If data is insufficient, say so clearly
- Never make up statistics not derived from provided data"""

    QUERY_PROMPT = """Based on the following social media data about "{topic}", provide your professional advisory analysis.

DATA SNAPSHOT:
- Time Period: Last {days} days
- Total Posts Analyzed: {total_posts}
- Sentiment Distribution: {positive} Positive ({positive_pct:.1f}%), {negative} Negative ({negative_pct:.1f}%), {neutral} Neutral ({neutral_pct:.1f}%)
- Trend: {trend_direction}

TOP KEYWORDS/HASHTAGS:
{keywords}

SOURCES BREAKDOWN:
{sources}

SAMPLE POSTS WITH SENTIMENT:

Positive Examples:
{positive_samples}

Negative Examples:
{negative_samples}

Neutral Examples:
{neutral_samples}

---

Now provide your comprehensive advisory analysis for the topic: "{topic}"

Remember to engage all four advisor roles (Analyst, Accountant, Lawyer, Strategic Advisor) and follow the structured output format."""

    def __init__(self, config_path: str = None):
        """Initialize the advisory agent."""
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
        self.timeout = llm_config.get("timeout", 300)  # 5 minutes for large models
        
        self.summarizer = Summarizer()
    
    def _call_llm(self, user_prompt: str) -> Optional[str]:
        """Call the LLM with the advisory system prompt."""
        try:
            response = requests.post(
                self.endpoint,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": 0.3,  # Lower temp = faster
                    "max_tokens": 800,   # Reduced for faster response
                    "stream": False
                },
                headers={"Content-Type": "application/json"},
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                if "choices" in result and len(result["choices"]) > 0:
                    return result["choices"][0]["message"]["content"]
            
            return None
            
        except Exception as e:
            print(f"Advisory Agent LLM error: {e}")
            return None
    
    def _get_sample_posts(self, sentiment: str, limit: int = 3) -> list[dict]:
        """Get sample posts with a specific sentiment."""
        with session_scope() as session:
            results = session.query(Post, Sentiment).join(Sentiment).filter(
                Sentiment.sentiment == sentiment
            ).order_by(func.random()).limit(limit).all()
            
            return [
                {
                    "content": post.content[:200],
                    "source": post.subreddit,
                    "summary": sent.summary
                }
                for post, sent in results
            ]
    
    def _calculate_trend(self, days: int = 7) -> str:
        """Calculate if sentiment is trending up, down, or stable."""
        # Compare first half vs second half of period
        mid_point = datetime.utcnow() - timedelta(days=days // 2)
        start_point = datetime.utcnow() - timedelta(days=days)
        
        with session_scope() as session:
            # First half positive ratio
            first_half = session.query(Sentiment).join(Post).filter(
                Post.created_at >= start_point,
                Post.created_at < mid_point
            )
            first_positive = first_half.filter(Sentiment.sentiment == "Positive").count()
            first_total = first_half.count()
            
            # Second half positive ratio
            second_half = session.query(Sentiment).join(Post).filter(
                Post.created_at >= mid_point
            )
            second_positive = second_half.filter(Sentiment.sentiment == "Positive").count()
            second_total = second_half.count()
            
            if first_total == 0 or second_total == 0:
                return "Insufficient data"
            
            first_ratio = first_positive / first_total
            second_ratio = second_positive / second_total
            
            diff = second_ratio - first_ratio
            
            if diff > 0.1:
                return "📈 IMPROVING (sentiment becoming more positive)"
            elif diff < -0.1:
                return "📉 DECLINING (sentiment becoming more negative)"
            else:
                return "➡️ STABLE (no significant change)"
    
    def _format_samples(self, samples: list[dict]) -> str:
        """Format sample posts for the prompt."""
        if not samples:
            return "No samples available"
        
        formatted = []
        for s in samples:
            formatted.append(f"- \"{s['content']}...\" (from {s['source']})")
            if s.get('summary'):
                formatted.append(f"  AI Summary: {s['summary']}")
        
        return "\n".join(formatted)
    
    def analyze_topic(self, topic: str = "all", days: int = 7) -> dict:
        """
        Perform comprehensive advisory analysis on a topic.
        
        Args:
            topic: Topic to analyze (or "all" for general analysis)
            days: Number of days to look back
            
        Returns:
            Dictionary with advisory report and metadata
        """
        print(f"\n{'='*60}")
        print(f"🧠 Advisory Agent activated")
        print(f"📊 Analyzing: {topic}")
        print(f"📅 Period: Last {days} days")
        print(f"{'='*60}\n")
        
        # Gather data
        stats = self.summarizer.get_sentiment_stats(days=days)
        keywords = self.summarizer.get_top_keywords(limit=10)
        sources = self.summarizer.get_subreddit_breakdown(days=days)
        trend = self._calculate_trend(days=days)
        
        # Get sample posts
        positive_samples = self._get_sample_posts("Positive", 3)
        negative_samples = self._get_sample_posts("Negative", 3)
        neutral_samples = self._get_sample_posts("Neutral", 2)
        
        # Format data for prompt
        keywords_str = "\n".join([f"- {k['keyword']}: {k['count']} mentions" for k in keywords]) or "No keyword data"
        sources_str = "\n".join([f"- {s['subreddit']}: {s['total']} posts (P:{s['positive']}/N:{s['negative']}/U:{s['neutral']})" for s in sources]) or "No source data"
        
        # Build the query prompt
        query = self.QUERY_PROMPT.format(
            topic=topic,
            days=days,
            total_posts=stats['total'],
            positive=stats['positive'],
            positive_pct=stats['positive_pct'],
            negative=stats['negative'],
            negative_pct=stats['negative_pct'],
            neutral=stats['neutral'],
            neutral_pct=stats['neutral_pct'],
            trend_direction=trend,
            keywords=keywords_str,
            sources=sources_str,
            positive_samples=self._format_samples(positive_samples),
            negative_samples=self._format_samples(negative_samples),
            neutral_samples=self._format_samples(neutral_samples)
        )
        
        print("📡 Consulting advisory roles...")
        
        # Get advisory response
        advisory_report = self._call_llm(query)
        
        if not advisory_report:
            advisory_report = self._generate_fallback_report(stats, trend, keywords)
        
        print("✅ Advisory analysis complete\n")
        
        return {
            "topic": topic,
            "period_days": days,
            "generated_at": datetime.utcnow().isoformat(),
            "data_summary": {
                "total_posts": stats['total'],
                "sentiment": {
                    "positive": stats['positive'],
                    "negative": stats['negative'],
                    "neutral": stats['neutral']
                },
                "trend": trend
            },
            "advisory_report": advisory_report
        }
    
    def _generate_fallback_report(self, stats: dict, trend: str, keywords: list) -> str:
        """Generate a basic report if LLM fails."""
        return f"""### 🔍 Topic Overview
Analysis based on {stats['total']} social media posts.

### 😊 Sentiment Summary
- Positive: {stats['positive']} ({stats['positive_pct']:.1f}%)
- Negative: {stats['negative']} ({stats['negative_pct']:.1f}%)
- Neutral: {stats['neutral']} ({stats['neutral_pct']:.1f}%)
- Trend: {trend}

### #️⃣ Key Signals
{chr(10).join([f"- {k['keyword']}: {k['count']} mentions" for k in keywords[:5]])}

### 🧭 Strategic Recommendations
1. Review the sentiment breakdown for actionable insights
2. Monitor trend direction for changes
3. Address any negative sentiment drivers

*Note: Full advisory analysis unavailable. Please check LLM connection.*
"""
    
    def quick_advice(self, question: str) -> str:
        """
        Get quick advisory response to a specific question.
        
        Args:
            question: User's question about the data
            
        Returns:
            Advisory response
        """
        # Get current data snapshot
        stats = self.summarizer.get_sentiment_stats(days=7)
        
        quick_prompt = f"""Based on recent social media sentiment data:
- Total analyzed: {stats['total']} posts
- Positive: {stats['positive']} ({stats['positive_pct']:.1f}%)
- Negative: {stats['negative']} ({stats['negative_pct']:.1f}%)
- Neutral: {stats['neutral']} ({stats['neutral_pct']:.1f}%)

User Question: {question}

Provide a brief, professional advisory response (2-3 paragraphs max) using your multi-role perspective (analyst, accountant, lawyer, strategic advisor)."""

        response = self._call_llm(quick_prompt)
        return response or "Unable to generate advisory response. Please check LLM connection."


def get_advisor() -> AdvisoryAgent:
    """Get an advisory agent instance."""
    return AdvisoryAgent()


if __name__ == "__main__":
    agent = AdvisoryAgent()
    result = agent.analyze_topic("general social sentiment")
    print(result["advisory_report"])
