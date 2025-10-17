"""
FastAPI server for microbiome analysis.

Provides REST endpoints for:
- Submitting samples for analysis
- Retrieving analysis results
- Health checks
"""

import json
import logging
import uuid
from typing import Optional, Dict
from datetime import datetime
from pathlib import Path
import tempfile

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File
from pydantic import BaseModel, Field
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from analysis.interpreter import MicrobiomeInterpreter

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Microbiome Analysis API",
    description="Clinical interpretation engine for microbiome abundance data",
    version="0.1.0"
)

# In-memory job storage (in production, use database)
JOBS = {}
RESULTS = {}


class AbundanceData(BaseModel):
    """Abundance data structure for API."""
    taxa: list = Field(..., description="List of taxon names")
    samples: dict = Field(..., description="Dict of sample name -> abundance vector")


class AnalysisRequest(BaseModel):
    """Request body for analysis endpoint."""
    abundance_data: AbundanceData
    metadata: Optional[Dict] = Field(default=None, description="Optional sample metadata")


class AnalysisResponse(BaseModel):
    """Response from analysis endpoint."""
    job_id: str
    status: str
    message: str


class ResultsResponse(BaseModel):
    """Response containing analysis results."""
    job_id: str
    status: str
    results: Optional[Dict] = None
    error: Optional[str] = None


def process_analysis(job_id: str, abundance_data: Dict, metadata: Optional[Dict] = None):
    """
    Background task to process microbiome analysis.
    
    Args:
        job_id: Unique job identifier
        abundance_data: Dictionary with taxa and samples
        metadata: Optional metadata
    """
    try:
        logger.info(f"Starting analysis for job {job_id}")
        JOBS[job_id]["status"] = "processing"
        
        # Convert to DataFrame
        taxa = abundance_data["taxa"]
        samples = abundance_data["samples"]
        
        # Create DataFrame with taxa as rows, samples as columns
        df_data = {}
        for taxon in taxa:
            df_data[taxon] = []
            for sample_name in samples.keys():
                if isinstance(samples[sample_name], dict):
                    df_data[taxon].append(samples[sample_name].get(taxon, 0.0))
                else:
                    df_data[taxon].append(0.0)
        
        df = pd.DataFrame(df_data, index=taxa).T
        
        # Run analysis
        interpreter = MicrobiomeInterpreter(df, metadata=metadata)
        
        # Generate reports for all samples
        all_results = {}
        for sample in df.columns:
            all_results[sample] = interpreter.generate_clinical_report(sample)
        
        RESULTS[job_id] = {
            "status": "completed",
            "results": all_results,
            "completed_at": datetime.now().isoformat()
        }
        JOBS[job_id]["status"] = "completed"
        
        logger.info(f"Completed analysis for job {job_id}")
        
    except Exception as e:
        logger.error(f"Error processing job {job_id}: {str(e)}")
        RESULTS[job_id] = {
            "status": "failed",
            "error": str(e),
            "failed_at": datetime.now().isoformat()
        }
        JOBS[job_id]["status"] = "failed"


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/analyze", response_model=AnalysisResponse, tags=["Analysis"])
async def submit_analysis(request: AnalysisRequest, background_tasks: BackgroundTasks):
    """
    Submit microbiome data for analysis.
    
    Returns a job ID that can be used to retrieve results.
    """
    try:
        job_id = str(uuid.uuid4())
        
        JOBS[job_id] = {
            "status": "queued",
            "submitted_at": datetime.now().isoformat()
        }
        
        # Submit background task
        background_tasks.add_task(
            process_analysis,
            job_id,
            request.abundance_data.dict(),
            request.metadata
        )
        
        logger.info(f"Submitted analysis job {job_id}")
        
        return AnalysisResponse(
            job_id=job_id,
            status="queued",
            message=f"Analysis job {job_id} submitted. Use /results/{job_id} to check status."
        )
        
    except Exception as e:
        logger.error(f"Error submitting analysis: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/results/{job_id}", response_model=ResultsResponse, tags=["Analysis"])
async def get_results(job_id: str):
    """
    Retrieve analysis results for a submitted job.
    
    Returns the job status and results if completed.
    """
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    
    job_status = JOBS[job_id]["status"]
    
    if job_id in RESULTS:
        result_data = RESULTS[job_id]
        return ResultsResponse(
            job_id=job_id,
            status=result_data["status"],
            results=result_data.get("results"),
            error=result_data.get("error")
        )
    else:
        return ResultsResponse(
            job_id=job_id,
            status=job_status
        )


@app.get("/jobs", tags=["Analysis"])
async def list_jobs():
    """List all submitted jobs and their statuses."""
    return {
        "jobs": {
            job_id: {
                "status": info["status"],
                "submitted_at": info["submitted_at"]
            }
            for job_id, info in JOBS.items()
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
