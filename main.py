"""
Simple FastAPI application for PDF Bill Extraction
"""
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import shutil
from pathlib import Path
import logging
import uuid
import os

from simple_pdf_extractor import get_simple_extractor
from dynamic_schemas import DynamicExtractionResult

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="PDF Bill Extraction API",
    description="Extract structured data from scanned PDF bills",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Upload directory
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "PDF Bill Extraction API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy"}


@app.post("/api/extract")
async def extract_bill(file: UploadFile = File(...)):
    """
    Extract structured data from a PDF or image bill
    
    Args:
        file: Uploaded PDF or image file
        
    Returns:
        Extracted bill data as JSON
    """
    try:
        # Validate file type
        allowed_extensions = {'.pdf', '.png', '.jpg', '.jpeg'}
        file_ext = Path(file.filename).suffix.lower()
        
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        # Generate unique filename
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        file_path = UPLOAD_DIR / unique_filename
        
        # Save uploaded file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        logger.info(f"Processing file: {file.filename}")
        
        # Extract data using simple single-pass extraction
        extractor = get_simple_extractor()
        
        if file_ext == '.pdf':
            result = extractor.extract_from_pdf(file_path, preprocess=True)
        else:
            result = extractor.extract_from_image(file_path, preprocess=True)
        
        # Clean up uploaded file
        try:
            os.remove(file_path)
        except Exception as e:
            logger.warning(f"Could not delete temporary file: {e}")
        
        # Return result
        if result.success:
            response_data = {
                "success": True,
                "data": result.data.model_dump(mode='json', exclude_none=True) if result.data else None,
                "metadata": {
                    "processing_time": result.processing_time,
                    "pages_processed": result.pages_processed,
                    "api_calls_made": result.api_calls_made
                }
            }
            return JSONResponse(content=response_data)
        else:
            raise HTTPException(
                status_code=500,
                detail=f"Extraction failed: {result.error_message}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
