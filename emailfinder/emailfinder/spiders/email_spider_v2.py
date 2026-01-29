import scrapy
import re
import pandas as pd
import os
from urllib.parse import urlparse, urljoin
from scrapy.crawler import CrawlerProcess
from scrapy.http import TextResponse

class EmailBatchSpider(scrapy.Spider):
    name = "email_batch_spider"

    def __init__(self, df, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.df = df
        self.initial_urls = self.df['website'].tolist()
        self.results = {url: set() for url in self.initial_urls}
        self.keywords = ["contact", "about", "staff", "team", "directory"]
        self.keyword_regex = re.compile("|".join(self.keywords), re.IGNORECASE)

    def start_requests(self):
        for url in self.initial_urls:
            yield scrapy.Request(url=url, callback=self.parse, meta={'original_url': url})

    def parse(self, response):
        # FIX 1: Only process if the response is text/HTML
        if not isinstance(response, TextResponse):
            self.logger.info(f"Skipping non-text response: {response.url}")
            return

        original_url = response.meta.get('original_url')
        
        # Extract emails
        emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}", response.text)
        if original_url in self.results:
            for email in emails:
                self.results[original_url].add(email.lower())

        # Follow links
        links = response.css("a::attr(href)").getall()
        domain = urlparse(original_url).netloc
        
        for link in links:
            full_url = urljoin(response.url, link)
            
            # FIX 2: Skip common binary file extensions in the URL
            if any(full_url.lower().endswith(ext) for ext in ['.pdf', '.jpg', '.png', '.docx', '.xlsx', '.zip']):
                continue

            if domain in urlparse(full_url).netloc and self.keyword_regex.search(full_url):
                yield scrapy.Request(
                    full_url, 
                    callback=self.parse, 
                    meta={'original_url': original_url}
                )
# --- Execution Logic ---

# 1. Load your CSV (using the 'r' prefix for the path)
if not os.path.exists("exports"):
    os.makedirs("exports")
input_file = input("enter the path to the csv: ")
base_name = os.path.basename(input_file)
file_root, file_ext = os.path.splitext(base_name)
df = pd.read_csv(input_file)

# 2. Setup the Crawler Process
process = CrawlerProcess({
    'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'LOG_LEVEL': 'INFO',
})

# 3. FIX: Pass the CLASS name, not an instance. 
# We pass 'df' as a keyword argument which goes to the Spider's __init__
process.crawl(EmailBatchSpider, df=df)

# This creates a reference to the crawler so we can access results later
crawler = list(process.crawlers)[0]

process.start() # The script stops here until crawling finishes

# 4. Access the spider instance created by Scrapy to get the results
spider_instance = crawler.spider

def format_emails(url):
    email_set = spider_instance.results.get(url, [])
    # If the set has data, join them; otherwise, return "failed"
    return ", ".join(sorted(email_set)) if email_set else "failed"

df['discovered_emails'] = df['website'].apply(format_emails)

# 5. Save
df.to_csv(fr'exports\{file_root}_with_emails.csv', index=False)
print("\n✅ Extraction complete!")