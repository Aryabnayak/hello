from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from backend.agents import run_extraction_crew

app = FastAPI(title="UMSA Agentic Extraction API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class QueryRequest(BaseModel):
    query: str

results_store = {}

def process_background_query(job_id: str, query: str):
    try:
        result = run_extraction_crew(query)
        results_store[job_id] = {"status": "COMPLETED", "data": result}
    except Exception as e:
        results_store[job_id] = {"status": "FAILED", "error": str(e)}

@app.post("/v1/scrape")
async def start_scrape(req: QueryRequest, background_tasks: BackgroundTasks):
    job_id = f"job_{len(results_store) + 1}"
    results_store[job_id] = {"status": "PIPELINES_RUNNING"}
    background_tasks.add_task(process_background_query, job_id, req.query)
    return {"job_id": job_id, "status": "Task Initialized"}

@app.get("/v1/requests/{job_id}")
async def get_results(job_id: str):
    return results_store.get(job_id, {"status": "NOT_FOUND"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)