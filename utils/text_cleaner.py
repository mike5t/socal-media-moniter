"""
Text cleaning utilities for normalizing Reddit content.
"""

import re
from typing import Optional


def clean_text(text: Optional[str]) -> str:
    """
    Clean and normalize text content.
    
    - Removes markdown formatting
    - Removes URLs
    - Normalizes whitespace
    - Handles special characters
    """
    if not text:
        return ""
    
    # Remove URLs
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'www\.\S+', '', text)
    
    # Remove Reddit-specific formatting
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)  # [text](url) -> text
    text = re.sub(r'!\[([^\]]*)\]\([^)]+\)', '', text)  # Remove images
    
    # Remove markdown formatting
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)  # **bold** -> bold
    text = re.sub(r'\*([^*]+)\*', r'\1', text)  # *italic* -> italic
    text = re.sub(r'__([^_]+)__', r'\1', text)  # __bold__ -> bold
    text = re.sub(r'_([^_]+)_', r'\1', text)  # _italic_ -> italic
    text = re.sub(r'~~([^~]+)~~', r'\1', text)  # ~~strikethrough~~ -> text
    text = re.sub(r'`([^`]+)`', r'\1', text)  # `code` -> code
    text = re.sub(r'^#+\s*', '', text, flags=re.MULTILINE)  # Remove headers
    text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)  # Remove quotes
    text = re.sub(r'^[-*]\s+', '', text, flags=re.MULTILINE)  # Remove list markers
    text = re.sub(r'^\d+\.\s+', '', text, flags=re.MULTILINE)  # Remove numbered lists
    
    # Remove code blocks
    text = re.sub(r'```[\s\S]*?```', '', text)
    
    # Remove Reddit-specific elements
    text = re.sub(r'/r/\w+', '', text)  # Remove subreddit mentions
    text = re.sub(r'/u/\w+', '', text)  # Remove user mentions
    text = re.sub(r'u/\w+', '', text)  # Remove user mentions
    text = re.sub(r'r/\w+', '', text)  # Remove subreddit mentions
    
    # Remove HTML entities
    text = re.sub(r'&[a-zA-Z]+;', ' ', text)
    text = re.sub(r'&#\d+;', ' ', text)
    
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()
    
    return text


def truncate_text(text: str, max_length: int = 2000) -> str:
    """
    Truncate text to a maximum length while preserving whole words.
    """
    if len(text) <= max_length:
        return text
    
    truncated = text[:max_length]
    last_space = truncated.rfind(' ')
    
    if last_space > max_length * 0.8:
        truncated = truncated[:last_space]
    
    return truncated + "..."


def extract_keywords_from_text(text: str) -> list[str]:
    """
    Extract potential keywords from text (simple word extraction).
    """
    if not text:
        return []
    
    # Clean and lowercase
    text = clean_text(text).lower()
    
    # Extract words (alphanumeric only)
    words = re.findall(r'\b[a-z]{3,}\b', text)
    
    # Remove common stop words
    stop_words = {
        'the', 'and', 'for', 'are', 'but', 'not', 'you', 'all', 'can',
        'had', 'her', 'was', 'one', 'our', 'out', 'has', 'have', 'been',
        'would', 'could', 'will', 'their', 'what', 'there', 'when', 'who',
        'this', 'that', 'with', 'from', 'they', 'been', 'more', 'some',
        'just', 'like', 'about', 'think', 'really', 'make', 'know', 'even',
        'also', 'very', 'much', 'other', 'into', 'than', 'then', 'only'
    }
    
    return [w for w in words if w not in stop_words]


def is_valid_content(text: str, min_length: int = 10) -> bool:
    """
    Check if content is valid for analysis.
    """
    if not text:
        return False
    
    cleaned = clean_text(text)
    
    # Check minimum length
    if len(cleaned) < min_length:
        return False
    
    # Check if it's mostly non-alphabetic
    alpha_ratio = sum(c.isalpha() for c in cleaned) / len(cleaned) if cleaned else 0
    if alpha_ratio < 0.5:
        return False
    
    return True
