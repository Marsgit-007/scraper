import scrapy
import re
from urllib.parse import urljoin, urlparse

class EmailSpider(scrapy.Spider):
    name = "email_spider"
    

    def __init__(self, start_url=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not start_url:
            raise ValueError("You must provide a start_url parameter")
        
        self.start_urls = [start_url]
        domain = urlparse(start_url).netloc
        self.allowed_domains = [domain]
        self.emails_found = set()
        # Track visited URLs to prevent redundant requests
        self.visited_urls = set()

        self.keywords = ["contact", "about", "staff", "directory", 
                         "faculty", "team", "administration"]
        self.keyword_regex = re.compile("|".join(self.keywords), re.IGNORECASE)

    def parse(self, response):
        # Extract emails
        emails = set(re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}", response.text))
        for email in emails:
            self.emails_found.add(email.lower()) # Normalize to lowercase

        # Extract and filter links
        links = response.css("a::attr(href)").getall()
        for link in links:
            full_url = urljoin(response.url, link)
            
            # Check domain and keywords, and ensure we haven't visited it yet
            if (self.allowed_domains[0] in full_url and 
                self.keyword_regex.search(full_url) and 
                full_url not in self.visited_urls):
                
                self.visited_urls.add(full_url)
                yield scrapy.Request(full_url, callback=self.parse)

    def closed(self, reason):
        print(f"\n✅ Found {len(self.emails_found)} unique emails:\n")
        for email in sorted(self.emails_found):
            print(email)