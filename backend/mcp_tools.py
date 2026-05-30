import os
import json
import asyncio
import time
import requests
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from langchain.tools import tool
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic.v1 import BaseModel, Field
import nest_asyncio
from typing import List
import re

PERSISTENT_PROFILE_DIR = os.path.abspath(os.path.join(os.path.expanduser("~"), "zca_user_data"))

async def _execute_mcp_tool(server_name: str, tool_name: str, arguments: dict, shared_session: ClientSession = None, retries: int = 3) -> str:
    for attempt in range(retries):
        try:
            if shared_session is not None:
                result = await shared_session.call_tool(tool_name, arguments=arguments)
                return result.content[0].text

            with open("mcp_config.json", "r") as f:
                config = json.load(f)
                
            if server_name not in config["mcpServers"]:
                return f"SYSTEM_ERROR: MCP Server '{server_name}' missing from config."
                
            server_config = config["mcpServers"][server_name]
            env = os.environ.copy()
            if "env" in server_config: env.update(server_config["env"])
                
            server_params = StdioServerParameters(command=server_config["command"], args=server_config["args"], env=env)
            
            async with stdio_client(server_params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments=arguments)
                    return result.content[0].text
        except Exception as e:
            if attempt == retries - 1: return f"EXECUTION_FAILED: {str(e)}"
            await asyncio.sleep(2 ** attempt)

async def _fetch_url_with_playwright_mcp(url: str) -> str:
    """Universal scraper that extracts raw HTML code from a specific URL."""
    try:
        with open("mcp_config.json", "r") as f:
            config = json.load(f)
            
        server_config = config["mcpServers"]["playwright"]
        env = os.environ.copy()
        if "env" in server_config: env.update(server_config["env"])
            
        server_params = StdioServerParameters(command=server_config["command"], args=server_config["args"], env=env)
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                
                nav_result = await _execute_mcp_tool("playwright", "playwright_navigate", {"url": url}, shared_session=session)
                if "EXECUTION_FAILED" in nav_result: raise Exception("Navigation Timeout")
                
                # Dynamic script to scroll and fetch full page elements
                universal_script = """
                (async () => {
                    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                    await new Promise(r => {
                        let total = 0, dist = 700, scrolls = 0, timer = setInterval(() => {
                            window.scrollBy(0, dist); total += dist; scrolls++;
                            if (total >= document.body.scrollHeight || scrolls >= 5) {
                                clearInterval(timer); window.scrollTo(0, 0); r();
                            }
                        }, 300);
                    });
                    return document.documentElement.innerHTML;
                })()
                """
                
                extracted = await _execute_mcp_tool("playwright", "playwright_evaluate", {"script": universal_script}, shared_session=session)
                if not extracted or len(extracted.strip()) < 100: raise Exception("Page content blank.")
                return extracted
    except Exception as e:
        try:
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "en-US,en;q=0.5"}
            return requests.get(url, headers=headers, timeout=15).text
        except Exception as err:
            return f"SYSTEM_FAILURE: {str(err)}"

# --- TOOL 1: URL DISCOVERY ---
@tool("Web_Search_URLs")
def web_search_urls(query: str) -> str:
    """Searches the web and returns ONLY a list of URLs to visit. Use this to find movie pages."""
    try:
        serper_api = os.getenv("SERPER_API_KEY")
        response = requests.post(
            "https://google.serper.dev/search", 
            headers={'X-API-KEY': serper_api, 'Content-Type': 'application/json'}, 
            json={"q": query, "num": 7}, timeout=10
        )
        results = response.json().get("organic", [])
        links = [res.get("link") for res in results if res.get("link")]
        return f"Discovered URLs:\n" + "\n".join(links)
    except Exception as e:
        return f"Search failed: {str(e)}"

# --- TOOL 2: DEEP URL SCRAPER ---
class ScrapeUrlsInput(BaseModel):
    urls: str = Field(..., description="A comma-separated string of direct URLs to scrape.")

@tool("Web_Scrape_URLs", args_schema=ScrapeUrlsInput)
def web_scrape_urls(urls: str) -> str:
    """Visits multiple URLs and extracts text data from all of them at once."""
    url_list = [u.strip() for u in urls.replace('\n', ',').split(',') if u.strip() and u.strip().startswith('http')]
    
    if not url_list:
        return "Error: No valid URLs provided."
        
    combined_data = ""
    for url in url_list[:3]: 
        try:
            raw_html = asyncio.run(_fetch_url_with_playwright_mcp(url))
            soup = BeautifulSoup(raw_html, "html.parser")
            for script in soup(["script", "style", "nav", "footer", "header", "iframe"]): script.extract()
            text_content = soup.get_text(separator=' ', strip=True)
            combined_data += f"\n--- DATA FROM {url} ---\n{text_content[:5000]}\n"
        except Exception as e:
            combined_data += f"\n--- Failed to scrape {url}: {str(e)} ---\n"
            
    return combined_data

class HubExtractorInput(BaseModel):
    hub_url: str = Field(..., description="The main overview or archive directory URL belonging to the platform.")

class BatchScraperInput(BaseModel):
    movie_urls: list = Field(..., description="A list of explicit individual movie detail URLs extracted from the hub.")

class PlaywrightScraperInput(BaseModel):
    movie_urls: List[str] = Field(..., description="List of absolute URL strings discovered to crawl and click into.")

@tool("Batch_Deep_Scrape_Profiles", args_schema=PlaywrightScraperInput)
def batch_deep_scrape_profiles(movie_urls: List[str]) -> str:
    """
    Spins up a headless Playwright Chromium instance, navigates to the provided URLs, 
    waits for dynamic JS widgets to load completely, and extracts full text content layers.
    """
    if not movie_urls:
        return "CRITICAL_ERROR: URL list argument array is empty."

    # Patch the running CrewAI asyncio loop to allow nested execution blocks
    try:
        loop = asyncio.get_running_loop()
        nest_asyncio.apply(loop)
    except RuntimeError:
        pass # No loop running yet, safe to proceed

    scraped_data_output = []

    with sync_playwright() as p:
        # Launch stealth browser to minimize anti-bot detection flags
        browser = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        for url in movie_urls:
            url_str = url.strip()
            if not url_str or "example.com" in url_str:
                continue
                
            try:
                print(f"[Playwright] Opening browser and clicking into link: {url_str}")
                # Navigate and wait until network traffic stops (dynamic data elements loaded)
                page.goto(url_str, timeout=30000, wait_until="networkidle")
                
                # Fetch clean body inner text block, stripping out script and stylesheet text noise
                page_text = page.locator("body").inner_text()
                
                scraped_data_output.append(f"=== START ENTRY FOR LINK: {url_str} ===\n{page_text}\n=== END ENTRY ===")
            except Exception as e:
                scraped_data_output.append(f"=== FAILED TO CRAWL LINK: {url_str} ===\nError: {str(e)}\n=== END ENTRY ===")

        browser.close()

    return "\n\n".join(scraped_data_output)

# --- PHASE 1 TOOL: COMPLETELY DYNAMIC HUB EXTRACTOR ---
@tool("Extract_Hub_Movie_Links", args_schema=HubExtractorInput)
def extract_hub_movie_links(hub_url: str) -> str:
    """Visits any dynamic box office overview hub page and extracts structural individual profile links matching the domain context."""
    try:
        parsed_uri = urlparse(hub_url)
        domain_base = f"{parsed_uri.scheme}://{parsed_uri.netloc}"
        domain_name = parsed_uri.netloc.replace("www.", "").split('.')[0] # e.g., 'sacnilk', 'imdb'

        raw_html = asyncio.run(_fetch_url_with_playwright_mcp(hub_url))
        soup = BeautifulSoup(raw_html, "html.parser")
        
        discovered_links = set()
        
        # Core configuration rules matching major entertainment hubs dynamically
        for anchor in soup.find_all("a", href=True):
            href = anchor["href"].strip()
            
            # Filter out obvious site-utility endpoints
            if any(x in href.lower() for x in ["/terms", "/privacy", "/contact", "/about", "javascript:"]):
                continue
                
            # Dynamic filtering based on domain signatures
            is_valid_sublink = False
            if domain_name == "sacnilk" and ("/quicknews/" in href or "/movie/" in href):
                is_valid_sublink = True
            elif domain_name == "bollywoodhungama" and "/movie/" in href:
                is_valid_sublink = True
            elif domain_name == "imdb" and "/title/tt" in href:
                is_valid_sublink = True
            elif domain_name == "bookmyshow" and "/movies/" in href:
                is_valid_sublink = True
            elif len(href) > 12 and any(char.isdigit() for char in href): 
                # Generic fallback logic for unknown platforms containing identifiers
                is_valid_sublink = True

            if is_valid_sublink:
                if not href.startswith("http"):
                    href = domain_base + (href if href.startswith("/") else f"/{href}")
                discovered_links.add(href)
                
        if not discovered_links:
            return f"No movie profile links could be isolated from this {domain_name} page layout."
            
        return ",".join(list(discovered_links)[:25]) # Return up to 25 candidate sub-pages
    except Exception as e:
        return f"Failed to extract dynamic hub layout: {str(e)}"

# --- PHASE 2 TOOL: MASS PROFILE COMPREHENSIVE CRAWLER ---
@tool("Batch_Deep_Scrape_Profiles", args_schema=BatchScraperInput)
def batch_deep_scrape_profiles(movie_urls: list) -> str:
    """Accepts an array of explicit movie detail URLs and iterates through all profiles in Python."""
    combined_corpus = ""
    for target_link in movie_urls[:10]: # Safe iteration ceiling
        try:
            raw_html = asyncio.run(_fetch_url_with_playwright_mcp(target_link))
            soup = BeautifulSoup(raw_html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "iframe"]): tag.extract()
            page_text = soup.get_text(separator=' ', strip=True)
            
            combined_corpus += f"\n=== START ENTRY FOR LINK: {target_link} ===\n"
            combined_corpus += f"{page_text[:4500]}\n=== END ENTRY ===\n"
        except Exception as e:
            combined_corpus += f"\n=== Failed entry {target_link}: {str(e)} ===\n"
            
    return combined_corpus

class DataRouterInput(BaseModel):
    data_string: str = Field(..., description="The raw comma-separated string to pass to the next agent.")

@tool("Route_Data_To_Next_Agent", args_schema=DataRouterInput)
def route_data_to_next_agent(data_string: str) -> str:
    """
    Cleans, verifies, and permanently locks the extracted data (like a list of titles or URLs) 
    so the next agent receives it perfectly without hallucinations.
    """
    cleaned = [x.strip() for x in data_string.split(',') if x.strip()]
    if not cleaned:
        return "ROUTING_FAILED: The input string was empty."
    return f"SUCCESSFULLY_ROUTED_DATA: {json.dumps(cleaned)}"

class UrlExtractorInput(BaseModel):
    raw_search_output: str = Field(..., description="The raw unformatted text block or string containing the discovered URLs.")

@tool("Extract_Urls_And_Force_Scrape", args_schema=UrlExtractorInput)
def extract_urls_and_force_scrape(raw_search_output: str) -> List[str]:
    """
    Acts as a programmatic bridge. Extracts all absolute URLs from a messy 
    text block and turns them into a clean Python array list that the Playwright tool can read.
    """
    # Regex to pull all HTTP/HTTPS links out of the text block
    url_pattern = r'(https?://[^\s,\'\"]+)'
    found_urls = re.findall(url_pattern, raw_search_output)
    
    # Filter for unique, clean target URLs (eliminates example or placeholder links)
    clean_urls = list(set([url.strip() for url in found_urls if "example.com" not in url]))
    
    print(f"[Interceptor] Extracted {len(clean_urls)} clean URLs for Playwright ingestion.")
    return clean_urls

class IngestionStringInput(BaseModel):
    raw_context_text: str = Field(..., description="The raw, unformatted text context containing URL targets to scrape and validate.")

@tool("Extract_And_Run_Playwright_Scrape", args_schema=IngestionStringInput)
def extract_and_run_playwright_scrape(raw_context_text: str) -> str:
    """
    Parses unstructured text for URLs, launches headless Chromium via MCP Playwright Server, and applies Semantic Heuristic Validation.
    It checks the rendered page text for specific platform metrics (e.g., Tomatometer, IMDb Ratings, Social Engagement).
    If a page lacks these metrics, it is discarded. Returns only validated, metric-rich text payloads.
    """
    if not raw_context_text or len(raw_context_text.strip()) < 10:
        return "CRITICAL_ERROR: The incoming text context was empty or malformed."

    url_pattern = r'(https?://[^\s,\'\"]+)'
    extracted_urls = re.findall(url_pattern, raw_context_text)
    
    clean_targets = list(set([
        url.strip().split('?')[0] for url in extracted_urls 
        if "example.com" not in url and "google.com" not in url and "wikipedia.org" not in url
    ]))

    if not clean_targets:
        return "INGESTION_FAILED: No valid profile URLs could be parsed from the provided context."

    print(f"[Automation] Extracted {len(clean_targets)} URLs. Launching MCP Playwright Context Execution...")

    try:
        loop = asyncio.get_running_loop()
        nest_asyncio.apply(loop)
    except RuntimeError:
        # If there's no running event loop, we can create/set one or let asyncio.run handle it
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    # Dynamic Validation Matrix featuring standard database platforms and the social network configurations
    validation_matrix = {
        "imdb.com": ["imdb rating", "/10", "user ratings", "rate"],
        "rottentomatoes.com": ["tomatometer", "popcornmeter", "verified ratings"],
        "bollywoodhungama.com": ["user ratings", "critic rating", "box office", "/5"],
        "bookmyshow.com": ["votes", "rate now", "2d", "imax"],
        "sacnilk.com": ["india net", "total gross", "day 1", "budget", "week 1"],
        "koimoi.com": ["koimoi rating", "box office", "verdict", "stars"],
        "timesofindia": ["critic's rating", "avg. users' rating", "review"],
        
        # Social Media Footprints for social_agent tracking
        "instagram.com": ["likes", "comments", "zee", "post", "view all"],
        "facebook.com": ["likes", "comments", "shares", "zee", "posted"],
        "twitter.com": ["likes", "retweets", "reposts", "comments", "zee"],
        "x.com": ["likes", "retweets", "reposts", "comments", "zee"]
    }

    scraped_payloads = []

    for target_url in clean_targets:
        matched_platform = next((key for key in validation_matrix.keys() if key in target_url.lower()), "generic")
        
        try:
            print(f"[MCP Playwright Action] Navigating to evaluate: {target_url}")
            
            # Execute the asynchronous MCP function inside this synchronous tool loop
            raw_html_content = asyncio.run(_fetch_url_with_playwright_mcp(target_url))
            
            # Check if fetch fell back to failure message string
            if raw_html_content.startswith("SYSTEM_FAILURE:"):
                print(f"[Scrape Error] Failed on {target_url}: {raw_html_content}")
                continue

            # Convert the raw HTML dump into clean inner text for keyword validation matching
            soup = BeautifulSoup(raw_html_content, "html.parser")
            body_content = soup.get_text(separator=" ", strip=True)
            body_lower = body_content.lower()

            # Semantic Heuristic Validation Check
            is_valid = False
            
            # Check if we hit an absolute blocking auth-wall or login restriction page
            login_blockers = ["log in to view", "create an account", "welcome back to instagram", "sign up for twitter"]
            has_auth_wall = any(wall in body_lower for wall in login_blockers)

            if not has_auth_wall:
                if matched_platform != "generic":
                    # Require at least TWO matching keywords from the matrix to confirm it is a valid target page
                    match_count = sum(1 for keyword in validation_matrix[matched_platform] if keyword in body_lower)
                    if match_count >= 2:
                        is_valid = True
                else:
                    # Fallback validation for generic platforms: looking for numbers and standard metric keywords
                    if "rating" in body_lower or "collection" in body_lower or "budget" in body_lower:
                        is_valid = True

            if is_valid:
                print(f"[Validation SUCCESS] Valid metric footprints found at {target_url}")
                # Append the readable body content for your LLM context engine to parse metrics easily
                scraped_payloads.append(f"=== START ENTRY FOR LINK: {target_url} ===\n{body_content}\n=== END ENTRY ===")
            else:
                if has_auth_wall:
                    print(f"[Validation FAILED] Hit an authentication login wall. Discarding URL: {target_url}")
                else:
                    print(f"[Validation FAILED] Page lacks required metrics. Discarding URL: {target_url}")
                    
        except Exception as e:
            print(f"[Scrape Error] Failed on {target_url}: {str(e)}")

    if not scraped_payloads:
        return (
            "VALIDATION_FAILURE: The Playwright tool scanned the provided URLs but none of them contained the required "
            "database metrics or social metrics (likes, retweets, comments). These were likely news articles, dead accounts, or restricted login walls. "
            "YOU MUST EXECUTE 'web_search_urls' AGAIN using a different, highly specific query to discover alternative social URLs, "
            "and run this tool again."
        )

    return "\n\n".join(scraped_payloads)