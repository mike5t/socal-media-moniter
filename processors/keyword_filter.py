"""
Keyword filtering for collected posts.
"""

import os
from typing import Optional
import yaml

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope
from storage.models import Post, Keyword


class KeywordFilter:
    """
    Filters posts based on configured keywords.
    """
    
    def __init__(self, config_path: str = None):
        """Initialize the keyword filter with configuration."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "config", "keywords.yaml"
            )
        
        self.keywords = self._load_keywords(config_path)
        self._sync_keywords_to_db()
    
    def _load_keywords(self, config_path: str) -> list[str]:
        """Load keywords from YAML configuration."""
        try:
            with open(config_path, "r") as f:
                config = yaml.safe_load(f)
                keywords = config.get("keywords", [])
                # Normalize to lowercase
                return [k.lower().strip() for k in keywords if k]
        except Exception as e:
            print(f"Error loading keywords: {e}")
            return []
    
    def _sync_keywords_to_db(self):
        """Sync keywords from config to database."""
        with session_scope() as session:
            # Get existing keywords
            existing = {k.keyword.lower() for k in session.query(Keyword).all()}
            
            # Add new keywords
            for keyword in self.keywords:
                if keyword.lower() not in existing:
                    session.add(Keyword(keyword=keyword.lower(), active=True))
    
    def matches_keyword(self, text: str) -> tuple[bool, list[str]]:
        """
        Check if text contains any monitored keywords.
        
        Args:
            text: The text to check
            
        Returns:
            Tuple of (matches, matched_keywords)
        """
        if not text:
            return False, []
        
        text_lower = text.lower()
        matched = []
        
        for keyword in self.keywords:
            if keyword in text_lower:
                matched.append(keyword)
        
        return len(matched) > 0, matched
    
    def filter_post(self, post: Post) -> tuple[bool, list[str]]:
        """
        Check if a post matches any keywords.
        
        Checks title + content for matches.
        """
        # Combine title and content for matching
        full_text = ""
        if post.title:
            full_text += post.title + " "
        if post.content:
            full_text += post.content
        
        matches, keywords = self.matches_keyword(full_text)
        
        # Update keyword match counts
        if matches:
            with session_scope() as session:
                for kw in keywords:
                    db_keyword = session.query(Keyword).filter(
                        Keyword.keyword == kw.lower()
                    ).first()
                    if db_keyword:
                        db_keyword.match_count += 1
        
        return matches, keywords
    
    def get_unfiltered_posts(self, limit: int = 100) -> list[Post]:
        """
        Get posts that haven't been analyzed yet.
        
        Returns posts that match keywords but don't have sentiment analysis.
        """
        with session_scope() as session:
            # Get posts without sentiment analysis
            posts = session.query(Post).outerjoin(
                Post.sentiments
            ).filter(
                Post.sentiments == None
            ).limit(limit).all()
            
            # Filter by keywords
            filtered = []
            for post in posts:
                matches, _ = self.filter_post(post)
                if matches:
                    # Detach from session to use outside context
                    session.expunge(post)
                    filtered.append(post)
            
            return filtered
    
    def get_keyword_stats(self) -> list[dict]:
        """Get statistics for all keywords."""
        with session_scope() as session:
            keywords = session.query(Keyword).filter(Keyword.active == True).all()
            return [
                {
                    "keyword": k.keyword,
                    "match_count": k.match_count,
                    "active": k.active
                }
                for k in keywords
            ]
    
    def add_keyword(self, keyword: str) -> bool:
        """Add a new keyword to monitor."""
        keyword = keyword.lower().strip()
        
        if not keyword:
            return False
        
        with session_scope() as session:
            existing = session.query(Keyword).filter(
                Keyword.keyword == keyword
            ).first()
            
            if existing:
                existing.active = True
            else:
                session.add(Keyword(keyword=keyword, active=True))
        
        if keyword not in self.keywords:
            self.keywords.append(keyword)
        
        return True
    
    def remove_keyword(self, keyword: str) -> bool:
        """Deactivate a keyword."""
        keyword = keyword.lower().strip()
        
        with session_scope() as session:
            db_keyword = session.query(Keyword).filter(
                Keyword.keyword == keyword
            ).first()
            
            if db_keyword:
                db_keyword.active = False
                
                if keyword in self.keywords:
                    self.keywords.remove(keyword)
                
                return True
        
        return False


if __name__ == "__main__":
    # Test the keyword filter
    filter = KeywordFilter()
    print(f"Loaded {len(filter.keywords)} keywords")
    print(f"Keywords: {filter.keywords[:10]}...")
