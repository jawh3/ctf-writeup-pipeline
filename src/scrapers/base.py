"""Base scraper class with rate limiting and common functionality."""
import time
import random
import httpx
from typing import Optional
import yaml


class BaseScraper:
    """Base class for all scrapers with rate limiting."""
    
    def __init__(self, config_path: str = "config/scraper_config.yaml"):
        """Initialize scraper with configuration."""
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        self.scraper_config = self.config['scraper']
        
        # Create HTTP client
        self.client = httpx.Client(
            headers={'User-Agent': self.scraper_config['user_agent']},
            timeout=self.scraper_config['timeout'],
            follow_redirects=True
        )
        
        self.last_request_time = 0
    
    def _rate_limit(self):
        """Enforce rate limiting between requests."""
        delay = random.uniform(
            self.scraper_config['delay_min'],
            self.scraper_config['delay_max']
        )
        
        elapsed = time.time() - self.last_request_time
        if elapsed < delay:
            sleep_time = delay - elapsed
            print(f"  [Rate limit] Sleeping {sleep_time:.1f}s")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def get(self, url: str, **kwargs) -> Optional[httpx.Response]:
        """Make a GET request with rate limiting and retries."""
        self._rate_limit()
        
        for attempt in range(self.scraper_config['max_retries']):
            try:
                print(f"  [GET] {url}")
                response = self.client.get(url, **kwargs)
                response.raise_for_status()
                return response
            except httpx.HTTPError as e:
                print(f"  [ERROR] Attempt {attempt + 1} failed: {e}")
                if attempt < self.scraper_config['max_retries'] - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                else:
                    print(f"  [FAILED] Gave up after {self.scraper_config['max_retries']} attempts")
                    return None
    
    def close(self):
        """Close the HTTP client."""
        self.client.close()
