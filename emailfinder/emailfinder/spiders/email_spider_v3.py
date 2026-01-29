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
        # We use the cleaned 'website' column from the dataframe
        self.initial_urls = self.df['website'].tolist()
        self.results = {url: set() for url in self.initial_urls}
        self.keywords = ["contact", "about", "staff", "team", "directory"]
        self.keyword_regex = re.compile("|".join(self.keywords), re.IGNORECASE)

    def start_requests(self):
        for url in self.initial_urls:
            url_str = str(url).strip()
            if not url_str or url_str.lower() == 'nan':
                continue
            
            # Ensure the URL has a scheme
            clean_url = url_str if url_str.startswith(('http://', 'https://')) else f'https://{url_str}'
            
            yield scrapy.Request(
                url=clean_url, 
                callback=self.parse, 
                meta={'original_url': url},
                errback=self.handle_error
            )

    def parse(self, response):
        if not isinstance(response, TextResponse):
            return

        original_url = response.meta.get('original_url')
        
        # Extract emails
        emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,6}", response.text)
        if original_url in self.results:
            for email in emails:
                self.results[original_url].add(email.lower())

        # Follow links
        links = response.css("a::attr(href)").getall()
        domain = urlparse(response.url).netloc
        
        for link in links:
            full_url = urljoin(response.url, link)
            
            if any(full_url.lower().endswith(ext) for ext in ['.pdf', '.jpg', '.png', '.docx', '.xlsx', '.zip']):
                continue

            if domain in urlparse(full_url).netloc and self.keyword_regex.search(full_url):
                yield scrapy.Request(
                    full_url, 
                    callback=self.parse, 
                    meta={'original_url': original_url}
                )

    def handle_error(self, failure):
        self.logger.error(repr(failure))

# --- Execution Logic ---

if __name__ == "__main__":
    print("\n--- Email Scraper v3 ---")
    
    if not os.path.exists("exports"):
        os.makedirs("exports")

    # 1. Load and Clean CSV
    input_path = input("Enter the path to the CSV: ").strip().strip('"') 
    
    if not os.path.exists(input_path):
        print(f"❌ ERROR: The file path '{input_path}' does not exist.")
        exit()

    try:
        df = pd.read_csv(input_path)
        print(f"📖 CSV loaded. Found {len(df)} rows.")
    except Exception as e:
        print(f"❌ ERROR reading CSV: {e}")
        exit()

    # Automatic Column Detection: find 'website' regardless of capitalization
    target_col = None
    for col in df.columns:
        if col.lower() == 'website':
            target_col = col
            break

    if not target_col:
        print(f"❌ ERROR: Could not find a column named 'website'.")
        print(f"Found columns: {list(df.columns)}")
        exit()
    
    # Standardize column name to 'website' for the spider
    if target_col != 'website':
        df = df.rename(columns={target_col: 'website'})

    # Drop empty rows
    df = df.dropna(subset=['website'])
    print(f"✅ Data cleaned. {len(df)} valid URLs to process.")

    base_name = os.path.basename(input_path)
    file_root, _ = os.path.splitext(base_name)

    # 2. Setup Crawler
    print("🚀 Starting the Scrapy engine... (This may take a moment)")
    process = CrawlerProcess({
        'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'LOG_LEVEL': 'INFO',
        'REQUEST_FINGERPRINTER_IMPLEMENTATION': '2.7',
# --- FOCUS LIMITS ---
        'DOWNLOAD_TIMEOUT': 10,    # Don't wait more than 10s for a slow site
        'DEPTH_LIMIT': 5,         # Only go 2 clicks deep (Homepage -> Contact Page)
        'CONCURRENT_REQUESTS': 32, # Process 32 URLs at the same time
        'RETRY_ENABLED': False,    # Don't waste time retrying dead sites
    })

    process.crawl(EmailBatchSpider, df=df)
    process.start() 

    # 3. Post-Process Results
    print("\n📝 Finalizing data...")
    crawler = list(process.crawlers)[0]
    spider_instance = crawler.spider

    def format_emails(url):
        email_set = spider_instance.results.get(url, [])
        return ", ".join(sorted(email_set)) if email_set else "failed"

    df['discovered_emails'] = df['website'].apply(format_emails)

    # Statistics
    total_rows = len(df)
    failed_count = (df['discovered_emails'] == "failed").sum()
    success_count = total_rows - failed_count

    # 4. Save to CSV
    output_path = os.path.join("exports", f"{file_root}_with_emails.csv")
    try:
        df.to_csv(output_path, index=False)
        print("="*40)
        print(f"✅ EXTRACTION COMPLETE")
        print(f"📊 Total processed: {total_rows}")
        print(f"📧 Successes:       {success_count}")
        print(f"❌ Failed/Empty:    {failed_count}")
        print(f"📂 Result Saved:    {output_path}")
        print("="*40)
    except PermissionError:
        print(f"\n❌ ERROR: Please close '{output_path}' in Excel and try again.")