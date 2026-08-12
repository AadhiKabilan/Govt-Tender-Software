import asyncio
import json
from src.modules.scrapers.gem import GemScraper

async def test_gem_scraper():
    print("Testing GeM direct API scraper...")
    scraper = GemScraper()
    total_pages = await scraper.get_total_pages("wheelchair")
    print(f"Total pages for 'wheelchair': {total_pages}")
    
    tenders = await scraper.scrape_page(1, "wheelchair")
    print(f"Scraped {len(tenders)} tenders on page 1.")
    if tenders:
        print("\n--- First Scraped Tender ---")
        print(json.dumps(tenders[0].to_dict(), indent=2))

    print("\nTesting run_scraper service and DB persistence...")
    from src.core.database import SessionLocal
    from src.modules.scrapers.service import run_scraper
    db = SessionLocal()
    try:
        res = run_scraper(db, portal_key="gem", keyword="wheelchair", max_pages=1, trigger="manual")
        print(f"run_scraper status: {res.get('status')}")
        print(f"total_found: {res.get('total_found')}, total_new: {res.get('total_new')}")
        returned_tenders = res.get("tenders", [])
        print(f"Returned tenders count in result: {len(returned_tenders)}")
        if returned_tenders:
            print("First returned tender bid_number:", returned_tenders[0].get("bid_number"))
            print("First returned tender ministry:", returned_tenders[0].get("ministry"))
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(test_gem_scraper())
