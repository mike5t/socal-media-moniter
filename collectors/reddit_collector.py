"""
Reddit data collector using PRAW (Python Reddit API Wrapper).
"""

import os
import time
from datetime import datetime
from typing import Optional, Generator
import yaml
import praw
from praw.models import Submission, Comment

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope
from storage.models import Post, CollectionLog
from utils.text_cleaner import clean_text, is_valid_content


class RedditCollector:
    """
    Collects posts and comments from Reddit subreddits.
    """
    
    def __init__(self, config_path: str = None):
        """Initialize the Reddit collector with configuration."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "config", "settings.yaml"
            )
        
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        
        self.reddit_config = self.config.get("reddit", {})
        self.collection_config = self.config.get("collection", {})
        
        # Initialize PRAW client
        self.reddit = praw.Reddit(
            client_id=self.reddit_config.get("client_id"),
            client_secret=self.reddit_config.get("client_secret"),
            user_agent=self.reddit_config.get("user_agent", "SocialListeningAgent/1.0")
        )
        
        # Collection settings
        self.subreddits = self.reddit_config.get("subreddits", [])
        self.posts_per_subreddit = self.collection_config.get("posts_per_subreddit", 25)
        self.include_comments = self.collection_config.get("include_comments", True)
        self.comments_per_post = self.collection_config.get("comments_per_post", 10)
    
    def _post_exists(self, external_id: str) -> bool:
        """Check if a post already exists in the database."""
        with session_scope() as session:
            exists = session.query(Post).filter(Post.external_id == external_id).first() is not None
            return exists
    
    def _create_post_record(
        self,
        submission: Submission,
        post_type: str = "post",
        parent_id: str = None,
        comment: Comment = None
    ) -> Optional[Post]:
        """Create a Post record from a Reddit submission or comment."""
        
        if post_type == "post":
            external_id = f"reddit_post_{submission.id}"
            title = submission.title
            content = submission.selftext or submission.title
            author = str(submission.author) if submission.author else "[deleted]"
            score = submission.score
            url = f"https://reddit.com{submission.permalink}"
            created_at = datetime.utcfromtimestamp(submission.created_utc)
        else:
            # Comment
            external_id = f"reddit_comment_{comment.id}"
            title = None
            content = comment.body
            author = str(comment.author) if comment.author else "[deleted]"
            score = comment.score
            url = f"https://reddit.com{comment.permalink}"
            created_at = datetime.utcfromtimestamp(comment.created_utc)
        
        # Skip if already exists
        if self._post_exists(external_id):
            return None
        
        # Clean and validate content
        cleaned_content = clean_text(content)
        if not is_valid_content(cleaned_content):
            return None
        
        post = Post(
            platform="reddit",
            external_id=external_id,
            subreddit=str(submission.subreddit),
            author=author,
            title=clean_text(title) if title else None,
            content=cleaned_content,
            post_type=post_type,
            parent_id=parent_id,
            score=score,
            url=url,
            created_at=created_at
        )
        
        return post
    
    def collect_subreddit(self, subreddit_name: str) -> tuple[int, int]:
        """
        Collect new posts and comments from a subreddit.
        
        Returns:
            Tuple of (posts_collected, comments_collected)
        """
        posts_collected = 0
        comments_collected = 0
        
        try:
            subreddit = self.reddit.subreddit(subreddit_name)
            
            # Fetch new posts
            for submission in subreddit.new(limit=self.posts_per_subreddit):
                # Add small delay to respect rate limits
                time.sleep(0.1)
                
                # Create post record
                post = self._create_post_record(submission, post_type="post")
                
                if post:
                    with session_scope() as session:
                        session.add(post)
                        posts_collected += 1
                        print(f"  Collected post: {post.title[:50]}..." if post.title else f"  Collected post: {post.external_id}")
                
                # Collect comments if enabled
                if self.include_comments:
                    submission.comments.replace_more(limit=0)  # Don't expand "more comments"
                    
                    for comment in submission.comments[:self.comments_per_post]:
                        if hasattr(comment, 'body'):
                            comment_post = self._create_post_record(
                                submission,
                                post_type="comment",
                                parent_id=f"reddit_post_{submission.id}",
                                comment=comment
                            )
                            
                            if comment_post:
                                with session_scope() as session:
                                    session.add(comment_post)
                                    comments_collected += 1
            
        except Exception as e:
            print(f"Error collecting from r/{subreddit_name}: {e}")
        
        return posts_collected, comments_collected
    
    def collect_all(self) -> dict:
        """
        Collect from all configured subreddits.
        
        Returns:
            Collection statistics
        """
        print(f"\n{'='*50}")
        print(f"Starting Reddit collection at {datetime.now()}")
        print(f"Subreddits: {', '.join(self.subreddits)}")
        print(f"{'='*50}\n")
        
        # Create collection log
        log = CollectionLog(status="running")
        with session_scope() as session:
            session.add(log)
            session.flush()
            log_id = log.id
        
        total_posts = 0
        total_comments = 0
        errors = []
        
        for subreddit_name in self.subreddits:
            print(f"\nCollecting from r/{subreddit_name}...")
            
            try:
                posts, comments = self.collect_subreddit(subreddit_name)
                total_posts += posts
                total_comments += comments
                print(f"  → {posts} posts, {comments} comments")
                
                # Respect rate limits between subreddits
                time.sleep(1)
                
            except Exception as e:
                error_msg = f"r/{subreddit_name}: {str(e)}"
                errors.append(error_msg)
                print(f"  → Error: {e}")
        
        # Update collection log
        with session_scope() as session:
            log = session.query(CollectionLog).get(log_id)
            log.completed_at = datetime.utcnow()
            log.posts_collected = total_posts
            log.comments_collected = total_comments
            log.errors = "\n".join(errors) if errors else None
            log.status = "completed" if not errors else "completed_with_errors"
        
        print(f"\n{'='*50}")
        print(f"Collection complete!")
        print(f"Total: {total_posts} posts, {total_comments} comments")
        print(f"{'='*50}\n")
        
        return {
            "posts_collected": total_posts,
            "comments_collected": total_comments,
            "errors": errors
        }
    
    def search_keyword(self, keyword: str, limit: int = 25) -> int:
        """
        Search Reddit for a specific keyword across all subreddits.
        
        Returns:
            Number of posts collected
        """
        posts_collected = 0
        
        try:
            for submission in self.reddit.subreddit("all").search(keyword, limit=limit, sort="new"):
                time.sleep(0.1)
                
                post = self._create_post_record(submission, post_type="post")
                
                if post:
                    with session_scope() as session:
                        session.add(post)
                        posts_collected += 1
                        
        except Exception as e:
            print(f"Error searching for '{keyword}': {e}")
        
        return posts_collected


def run_collection():
    """Run a collection cycle."""
    collector = RedditCollector()
    return collector.collect_all()


if __name__ == "__main__":
    run_collection()
