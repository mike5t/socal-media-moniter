"""
FastAPI server for the Social Listening Agent API.
"""

import os
from datetime import datetime, timedelta
from typing import Optional
import yaml
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import init_db, session_scope
from storage.models import Post, Sentiment, Keyword
from processors.summarizer import Summarizer
from sqlalchemy import func, desc


# Initialize FastAPI app
app = FastAPI(
    title="Social Listening Agent API",
    description="API for accessing social listening data and insights",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Pydantic models for responses
class PostResponse(BaseModel):
    id: int
    platform: str
    subreddit: str
    author: Optional[str]
    title: Optional[str]
    content: str
    score: int
    url: Optional[str]
    created_at: datetime
    sentiment: Optional[str] = None
    summary: Optional[str] = None
    
    class Config:
        from_attributes = True


class SentimentSummary(BaseModel):
    total: int
    positive: int
    negative: int
    neutral: int
    positive_pct: float
    negative_pct: float
    neutral_pct: float


class KeywordStats(BaseModel):
    keyword: str
    count: int


class TrendPoint(BaseModel):
    date: str
    positive: int
    negative: int
    neutral: int


class AlertResponse(BaseModel):
    id: int
    subreddit: str
    title: Optional[str]
    content: str
    sentiment: str
    summary: Optional[str]
    created_at: datetime
    url: Optional[str]


# Initialize database on startup
@app.on_event("startup")
async def startup_event():
    init_db()


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "service": "Social Listening Agent API"}


@app.get("/posts", response_model=list[PostResponse])
async def get_posts(
    subreddit: Optional[str] = Query(None, description="Filter by subreddit"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment (Positive, Negative, Neutral)"),
    keyword: Optional[str] = Query(None, description="Filter by keyword in content"),
    days: int = Query(7, description="Number of days to look back"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of posts to return"),
    offset: int = Query(0, ge=0, description="Offset for pagination")
):
    """Get posts with optional filters."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    with session_scope() as session:
        query = session.query(Post).outerjoin(Sentiment).filter(
            Post.created_at >= cutoff
        )
        
        if subreddit:
            query = query.filter(Post.subreddit == subreddit)
        
        if sentiment:
            query = query.filter(Sentiment.sentiment == sentiment)
        
        if keyword:
            query = query.filter(
                (Post.title.ilike(f"%{keyword}%")) | 
                (Post.content.ilike(f"%{keyword}%"))
            )
        
        query = query.order_by(desc(Post.created_at))
        posts = query.offset(offset).limit(limit).all()
        
        results = []
        for post in posts:
            sentiment_obj = post.sentiments[0] if post.sentiments else None
            results.append(PostResponse(
                id=post.id,
                platform=post.platform,
                subreddit=post.subreddit,
                author=post.author,
                title=post.title,
                content=post.content,
                score=post.score,
                url=post.url,
                created_at=post.created_at,
                sentiment=sentiment_obj.sentiment if sentiment_obj else None,
                summary=sentiment_obj.summary if sentiment_obj else None
            ))
        
        return results


@app.get("/sentiment/summary", response_model=SentimentSummary)
async def get_sentiment_summary(
    days: int = Query(7, description="Number of days to look back"),
    subreddit: Optional[str] = Query(None, description="Filter by subreddit")
):
    """Get sentiment distribution summary."""
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    with session_scope() as session:
        query = session.query(Sentiment).join(Post).filter(
            Post.created_at >= cutoff
        )
        
        if subreddit:
            query = query.filter(Post.subreddit == subreddit)
        
        total = query.count()
        positive = query.filter(Sentiment.sentiment == "Positive").count()
        negative = query.filter(Sentiment.sentiment == "Negative").count()
        neutral = query.filter(Sentiment.sentiment == "Neutral").count()
        
        return SentimentSummary(
            total=total,
            positive=positive,
            negative=negative,
            neutral=neutral,
            positive_pct=(positive / total * 100) if total > 0 else 0,
            negative_pct=(negative / total * 100) if total > 0 else 0,
            neutral_pct=(neutral / total * 100) if total > 0 else 0
        )


@app.get("/trends", response_model=list[TrendPoint])
async def get_trends(
    days: int = Query(7, description="Number of days to look back"),
    subreddit: Optional[str] = Query(None, description="Filter by subreddit")
):
    """Get sentiment trends over time."""
    summarizer = Summarizer()
    trends = summarizer.get_trends(days=days)
    
    return [TrendPoint(**t) for t in trends]


@app.get("/keywords", response_model=list[KeywordStats])
async def get_keywords(
    limit: int = Query(20, ge=1, le=100, description="Maximum number of keywords")
):
    """Get keyword statistics."""
    with session_scope() as session:
        keywords = session.query(Keyword).filter(
            Keyword.active == True
        ).order_by(
            desc(Keyword.match_count)
        ).limit(limit).all()
        
        return [
            KeywordStats(keyword=k.keyword, count=k.match_count)
            for k in keywords
        ]


@app.get("/alerts", response_model=list[AlertResponse])
async def get_alerts(
    hours: int = Query(24, description="Hours to look back"),
    limit: int = Query(20, ge=1, le=100)
):
    """Get recent negative sentiment alerts."""
    cutoff = datetime.utcnow() - timedelta(hours=hours)
    
    with session_scope() as session:
        results = session.query(Post, Sentiment).join(Sentiment).filter(
            Post.created_at >= cutoff,
            Sentiment.sentiment == "Negative"
        ).order_by(
            desc(Post.created_at)
        ).limit(limit).all()
        
        return [
            AlertResponse(
                id=post.id,
                subreddit=post.subreddit,
                title=post.title,
                content=post.content[:500],
                sentiment=sentiment.sentiment,
                summary=sentiment.summary,
                created_at=post.created_at,
                url=post.url
            )
            for post, sentiment in results
        ]


@app.get("/subreddits")
async def get_subreddits():
    """Get list of monitored subreddits with post counts."""
    with session_scope() as session:
        results = session.query(
            Post.subreddit,
            func.count(Post.id).label('count')
        ).group_by(Post.subreddit).order_by(desc('count')).all()
        
        return [{"subreddit": r[0], "count": r[1]} for r in results]


@app.get("/summary")
async def get_weekly_summary():
    """Get AI-generated weekly summary."""
    summarizer = Summarizer()
    summary = summarizer.generate_weekly_summary()
    return {"summary": summary}


# ============ ADVISORY AGENT ENDPOINTS ============

class AdvisoryRequest(BaseModel):
    topic: str = "general"
    days: int = 7

class QuickAdviceRequest(BaseModel):
    question: str


@app.post("/advisor/analyze")
async def get_advisory_analysis(request: AdvisoryRequest):
    """
    Get comprehensive advisory analysis with multi-role perspective.
    
    Engages 4 advisor roles:
    - Analyst: Pattern and data interpretation
    - Accountant: Financial and resource implications
    - Lawyer: Risk, compliance, and legal exposure
    - Strategic Advisor: Actionable recommendations
    """
    from processors.advisor import AdvisoryAgent
    
    try:
        agent = AdvisoryAgent()
        result = agent.analyze_topic(topic=request.topic, days=request.days)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Advisory analysis failed: {str(e)}")


@app.post("/advisor/quick")
async def get_quick_advice(request: QuickAdviceRequest):
    """
    Get quick advisory response to a specific question.
    Faster than full analysis, focused on the specific question.
    """
    from processors.advisor import AdvisoryAgent
    
    try:
        agent = AdvisoryAgent()
        response = agent.quick_advice(request.question)
        return {"question": request.question, "advice": response}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Quick advice failed: {str(e)}")


@app.get("/advisor/status")
async def get_advisor_status():
    """Check if the Advisory Agent is available."""
    try:
        from processors.advisor import AdvisoryAgent
        agent = AdvisoryAgent()
        return {
            "status": "available",
            "model": agent.model,
            "roles": ["Analyst", "Accountant", "Lawyer", "Strategic Advisor"]
        }
    except Exception as e:
        return {"status": "unavailable", "error": str(e)}


def run_server():

    """Run the API server."""
    import uvicorn
    
    # Load config
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "config", "settings.yaml"
    )
    
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    
    api_config = config.get("api", {})
    host = api_config.get("host", "127.0.0.1")
    port = api_config.get("port", 8000)
    
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_server()
