import os
import json
import uvicorn
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from crawler import LinkedInTrendCrawler

app = FastAPI(title="LinkedIn L&D Trend Crawler & Analyzer")

# Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
REPORTS_FILE = os.path.join(BASE_DIR, "past_reports.json")

# Ensure static directory exists
os.makedirs(STATIC_DIR, exist_ok=True)

# Initialize crawler
crawler = LinkedInTrendCrawler()

class CrawlRequest(BaseModel):
    disciplines: List[str]
    industries: List[str]
    dataSource: str  # "rss", "playwright_headed", "playwright_headless", "mock"
    simulationMode: bool = False

class CookieSaveRequest(BaseModel):
    cookiesJson: str

@app.post("/api/run-cycle")
async def run_cycle(req: CrawlRequest):
    try:
        # 1. Determine run mode
        if req.simulationMode or req.dataSource == "mock":
            # Simulation (Fast) mode
            import time
            logs = []
            logs.append(f"[INFO] Initializing Fast Simulation Mode...")
            logs.append(f"[INFO] Target Tags: Discipline={req.disciplines}, Industry={req.industries}")
            time.sleep(0.5)
            logs.append(f"[INFO] Fetching curated high-quality index of L&D trends...")
            time.sleep(0.5)
            logs.append(f"[INFO] Running professional trend analysis and clustering...")
            time.sleep(0.3)
            
            posts = crawler.get_mock_data(req.disciplines, req.industries, count=12)
            analysis = crawler._analyze_data(posts, req.disciplines, req.industries)
            logs.append(f"[SUCCESS] Analysis completed successfully. Found {len(posts)} trending references.")
            
            result = {
                "logs": logs,
                "posts": posts,
                "analysis": analysis
            }
        elif req.dataSource == "rss":
            # Real-time RSS Mode
            result = await run_in_threadpool(crawler.run_rss_crawl, req.disciplines, req.industries)
        else:
            # Playwright Mode (headed or headless)
            headed = (req.dataSource == "playwright_headed")
            result = await run_in_threadpool(
                crawler.run_playwright_crawl,
                req.disciplines,
                req.industries,
                headed
            )

        # 2. Save report to past reports history
        save_report(req.disciplines, req.industries, req.dataSource, result)
        
        return JSONResponse(content=result)
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/past-reports")
async def get_past_reports():
    if not os.path.exists(REPORTS_FILE):
        return JSONResponse(content=[])
    try:
        with open(REPORTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return JSONResponse(content=data)
    except Exception:
        return JSONResponse(content=[])

@app.post("/api/save-cookies")
async def save_cookies(req: CookieSaveRequest):
    try:
        parsed_cookies = json.loads(req.cookiesJson)
        with open(crawler.cookies_path, "w", encoding="utf-8") as f:
            json.dump(parsed_cookies, f, indent=2)
        return {"status": "success", "message": "Cookies saved successfully!"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON cookies: {str(e)}")

# Helper to save reports
def save_report(disciplines, industries, source, result):
    from datetime import datetime
    report_entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "disciplines": disciplines,
        "industries": industries,
        "source": source,
        "total_analyzed": result["analysis"]["total_analyzed"],
        "ax_dx_ratio": result["analysis"]["ax_dx_ratio"],
        "external_edu_ratio": result["analysis"]["external_edu_ratio"],
        "top_skills": result["analysis"]["top_skills"],
        "strategic_insights": result["analysis"]["strategic_insights"]
    }
    
    reports = []
    if os.path.exists(REPORTS_FILE):
        try:
            with open(REPORTS_FILE, "r", encoding="utf-8") as f:
                reports = json.load(f)
        except Exception:
            reports = []
            
    reports.insert(0, report_entry)  # Add new report to front
    reports = reports[:20]  # Limit to top 20
    
    with open(REPORTS_FILE, "w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2, ensure_ascii=False)

# Mount static files
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
