"""
Simplified single-pass PDF extraction engine
"""
import logging
from pathlib import Path
from typing import Union, List, Optional, Dict, Any
from pdf2image import convert_from_path
from PIL import Image
import time

from config import (
    IMAGE_DPI,
    IMAGE_FORMAT,
    TEMP_DIR,
    POPPLER_PATH
)
from image_preprocessor import preprocessor
from claude_client import get_claude_client
from dynamic_schemas import DynamicExtraction, DynamicExtractionResult

logger = logging.getLogger(__name__)


class SimplePDFExtractor:
    """Simple PDF extractor with single-pass dynamic extraction"""
    
    def __init__(self):
        """Initialize the PDF extractor"""
        self.claude_client = get_claude_client()
        self.preprocessor = preprocessor
        
    def extract_from_pdf(self, 
                        pdf_path: Union[str, Path],
                        preprocess: bool = True,
                        page_numbers: Optional[List[int]] = None) -> DynamicExtractionResult:
        """
        Extract data from PDF using single-pass dynamic extraction
        
        Args:
            pdf_path: Path to the PDF file
            preprocess: Whether to apply image preprocessing
            page_numbers: Specific pages to process (None = all pages)
            
        Returns:
            DynamicExtractionResult with extracted data
        """
        start_time = time.time()
        pdf_path = Path(pdf_path)
        
        if not pdf_path.exists():
            return DynamicExtractionResult(
                success=False,
                error_message=f"PDF file not found: {pdf_path}"
            )
        
        logger.info(f"Starting extraction from: {pdf_path}")
        
        try:
            # Convert PDF to images
            logger.info(f"Converting PDF to images (DPI: {IMAGE_DPI})...")
            images = convert_from_path(
                str(pdf_path),
                dpi=IMAGE_DPI,
                fmt=IMAGE_FORMAT.lower(),
                poppler_path=POPPLER_PATH
            )
            
            logger.info(f"Converted {len(images)} pages to images")
            
            # Filter pages if specified
            if page_numbers:
                images = [images[i-1] for i in page_numbers if 0 < i <= len(images)]
                logger.info(f"Processing {len(images)} specified pages")
            
            if not images:
                return DynamicExtractionResult(
                    success=False,
                    error_message="No images to process"
                )
            
            # Process all pages and merge results
            all_extracted_data = {}
            api_calls = 0
            
            for idx, image in enumerate(images):
                page_num = page_numbers[idx] if page_numbers else idx + 1
                logger.info(f"Processing page {page_num}...")
                
                # Preprocess image if enabled
                if preprocess:
                    logger.info("Preprocessing image with enhanced settings...")
                    processed_image = self.preprocessor.preprocess(image, return_pil=True)
                else:
                    processed_image = image
                
                # Extract invoice data using targeted schema with dual-pass validation (3 API calls)
                logger.info("Extracting invoice data using targeted schema for maximum accuracy...")
                page_data = self.claude_client.extract_targeted_invoice_data(processed_image)
                api_calls += 3  # 2 extractions + 1 validation
                
                # Merge data from multiple pages
                if idx == 0:
                    all_extracted_data = page_data
                else:
                    all_extracted_data = self._merge_page_data(all_extracted_data, page_data)
            
            # Extract metadata from result
            confidence = all_extracted_data.pop('confidence_score', 0.9)
            
            # Create result - no field definitions needed, data is self-describing
            dynamic_extraction = DynamicExtraction(
                extracted_data=all_extracted_data,
                field_definitions=[],  # Empty since we extract everything in one go
                confidence_score=confidence,
                model_used=self.claude_client.model
            )
            
            processing_time = time.time() - start_time
            
            logger.info(f"Extraction completed successfully in {processing_time:.2f} seconds")
            
            return DynamicExtractionResult(
                success=True,
                data=dynamic_extraction,
                processing_time=processing_time,
                pages_processed=len(images),
                api_calls_made=api_calls
            )
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}", exc_info=True)
            processing_time = time.time() - start_time
            
            return DynamicExtractionResult(
                success=False,
                error_message=str(e),
                processing_time=processing_time
            )
    
    def extract_from_image(self,
                          image_path: Union[str, Path],
                          preprocess: bool = True) -> DynamicExtractionResult:
        """
        Extract data from an image using single-pass extraction
        
        Args:
            image_path: Path to the image file
            preprocess: Whether to apply image preprocessing
            
        Returns:
            DynamicExtractionResult with extracted data
        """
        start_time = time.time()
        image_path = Path(image_path)
        
        if not image_path.exists():
            return DynamicExtractionResult(
                success=False,
                error_message=f"Image file not found: {image_path}"
            )
        
        logger.info(f"Starting extraction from image: {image_path}")
        
        try:
            # Load image
            image = Image.open(image_path)
            
            # Preprocess if enabled
            if preprocess:
                logger.info("Preprocessing image with enhanced settings...")
                image = self.preprocessor.preprocess(image, return_pil=True)
            
            # Extract invoice data using targeted schema with dual-pass validation
            logger.info("Extracting invoice data using targeted schema for maximum accuracy...")
            extracted_data = self.claude_client.extract_targeted_invoice_data(image)
            
            # Extract metadata
            confidence = extracted_data.pop('confidence_score', 0.9)
            
            # Create result
            dynamic_extraction = DynamicExtraction(
                extracted_data=extracted_data,
                field_definitions=[],
                confidence_score=confidence,
                model_used=self.claude_client.model
            )
            
            processing_time = time.time() - start_time
            
            logger.info(f"Extraction completed successfully in {processing_time:.2f} seconds")
            
            return DynamicExtractionResult(
                success=True,
                data=dynamic_extraction,
                processing_time=processing_time,
                pages_processed=1,
                api_calls_made=3  # Dual-pass validation: 2 extractions + 1 validation
            )
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}", exc_info=True)
            processing_time = time.time() - start_time
            
            return DynamicExtractionResult(
                success=False,
                error_message=str(e),
                processing_time=processing_time
            )
    
    def _merge_page_data(self, data1: dict, data2: dict) -> dict:
        """
        Intelligently merge data from two pages
        
        Args:
            data1: Data from first page
            data2: Data from second page
            
        Returns:
            Merged data dictionary
        """
        merged = data1.copy()
        
        for key, value in data2.items():
            if key not in merged:
                merged[key] = value
            elif isinstance(value, list) and isinstance(merged[key], list):
                # Merge arrays (like line items)
                merged[key].extend(value)
            elif value is not None and merged[key] is None:
                # Use non-null value
                merged[key] = value
            # For other cases, keep data1 value (first page usually has header info)
        
        return merged


# Create global extractor instance
def get_simple_extractor() -> SimplePDFExtractor:
    """Get or create SimplePDFExtractor instance"""
    return SimplePDFExtractor()
