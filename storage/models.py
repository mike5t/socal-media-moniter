"""
SQLAlchemy ORM models for the Social Listening Agent.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, Float, Index
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Post(Base):
    """
    Represents a Reddit post or comment.
    """
    __tablename__ = "posts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(50), default="reddit", nullable=False)
    external_id = Column(String(100), unique=True, nullable=False)  # Reddit post/comment ID
    subreddit = Column(String(100), nullable=False)
    author = Column(String(100), nullable=True)
    title = Column(Text, nullable=True)  # Only for posts, not comments
    content = Column(Text, nullable=False)
    post_type = Column(String(20), default="post")  # "post" or "comment"
    parent_id = Column(String(100), nullable=True)  # For comments, the parent post ID
    score = Column(Integer, default=0)
    url = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False)
    collected_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    sentiments = relationship("Sentiment", back_populates="post", cascade="all, delete-orphan")
    
    # Indexes for common queries
    __table_args__ = (
        Index("idx_posts_subreddit", "subreddit"),
        Index("idx_posts_created_at", "created_at"),
        Index("idx_posts_platform", "platform"),
    )
    
    def __repr__(self):
        return f"<Post(id={self.id}, subreddit={self.subreddit}, type={self.post_type})>"


class Sentiment(Base):
    """
    Stores sentiment analysis results for a post.
    """
    __tablename__ = "sentiments"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    sentiment = Column(String(20), nullable=False)  # "Positive", "Negative", "Neutral"
    confidence = Column(Float, nullable=True)  # Optional confidence score
    summary = Column(Text, nullable=True)  # AI-generated summary
    analyzed_at = Column(DateTime, default=datetime.utcnow)
    model_used = Column(String(100), nullable=True)  # Which LLM was used
    
    # Relationships
    post = relationship("Post", back_populates="sentiments")
    
    # Indexes
    __table_args__ = (
        Index("idx_sentiments_sentiment", "sentiment"),
        Index("idx_sentiments_analyzed_at", "analyzed_at"),
    )
    
    def __repr__(self):
        return f"<Sentiment(id={self.id}, post_id={self.post_id}, sentiment={self.sentiment})>"


class Keyword(Base):
    """
    Stores monitored keywords.
    """
    __tablename__ = "keywords"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(200), unique=True, nullable=False)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    match_count = Column(Integer, default=0)  # Track how often this keyword matches
    
    def __repr__(self):
        return f"<Keyword(id={self.id}, keyword={self.keyword}, active={self.active})>"


class CollectionLog(Base):
    """
    Logs collection runs for monitoring and debugging.
    """
    __tablename__ = "collection_logs"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    posts_collected = Column(Integer, default=0)
    comments_collected = Column(Integer, default=0)
    errors = Column(Text, nullable=True)
    status = Column(String(20), default="running")  # "running", "completed", "failed"
    
    def __repr__(self):
        return f"<CollectionLog(id={self.id}, status={self.status}, posts={self.posts_collected})>"
