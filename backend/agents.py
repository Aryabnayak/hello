import os
import json
import re
from crewai import Agent, Task, Crew, Process
from backend.mcp_tools import web_search_urls, web_scrape_urls, extract_and_run_playwright_scrape
from backend.db_manager import database_dynamic_inserter
from backend.llm_rotator import llm_manager

def run_extraction_crew(user_query: str):
    current_llm = llm_manager.get_llm()

    clean_query = user_query.lower().replace(" ", "").replace(".", "")
    if 'sacnilk' in clean_query:
        target_platform = "sacnilk"
    elif 'bollywoodhungama' in clean_query:
        target_platform = "bollywoodhungama"
    elif 'koimoi' in clean_query:
        target_platform = "koimoi"
    elif 'imdb' in clean_query:
        target_platform = "imdb"
    elif 'bookmyshow' in clean_query:
        target_platform = "bookmyshow"
    elif 'boxofficeindia' in clean_query:
        target_platform = "boxofficeindia"
    elif 'rottentomatoes' in clean_query:
        target_platform = "rottentomatoes"
    elif 'toi' in clean_query or 'timesofindia' in clean_query:
        target_platform = "timesofindia"
    else:
        target_platform = "rottentomatoes"

    # =========================================================================
    # RECURSIVE AUTONOMOUS AGENT
    # =========================================================================
    web_agent = Agent(
        role="Heuristic Web Scraper and Validator",
        goal=f"Extract live 2025 movie data profiles from {target_platform}. Continuously search and evaluate URLs until exact database metrics are found.",
        backstory=(
            f"You are a relentless data harvesting engine. If the pages you scrape do not contain the strict metric footprints "
            f"for {target_platform} (such as absolute rating numbers, review integers, or box office tables), you do not give up. "
            f"You automatically generate new search queries to discover deeper URLs and run the Playwright scraper again until successful."
        ),
        verbose=True,
        allow_delegation=False,
        max_iter=40,  # Maximized iteration threshold to accommodate recursive failover loops
        tools=[web_search_urls, web_scrape_urls, extract_and_run_playwright_scrape],
        llm=current_llm
    )
    db_agent = Agent(
        role="Strict Database Normalization Engineer",
        goal="Safely ingest validated structural arrays straight into relational table layouts separated by website schemas.",
        backstory=(
            "You are a strict database gatekeeper. You take the JSON array string from the previous task. "
            "If the array is empty '[]', malformed, or contains dummy placeholders, you execute an explicit circuit breaker, "
            "abort the transaction, and insert NOTHING. Otherwise, you push the data exactly to the requested website schema."
        ),
        verbose=True,
        allow_delegation=False,
        max_iter=2,
        tools=[database_dynamic_inserter],
        llm=current_llm
    )

    social_agent = Agent(
        role="Social Media Engagement Tracker",
        goal="Hunt down official movie posters, actor promos, and song releases on Zee Network social channels (Instagram, Facebook, Twitter) and extract quantitative engagement metrics.",
        backstory=(
            "You are a highly specialized social listening algorithm. You do not care about box office numbers; "
            "your only mission is to track social velocity. You generate targeted queries for Zee networks "
            "(e.g., @ZeeTV, @ZeeCineAwards, @ZeeMusicCompany) across Meta and X platforms. You scan the text "
            "for engagement footprints like 'Likes', 'Comments', 'Shares', and 'Retweets'."
        ),
        verbose=True,
        allow_delegation=False,
        max_iter=15,
        tools=[web_search_urls, extract_and_run_playwright_scrape],
        llm=current_llm
    )
    # AGENT 2: DATABASE ENGINEER
    # db_agent = Agent(
    #     role="Strict Database Normalization Engineer",
    #     goal="Safely ingest validated, live structural arrays straight into the relational table layout.",
    #     backstory=(
    #         "You are a strict database gatekeeper. You take the JSON array string from the previous task. "
    #         "If the array is empty '[]', malformed, or contains dummy placeholders (like 'Movie1', 'Sample Title'), "
    #         "you execute an explicit circuit breaker, abort the transaction, and insert NOTHING."
    #     ),
    #     verbose=True,
    #     allow_delegation=False,
    #     max_iter=2,
    #     tools=[database_dynamic_inserter],
    #     llm=current_llm
    # )

    # -------------------------------------------------------------------------
    # MANDATORY TASK SEQUENCE
    # -------------------------------------------------------------------------

    # TASK 1: THE UNBROKEN WEB EXTRACTION LINE
    # TASK 1: THE UNBROKEN WEB EXTRACTION LINE (With Explicit Structural Mandates)
    # TASK 1: THE RECURSIVE DEEP-CRAWL & DATA SCHEMA ENGINE
    # TASK 1: THE UNBROKEN DEEP-CRAWL & CLICK SIMULATOR
    task1 = Task(
        description=(
            f"Analyze the user's explicit request: '{user_query}'\n"
            f"1. INTENT CHECK: Determine if the user explicitly provided specific movie titles to scrape in their query.\n"
            f"2. DIRECT TARGET MODE: If the user provided specific movie names (e.g., 'scrape Dhurandhar and Pathaan'), bypass all Wikipedia search tools. Immediately extract those exact movie titles from the prompt.\n"
            f"3. DISCOVERY MODE (FALLBACK): If the user did NOT provide specific movie names, run 'web_search_urls' to find 'List of Hindi films of 2025 Wikipedia'. Scrape the page using 'web_scrape_urls' and extract exactly 3 real, original Hindi movie titles.\n"
            f"4. OUTPUT PROTOCOL: Output ONLY a clean, comma-separated string of the targeted movie names. Do not include conversational text, notes, or explanations."
        ),
        expected_output="A simple comma-separated string of the requested or discovered movie names.",
        agent=web_agent
    )

    # STAGE 2: Recursive Extraction & Strict Metric Parsing
    task2 = Task(
        description=(
            f"1. Read the 3 specific movie titles generated by Task 1.\n"
            f"2. URL DISCOVERY LOOP: For EACH movie title, run 'web_search_urls' for the target query: 'site:{target_platform}.com [Movie Title] 2025 profile'.\n"
            f"3. Gather the top 3 discovered URLs per movie to account for potential failovers. Pass this complete block of URLs directly as the string input to 'Extract_And_Run_Playwright_Scrape'.\n"
            f"4. RECURSIVE FAILOVER MANDATE: If the Playwright tool returns 'VALIDATION_FAILURE', it means you scraped news articles instead of the database profile. "
            f"You MUST NOT terminate the task. You must immediately run 'web_search_urls' again using highly specific keywords (e.g., 'site:{target_platform}.com [Movie Title] box office collection ratings') "
            f"and feed the new URLs back into the Playwright tool. Repeat this cycle until the tool successfully returns the rendered page text.\n"
            f"5. SEMANTIC METRIC FILTERING: Once valid page text is returned, extract ONLY these specific keys if present. Ignore all other text:\n"
            f"   - 'movie_title' (Clean text name)\n"
            f"   - 'platform_source' (Set strictly to: '{target_platform}')\n"
            f"   - 'ratings': Ensure absolute precision. (IMDb: numerical rating like 6.7/10. Rotten Tomatoes: Tomatometer/Popcornmeter %. Bollywood Hungama: Star rating /5. BookMyShow/Sacnilk: percentage score).\n"
            f"   - 'reviews_count': Isolate the exact tracking integer (e.g., IMDb review counts like '27', Rotten Tomatoes '14 Reviews', BH '18 User Ratings', BMS '347K+ Votes').\n"
            f"   - 'budget': Look for explicit production metrics in Crores or Dollars. If missing, output null.\n"
            f"   - 'box_office_collections': Isolate lifetime gross, day-wise net totals, or international returns tracking rows. If missing, output null.\n"
            f"   - 'verdict': Look for explicit status classifications (Hit, Flop, Blockbuster). If missing, output null.\n"
            f"6. CONSTRAINED OUTPUT FORMAT: Compile your extracted dictionaries into a single, flat JSON list array string starting with '['. "
            f"You are strictly forbidden from outputting conversational text, code formatting fences, or partial arrays. Ensure all 3 movies are included."
        ),
        expected_output="A clean, raw stringified JSON array starting with '[' containing precisely mapped metric data.",
        context=[task1],
        agent=web_agent
    )
    task3_social = Task(
        description=(
            f"1. Read the specific movie titles generated by Task 1.\n"
            f"2. SOCIAL DISCOVERY LOOP: For EACH movie title, you must generate highly targeted search queries to find promotional material on Zee channels.\n"
            f"   - Example queries: 'site:twitter.com/zeecineawards [Movie Title] poster'\n"
            f"   - Example queries: 'site:instagram.com/zeemusiccompany [Movie Title] song'\n"
            f"   - Example queries: 'site:facebook.com/ZeeTV [Movie Title] [Actor Name]'\n"
            f"3. Gather the top discovered URLs across these platforms and pass them into the 'Extract_And_Run_Playwright_Scrape' tool.\n"
            f"4. SEMANTIC METRIC FILTERING: Read the rendered social media page text. If you hit a login wall and cannot see the post, output nulls. Otherwise, extract ONLY:\n"
            f"   - 'movie_title': The clean text name.\n"
            f"   - 'social_platform': The platform the URL belongs to (Twitter, Instagram, Facebook).\n"
            f"   - 'zee_channel': The specific Zee handle posting the content (e.g., Zee Cine Awards, Zee Music Company).\n"
            f"   - 'content_type': Identify what the post is about (Poster, Song Promo, Actor Highlight).\n"
            f"   - 'engagement': A nested dictionary capturing 'likes', 'comments', and 'shares' (or retweets) strictly as strings/integers (e.g., '14.5K').\n"
            f"5. ZERO-HALLUCINATION POLICY: You are STRICTLY FORBIDDEN from guessing metrics. If the Playwright tool hits a login wall or the metrics are hidden, you MUST set the values to null.\n"
            f"6. CONSTRAINED OUTPUT FORMAT: Compile your extracted dictionaries into a single, flat JSON list array string starting with '['. Do not include markdown code fences or conversational text."
        ),
        expected_output="A pure JSON array starting with '[' containing distinct dictionary objects mapping social engagement for the movies on Zee channels.",
        context=[task1], # Pulls the movie names directly from the first intent task
        agent=social_agent
    )
    task3 = Task(
        description=(
            f"1. Examine the JSON array text payload string generated strictly by Task 2.\n"
            f"2. ANTI-HALLUCINATION PROTOCOL: If the text data matches an empty token '[]', or contains simulated labels "
            f"(like 'Movie 1', 'Sample Title'), STOP IMMEDIATELY. Output exactly: 'Final Answer: Processing halted due to missing profile data.'\n"
            f"3. Scrub out any operational tracking or system metrics rows like 'id' or 'serial' inside the dictionary payloads.\n"
            f"4. Invoke the 'database_dynamic_inserter' tool. Pass the arguments exactly as follows:\n"
            f"   - schema_name: '{target_platform}'\n"
            f"   - source: 'movies_2025'\n"
            f"   - records: The validated JSON array from Task 2."
        ),
        expected_output=f"Operational metrics confirming database insertion into schema '{target_platform}' or an explicit safe circuit-breaker exit statement.",
        context=[task2],
        agent=db_agent
    )

    crew = Crew(
        agents=[web_agent, db_agent, social_agent],
        tasks=[task1, task2, task3_social, task3],
        process=Process.sequential
    )
    
    return crew.kickoff()
    # TASK 2: RELATIONAL INGESTION & SCHEMING
    # task2 = Task(
    #     description=f"""
    #     1. Examine the JSON array text payload string generated strictly by the Task 1 context.
    #     2. ANTI-HALLUCINATION PROTOCOL: Inspect the dataset structure. If the text data matches an empty token '[]', or contains fake simulated labels "
    #     "(such as 'Movie 1', 'Sample Title', 'Director 1'), STOP IMMEDIATELY. Do not open the database layer. Output exactly: 'Final Answer: Processing halted due to missing profile data.'
    #     3. Scrub out any operational tracking or system metrics rows like 'id' or 'serial' inside the dictionary payloads.
    #     4. Target table identifier constraint: Set the target variable schema path to exactly '{target_platform}_2025'.
    #     5. Invoke the 'database_dynamic_inserter' tool passing your clean table name variable and the validated data dictionary records array.
    #     """,
    #     expected_output="Operational metrics confirming database insertion or an explicit safe circuit-breaker exit statement.",
    #     context=[task1],
    #     agent=db_agent
    # )

    # -------------------------------------------------------------------------
    # ENGINE RUNNER
    # -------------------------------------------------------------------------
    # crew = Crew(
    #     agents=[web_agent],
    #     tasks=[task1],
    #     process=Process.sequential
    # )

    # try:
    #     return crew.kickoff()
    # except Exception as e:
    #     return f"System Failure: {str(e)}"