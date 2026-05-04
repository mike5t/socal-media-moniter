"""
Twitter/X data collector using Playwright.

This scraper collects public tweets from Twitter/X without requiring API access.
It uses browser automation to:
- Search for keywords
- Collect tweets from search results
- Extract tweet metadata

Note: Twitter/X has aggressive bot detection. This collector uses various
techniques to appear more human-like.
"""

import os
import re
import time
import asyncio
import random
from datetime import datetime
from typing import Optional
import yaml

try:
    from playwright.async_api import async_playwright, Page, Browser
except ImportError:
    print("Playwright not installed. Run: pip install playwright && playwright install chromium")

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import session_scope, init_db
from storage.models import Post, CollectionLog
from utils.text_cleaner import clean_text, is_valid_content


class TwitterCollector:
    """
    Collects tweets from Twitter/X using Playwright browser automation.
    """
    
    TWITTER_URL = "https://x.com"
    SEARCH_URL = "https://x.com/search?q={query}&src=typed_query&f=live"
    AUTH_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "auth.json")
    
    def __init__(self, config_path: str = None):
        """Initialize the Twitter collector with configuration."""
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "config", "settings.yaml"
            )
        
        with open(config_path, "r") as f:
            self.config = yaml.safe_load(f)
        
        self.twitter_config = self.config.get("twitter", {})
        self.browser_config = self.config.get("browser", {})
        
        # Collection settings
        self.search_queries = self.twitter_config.get("search_queries", [])
        self.accounts = self.twitter_config.get("accounts", [])
        self.tweets_per_query = self.twitter_config.get("tweets_per_query", 25)
        self.include_replies = self.twitter_config.get("include_replies", True)
        self.scroll_count = self.twitter_config.get("scroll_count", 3)
        
        # Auth settings
        self.auth_config = self.twitter_config.get("auth", {})
        self.auth_enabled = self.auth_config.get("enabled", False)
        self.username = self.auth_config.get("username", "")
        self.password = self.auth_config.get("password", "")
        self.email = self.auth_config.get("email", "")
        
        # Browser settings - increased timeouts for Twitter
        self.headless = self.browser_config.get("headless", True)
        self.slow_mo = self.browser_config.get("slow_mo", 200)
        self.timeout = self.browser_config.get("timeout", 60000)  # 60 seconds
        
        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self._playwright = None
    
    def _tweet_exists(self, external_id: str) -> bool:
        """Check if a tweet already exists in the database."""
        with session_scope() as session:
            exists = session.query(Post).filter(Post.external_id == external_id).first() is not None
            return exists
    
    async def _init_browser(self):
        """Initialize the Playwright browser with anti-detection settings."""
        self._playwright = await async_playwright().start()
        
        self.browser = await self._playwright.chromium.launch(
            headless=self.headless,
            slow_mo=self.slow_mo,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage'
            ]
        )
        
        # Load auth state if exists
        storage_state = self.AUTH_FILE if os.path.exists(self.AUTH_FILE) else None
        if storage_state:
            print(f"  [AUTH] Loading saved session from {os.path.basename(self.AUTH_FILE)}")
        
        # Create context with realistic settings
        context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            locale='en-US',
            timezone_id='America/New_York',
            storage_state=storage_state
        )
        
        self.page = await context.new_page()
        self.page.set_default_timeout(self.timeout)
        
        # Add stealth scripts
        await self.page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
        """)
        
        # Login only if enabled and NO saved session
        if self.auth_enabled and self.username and self.password and not storage_state:
            await self._login()

    async def _login(self):
        """Log in to Twitter/X."""
        try:
            print(f"  [AUTH] Logging in as @{self.username}...")
            await self.page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded")
            await self._random_delay(3, 5)
            
            # Enter username
            try:
                username_input = await self.page.wait_for_selector('input[autocomplete="username"]', timeout=10000)
                await username_input.fill(self.username)
                await self._random_delay(0.5, 1.5)
                await self.page.keyboard.press("Enter")
                await self._random_delay(2, 3)
            except Exception as e:
                print(f"    [WARN] Username input failed: {e}")
                return

            # Check for unusual activity check (email verification)
            try:
                # If asked for phone or email
                email_input = await self.page.query_selector('input[name="text"]')
                if email_input and self.email:
                    print("    [WARN] Email verification requested...")
                    await email_input.fill(self.email)
                    await self._random_delay(0.5, 1.5)
                    
                    # Try clicking Next button if Enter doesn't work
                    try:
                        # Find button containing "Next"
                        buttons = await self.page.query_selector_all('[role="button"]')
                        clicked = False
                        for btn in buttons:
                            text = await btn.inner_text()
                            if "Next" in text or "next" in text:
                                await btn.click()
                                clicked = True
                                break
                        
                        if not clicked:
                            await self.page.keyboard.press("Enter")
                    except:
                        await self.page.keyboard.press("Enter")
                    
                    await self._random_delay(2, 3)
            except:
                pass  # No email verification needed
            
            # Enter password
            try:
                # Wait longer for password field as transitions can be slow
                password_input = await self.page.wait_for_selector('input[name="password"]', timeout=15000)
                await password_input.fill(self.password)
                await self._random_delay(0.5, 1.5)
                
                # Click Login button explicitly
                try:
                    buttons = await self.page.query_selector_all('[role="button"]')
                    clicked = False
                    for btn in buttons:
                        text = await btn.inner_text()
                        if "Log in" in text or "log in" in text:
                            await btn.click()
                            clicked = True
                            break
                    
                    if not clicked:
                         await self.page.keyboard.press("Enter")
                except:
                    await self.page.keyboard.press("Enter")
                
                await self._random_delay(4, 6)
                
                # Check if login success (look for home link or compose tweet)
                try:
                    await self.page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=15000)
                    print("    [OK] Login successful!")
                except:
                    print("    [WARN] Login verification timed out, but proceeding...")
                    
            except Exception as e:
                print(f"    [WARN] Password input failed: {e}")
                # Take screenshot for debugging
                try:
                    debug_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "debug_login_failed.png")
                    await self.page.screenshot(path=debug_path)
                    print(f"    [DEBUG] Saved debug screenshot to {debug_path}")
                except:
                    pass
                
        except Exception as e:
            print(f"  [ERROR] Login failed: {e}")
            try:
                debug_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "debug_login_error.png")
                await self.page.screenshot(path=debug_path)
            except:
                pass
    
    async def _close_browser(self):
        """Close the browser safely."""
        try:
            if self.browser:
                await self.browser.close()
        except:
            pass
        try:
            if self._playwright:
                await self._playwright.stop()
        except:
            pass
    
    async def _random_delay(self, min_sec: float = 1, max_sec: float = 3):
        """Add random delay to appear more human-like."""
        delay = random.uniform(min_sec, max_sec)
        await asyncio.sleep(delay)
    
    async def _scroll_page(self, times: int = 3):
        """Scroll the page to load more tweets."""
        for _ in range(times):
            await self.page.evaluate("window.scrollBy(0, window.innerHeight)")
            await self._random_delay(1.5, 3)
    
    async def _wait_for_tweets(self) -> bool:
        """Wait for tweets to load on the page."""
        try:
            # Try multiple selectors
            selectors = [
                '[data-testid="tweet"]',
                'article[data-testid="tweet"]',
                '[data-testid="tweetText"]'
            ]
            
            for selector in selectors:
                try:
                    await self.page.wait_for_selector(selector, timeout=15000)
                    return True
                except:
                    continue
            
            return False
        except Exception as e:
            print(f"  Wait for tweets failed: {e}")
            return False
    
    async def _extract_tweets_from_page(self) -> list[dict]:
        """Extract tweet data from the current page."""
        tweets = []
        
        try:
            # Check if tweets loaded
            if not await self._wait_for_tweets():
                print("  No tweets found on page")
                return tweets
            
            # Get all tweet elements
            tweet_elements = await self.page.query_selector_all('[data-testid="tweet"]')
            print(f"  Found {len(tweet_elements)} tweet elements")
            
            for element in tweet_elements[:self.tweets_per_query]:
                try:
                    tweet_data = await self._parse_tweet_element(element)
                    if tweet_data:
                        tweets.append(tweet_data)
                except Exception as e:
                    continue
                    
        except Exception as e:
            print(f"  Error extracting tweets: {e}")
        
        return tweets
    
    async def _parse_tweet_element(self, element) -> Optional[dict]:
        """Parse a tweet element and extract data."""
        try:
            # Get tweet text
            text_element = await element.query_selector('[data-testid="tweetText"]')
            text = await text_element.inner_text() if text_element else ""
            
            if not text or not is_valid_content(text):
                return None
            
            # Get author
            author = "unknown"
            try:
                author_links = await element.query_selector_all('a[href^="/"]')
                for link in author_links:
                    href = await link.get_attribute("href")
                    if href and not any(x in href for x in ['/status/', '/search', '/explore', '/home']):
                        author = href.strip("/").split("/")[0]
                        if author and len(author) > 0:
                            break
            except:
                pass
            
            # Get tweet link to extract ID
            tweet_id = str(hash(text))[:12]
            try:
                tweet_links = await element.query_selector_all('a[href*="/status/"]')
                for link in tweet_links:
                    href = await link.get_attribute("href")
                    if href:
                        match = re.search(r'/status/(\d+)', href)
                        if match:
                            tweet_id = match.group(1)
                            break
            except:
                pass
            
            # Get engagement metrics (simplified)
            score = 0
            try:
                # Look for like count
                aria_labels = await element.query_selector_all('[aria-label]')
                for el in aria_labels:
                    label = await el.get_attribute("aria-label")
                    if label and ("like" in label.lower() or "repost" in label.lower()):
                        numbers = re.findall(r'\d+', label)
                        if numbers:
                            score += int(numbers[0])
            except:
                pass
            
            # Get timestamp
            created_at = datetime.utcnow()
            try:
                time_element = await element.query_selector('time')
                if time_element:
                    timestamp = await time_element.get_attribute("datetime")
                    if timestamp:
                        created_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            except:
                pass
            
            return {
                "external_id": f"twitter_{tweet_id}",
                "author": author,
                "content": clean_text(text),
                "score": score,
                "url": f"https://x.com/{author}/status/{tweet_id}",
                "created_at": created_at,
                "tweet_id": tweet_id  # Store for reply collection
            }
            
        except Exception as e:
            return None
    
    async def collect_replies_for_tweet(self, tweet_url: str, max_replies: int = 10) -> list[dict]:
        """
        Navigate to a tweet and collect replies/comments.
        This is where the REAL sentiment is - in what people say in response.
        """
        replies = []
        
        try:
            # Navigate to the tweet page
            await self.page.goto(tweet_url, wait_until="domcontentloaded", timeout=30000)
            await self._random_delay(2, 4)
            
            # Scroll to load replies
            await self._scroll_page(2)
            
            # Get all tweet elements (first one is the main tweet, rest are replies)
            tweet_elements = await self.page.query_selector_all('[data-testid="tweet"]')
            
            # Skip first element (it's the original tweet), get replies
            for i, element in enumerate(tweet_elements[1:max_replies+1]):
                try:
                    # Get reply text
                    text_element = await element.query_selector('[data-testid="tweetText"]')
                    text = await text_element.inner_text() if text_element else ""
                    
                    if not text or len(text) < 5:
                        continue
                    
                    # Get reply author
                    author = "unknown"
                    try:
                        author_links = await element.query_selector_all('a[href^="/"]')
                        for link in author_links:
                            href = await link.get_attribute("href")
                            if href and not any(x in href for x in ['/status/', '/search', '/explore']):
                                author = href.strip("/").split("/")[0]
                                if author and len(author) > 0:
                                    break
                    except:
                        pass
                    
                    replies.append({
                        "author": author,
                        "content": clean_text(text),
                        "is_reply": True
                    })
                    
                except Exception as e:
                    continue
            
            print(f"      -> Found {len(replies)} replies")
            
        except Exception as e:
            print(f"      -> Could not get replies: {e}")
        
        return replies
    
    async def search_query(self, query: str) -> int:
        """Search Twitter for a query and collect tweets."""
        tweets_collected = 0
        
        try:
            print(f"  Searching for: {query}")
            
            # Navigate to search with domcontentloaded instead of networkidle
            search_url = self.SEARCH_URL.format(query=query.replace(" ", "%20"))
            
            try:
                await self.page.goto(search_url, wait_until="domcontentloaded", timeout=45000)
            except Exception as e:
                print(f"  Navigation timeout, continuing anyway...")
            
            # Wait for page to settle
            await self._random_delay(3, 5)
            
            # Scroll to load more tweets
            await self._scroll_page(self.scroll_count)
            
            # Extract tweets
            tweets = await self._extract_tweets_from_page()
            
            # Save tweets
            for tweet_data in tweets:
                if not self._tweet_exists(tweet_data["external_id"]):
                    post = Post(
                        platform="twitter",
                        external_id=tweet_data["external_id"],
                        subreddit=query,
                        author=tweet_data["author"],
                        title=None,
                        content=tweet_data["content"],
                        post_type="tweet",
                        score=tweet_data["score"],
                        url=tweet_data["url"],
                        created_at=tweet_data["created_at"]
                    )
                    
                    with session_scope() as session:
                        session.add(post)
                        tweets_collected += 1
            
            print(f"    -> Collected {tweets_collected} new tweets")
            
        except Exception as e:
            print(f"  Error searching '{query}': {e}")
        
        return tweets_collected
    
    async def collect_from_account(self, username: str, collect_replies: bool = True) -> dict:
        """
        Collect tweets from a specific account AND their replies.
        Replies show the TRUE public sentiment - not just the original post.
        """
        tweets_collected = 0
        replies_collected = 0
        tweet_urls = []  # Store URLs to collect replies later
        
        try:
            print(f"  Collecting from @{username}")
            
            try:
                await self.page.goto(f"{self.TWITTER_URL}/{username}", wait_until="domcontentloaded", timeout=45000)
            except:
                print(f"  Navigation timeout for @{username}, continuing...")
            
            await self._random_delay(3, 5)
            await self._scroll_page(self.scroll_count)
            
            tweets = await self._extract_tweets_from_page()
            
            # First pass: save tweets and collect URLs
            for tweet_data in tweets:
                if not self._tweet_exists(tweet_data["external_id"]):
                    post = Post(
                        platform="twitter",
                        external_id=tweet_data["external_id"],
                        subreddit=f"@{username}",
                        author=tweet_data["author"],
                        title=None,
                        content=tweet_data["content"],
                        post_type="tweet",
                        score=tweet_data["score"],
                        url=tweet_data["url"],
                        created_at=tweet_data["created_at"]
                    )
                    
                    with session_scope() as session:
                        session.add(post)
                        tweets_collected += 1
                    
                    # Store URL for reply collection
                    tweet_urls.append({
                        "url": tweet_data["url"],
                        "source": f"@{username}"
                    })
            
            print(f"    -> Collected {tweets_collected} new tweets")
            
            # Second pass: collect replies (this shows REAL public sentiment)
            if collect_replies and tweet_urls:
                print(f"    [INFO] Collecting replies to understand public reaction...")
                
                for tweet_info in tweet_urls[:5]:  # Limit to 5 tweets for speed
                    replies = await self.collect_replies_for_tweet(tweet_info["url"], max_replies=8)
                    
                    for reply in replies:
                        # Create unique ID for the reply
                        reply_id = f"reply_{hash(reply['content'][:50])}_{hash(reply['author'])}"[:20]
                        external_id = f"twitter_{reply_id}"
                        
                        if not self._tweet_exists(external_id):
                            # Mark as reply with prefix so we can identify it
                            post = Post(
                                platform="twitter",
                                external_id=external_id,
                                subreddit=f"[REPLY] {tweet_info['source']}",  # Mark as reply
                                author=reply["author"],
                                title=None,
                                content=reply["content"],
                                post_type="reply",  # Different post type
                                score=0,
                                url=tweet_info["url"],  # Link to original tweet
                                created_at=datetime.utcnow()
                            )
                            
                            with session_scope() as session:
                                session.add(post)
                                replies_collected += 1
                    
                    await self._random_delay(2, 4)
                
                print(f"    [REPLIES] Collected {replies_collected} replies (shows PUBLIC SENTIMENT)")
            
        except Exception as e:
            print(f"  Error collecting from @{username}: {e}")
        
        return {"tweets": tweets_collected, "replies": replies_collected}
    
    async def collect_all_async(self) -> dict:
        """Collect from all configured queries and accounts."""
        print(f"\n{'='*50}")
        print(f"Starting Twitter/X collection at {datetime.now()}")
        print(f"Queries: {', '.join(self.search_queries)}")
        print(f"Accounts: {', '.join(['@' + a for a in self.accounts])}")
        print(f"{'='*50}\n")
        
        # Create collection log
        log = CollectionLog(status="running")
        with session_scope() as session:
            session.add(log)
            session.flush()
            log_id = log.id
        
        total_tweets = 0
        total_replies = 0  # Track replies - shows TRUE public sentiment
        errors = []
        
        try:
            await self._init_browser()
            
            # First visit Twitter homepage to establish cookies
            print("Initializing browser session...")
            try:
                await self.page.goto(self.TWITTER_URL, wait_until="domcontentloaded", timeout=30000)
                await self._random_delay(2, 4)
            except:
                print("Initial page load timed out, continuing...")
            
            # Collect from search queries
            for query in self.search_queries:
                try:
                    count = await self.search_query(query)
                    total_tweets += count
                    await self._random_delay(3, 6)
                except Exception as e:
                    errors.append(f"Query '{query}': {str(e)}")
            
            # Collect from accounts (now also collects replies!)
            for account in self.accounts:
                try:
                    result = await self.collect_from_account(account, collect_replies=True)
                    total_tweets += result["tweets"]
                    total_replies += result["replies"]
                    await self._random_delay(3, 6)
                except Exception as e:
                    errors.append(f"@{account}: {str(e)}")
            
        finally:
            await self._close_browser()
        
        # Update collection log
        with session_scope() as session:
            log = session.query(CollectionLog).get(log_id)
            if log:
                log.completed_at = datetime.utcnow()
                log.posts_collected = total_tweets
                log.comments_collected = total_replies  # Now tracking replies!
                log.errors = "\n".join(errors) if errors else None
                log.status = "completed" if not errors else "completed_with_errors"
        
        print(f"\n{'='*50}")
        print(f"Collection complete!")
        print(f"Tweets: {total_tweets}")
        print(f"Replies (PUBLIC SENTIMENT): {total_replies}")
        if errors:
            print(f"Errors: {len(errors)}")
        print(f"{'='*50}\n")
        
        return {
            "tweets_collected": total_tweets,
            "replies_collected": total_replies,
            "errors": errors
        }
    
    def collect_all(self) -> dict:
        """Synchronous wrapper for collect_all_async."""
        return asyncio.run(self.collect_all_async())
    
    async def login_interactive_async(self):
        """Run interactive login session to save credentials."""
        print(f"\n{'='*50}")
        print(f"TWITTER/X MANUAL LOGIN MODE")
        print(f"1. A browser window will open")
        print(f"2. Log in manually (use Google, 2FA, etc.)")
        print(f"3. Once you reach the Home feed, return here")
        print(f"4. Press ENTER to save your session")
        print(f"{'='*50}\n")
        
        try:
            self.headless = False  # Force visible
            await self._init_browser()
            
            print("Opening login page...")
            await self.page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded")
            
            # Wait for user input in terminal
            await asyncio.get_event_loop().run_in_executor(None, input, "Press ENTER after you have successfully logged in...")
            
            # Save state
            print("Saving session state...")
            os.makedirs(os.path.dirname(self.AUTH_FILE), exist_ok=True)
            await self.page.context.storage_state(path=self.AUTH_FILE)
            print(f"[OK] Session saved to {self.AUTH_FILE}")
            print("You can now run 'python main.py collect' and it will be auto-logged in!")
            
        finally:
            await self._close_browser()

    def login_interactive(self):
        """Synchronous wrapper for login_interactive_async."""
        asyncio.run(self.login_interactive_async())


def run_collection():
    """Run a collection cycle."""
    init_db()
    collector = TwitterCollector()
    return collector.collect_all()


def run_login():
    """Run manual login flow."""
    collector = TwitterCollector()
    collector.login_interactive()



if __name__ == "__main__":
    run_collection()
