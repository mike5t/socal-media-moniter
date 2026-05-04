"""
LLM-based sentiment analysis using LM Studio (OpenAI-compatible API).
"""

import os
import json
import requests
from datetime import datetime
from typing import Optional
import yaml

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope
from storage.models import Post, Sentiment
from utils.text_cleaner import truncate_text


def safe_print(text):
    """Print text safely, handling Unicode encoding errors on Windows."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode('ascii', 'replace').decode('ascii'))


class SentimentAnalyzer:
    """
    Performs sentiment analysis on posts using a local LLM via LM Studio.
    """
    
    SYSTEM_PROMPT = """You are a sentiment analysis expert. Analyze text and classify sentiment as Positive, Negative, or Neutral. Also provide a one-sentence summary. Always respond with valid JSON only."""
    
    USER_PROMPT = """Analyze this tweet's sentiment:

"{text}"

Respond ONLY with JSON:
{{"sentiment": "Positive|Negative|Neutral", "summary": "one sentence summary"}}"""

    def __init__(self, config_path: str = None):
        """Initialize the sentiment analyzer with configuration."""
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
        self.api_type = llm_config.get("api_type", "openai")
    
    def _call_llm(self, text: str) -> Optional[str]:
        """Call the LM Studio API with OpenAI-compatible format."""
        try:
            response = requests.post(
                self.endpoint,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.SYSTEM_PROMPT},
                        {"role": "user", "content": self.USER_PROMPT.format(text=text)}
                    ],
                    "temperature": 0.1,
                    "max_tokens": 200,
                    "stream": False
                },
                headers={
                    "Content-Type": "application/json"
                },
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                # OpenAI format: choices[0].message.content
                if "choices" in result and len(result["choices"]) > 0:
                    return result["choices"][0]["message"]["content"]
                return None
            else:
                print(f"LLM API error: {response.status_code} - {response.text}")
                return None
                
        except requests.exceptions.Timeout:
            print("LLM API timeout")
            return None
        except requests.exceptions.ConnectionError:
            print("LLM API connection error - is LM Studio running?")
            return None
        except Exception as e:
            print(f"LLM API error: {e}")
            return None
    
    def _parse_response(self, response: str) -> Optional[dict]:
        """Parse the LLM response as JSON."""
        if not response:
            return None
        
        # Clean up response
        response = response.strip()
        
        # Try to find JSON in response
        try:
            # Look for JSON object pattern
            start = response.find('{')
            end = response.rfind('}') + 1
            
            if start >= 0 and end > start:
                json_str = response[start:end]
                data = json.loads(json_str)
                
                # Validate required fields
                sentiment = data.get("sentiment", "").strip()
                if sentiment not in ["Positive", "Negative", "Neutral"]:
                    # Try to normalize
                    sentiment_lower = sentiment.lower()
                    if "positive" in sentiment_lower:
                        sentiment = "Positive"
                    elif "negative" in sentiment_lower:
                        sentiment = "Negative"
                    else:
                        sentiment = "Neutral"
                
                return {
                    "sentiment": sentiment,
                    "summary": data.get("summary", "")
                }
                
        except json.JSONDecodeError:
            pass
        
        # Fallback: try to extract sentiment from text
        response_lower = response.lower()
        if "positive" in response_lower:
            return {"sentiment": "Positive", "summary": ""}
        elif "negative" in response_lower:
            return {"sentiment": "Negative", "summary": ""}
        else:
            return {"sentiment": "Neutral", "summary": ""}
    
    def analyze_text(self, text: str) -> Optional[dict]:
        """
        Analyze sentiment of a text.
        
        Returns:
            Dict with 'sentiment' and 'summary' keys
        """
        # Truncate long texts
        text = truncate_text(text, max_length=2000)
        
        # Call LLM
        response = self._call_llm(text)
        
        # Parse response
        return self._parse_response(response)
    
    def analyze_post(self, post: Post) -> Optional[Sentiment]:
        """
        Analyze sentiment of a post and save to database.
        """
        # Combine title and content
        full_text = ""
        if post.title:
            full_text += post.title + "\n\n"
        if post.content:
            full_text += post.content
        
        if not full_text.strip():
            return None
        
        # Check if already analyzed
        with session_scope() as session:
            existing = session.query(Sentiment).filter(
                Sentiment.post_id == post.id
            ).first()
            
            if existing:
                return existing
        
        # Analyze
        result = self.analyze_text(full_text)
        
        if not result:
            return None
        
        # Save result
        sentiment = Sentiment(
            post_id=post.id,
            sentiment=result["sentiment"],
            summary=result.get("summary", ""),
            model_used=self.model,
            analyzed_at=datetime.utcnow()
        )
        
        with session_scope() as session:
            session.add(sentiment)
        
        return sentiment
    
    def analyze_unprocessed(self, limit: int = 50) -> dict:
        """
        Analyze all posts that haven't been processed yet.
        
        Returns:
            Statistics about the analysis run
        """
        print(f"\n{'='*50}")
        print(f"Starting sentiment analysis at {datetime.now()}")
        print(f"Model: {self.model} (LM Studio)")
        print(f"{'='*50}\n")
        
        stats = {
            "total": 0,
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "errors": 0
        }
        
        with session_scope() as session:
            # Get posts without sentiment
            posts = session.query(Post).outerjoin(
                Post.sentiments
            ).filter(
                Post.sentiments == None
            ).limit(limit).all()
            
            print(f"Found {len(posts)} posts to analyze")
            
            for post in posts:
                safe_print(f"\nAnalyzing: {post.content[:50]}...")
                
                try:
                    # Analyze
                    result = self.analyze_text(post.content or "")
                    
                    if result:
                        # Create sentiment record
                        sentiment = Sentiment(
                            post_id=post.id,
                            sentiment=result["sentiment"],
                            summary=result.get("summary", ""),
                            model_used=self.model
                        )
                        session.add(sentiment)
                        
                        stats["total"] += 1
                        stats[result["sentiment"].lower()] += 1
                        
                        safe_print(f"  -> {result['sentiment']}: {result.get('summary', '')[:60]}")
                    else:
                        stats["errors"] += 1
                        print(f"  -> Error: No result")
                        
                except Exception as e:
                    stats["errors"] += 1
                    print(f"  -> Error: {e}")
        
        print(f"\n{'='*50}")
        print(f"Analysis complete!")
        print(f"Positive: {stats['positive']}, Negative: {stats['negative']}, Neutral: {stats['neutral']}")
        print(f"Errors: {stats['errors']}")
        print(f"{'='*50}\n")
        
        return stats
    
    def get_sentiment_distribution(self) -> dict:
        """Get overall sentiment distribution."""
        with session_scope() as session:
            total = session.query(Sentiment).count()
            positive = session.query(Sentiment).filter(Sentiment.sentiment == "Positive").count()
            negative = session.query(Sentiment).filter(Sentiment.sentiment == "Negative").count()
            neutral = session.query(Sentiment).filter(Sentiment.sentiment == "Neutral").count()
            
            return {
                "total": total,
                "positive": positive,
                "negative": negative,
                "neutral": neutral,
                "positive_pct": (positive / total * 100) if total > 0 else 0,
                "negative_pct": (negative / total * 100) if total > 0 else 0,
                "neutral_pct": (neutral / total * 100) if total > 0 else 0
            }


def run_analysis():
    """Run sentiment analysis on unprocessed posts."""
    analyzer = SentimentAnalyzer()
    return analyzer.analyze_unprocessed()


if __name__ == "__main__":
    run_analysis()
