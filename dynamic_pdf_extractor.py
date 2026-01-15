"""
Dynamic PDF extraction engine
"""
import logging
from pathlib import Path
from typing import Union, List, Optional
from pdf2image import convert_from_path
from PIL import Image
import time
import json

from config import (
    IMAGE_DPI,
    IMAGE_FORMAT,
    TEMP_DIR,
    POPPLER_PATH
)
from image_preprocessor import preprocessor
from claude_client import get_claude_client
from field_identifier import FieldIdentifier
from dynamic_schemas import DynamicExtraction, DynamicExtractionResult

logger = logging.getLogger(__name__)


class DynamicPDFExtractor:
    """PDF extractor with dynamic field identification"""
    
    def __init__(self):
        """Initialize the dynamic PDF extractor"""
        self.claude_client = get_claude_client()
        self.field_identifier = FieldIdentifier(self.claude_client)
        self.preprocessor = preprocessor
        
    def extract_from_pdf(self, 
                        pdf_path: Union[str, Path],
                        preprocess: bool = True,
                        page_numbers: Optional[List[int]] = None) -> DynamicExtractionResult:
        """
        Extract data from PDF using dynamic field identification
        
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
        
        logger.info(f"Starting dynamic extraction from: {pdf_path}")
        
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
            
            # Use first page for field identification
            first_image = images[0]
            
            # Preprocess if enabled
            if preprocess:
                logger.info("Preprocessing first page for field identification...")
                first_image = self.preprocessor.preprocess(first_image, return_pil=True)
            
            # PASS 1: Identify fields
            logger.info("PASS 1: Identifying available fields...")
            field_result = self.field_identifier.identify_fields(first_image)
            
            if not field_result.fields:
                logger.warning("No fields identified in the document")
                return DynamicExtractionResult(
                    success=False,
                    error_message="No fields could be identified in the document",
                    processing_time=time.time() - start_time
                )
            
            logger.info(f"Identified {len(field_result.fields)} fields")
            for field in field_result.fields:
                logger.debug(f"  - {field.name} ({field.type})")
            
            # Convert fields to dict format for Claude
            fields_for_extraction = [
                {
                    "name": f.name,
                    "type": f.type,
                    "description": f.description,
                    "is_array": f.is_array
                }
                for f in field_result.fields
            ]
            
            # PASS 2: Extract data using identified fields
            logger.info("PASS 2: Extracting data for identified fields...")
            
            # Process all pages
            all_extracted_data = {}
            api_calls = 1  # Field identification counts as 1
            
            for idx, image in enumerate(images):
                page_num = page_numbers[idx] if page_numbers else idx + 1
                logger.info(f"Extracting data from page {page_num}...")
                
                # Preprocess image if enabled
                if preprocess:
                    processed_image = self.preprocessor.preprocess(image, return_pil=True)
                else:
                    processed_image = image
                
                # Extract data
                page_data = self.claude_client.extract_dynamic_data(
                    processed_image,
                    fields_for_extraction,
                    field_result.document_type
                )
                api_calls += 1
                
                # Merge data from multiple pages
                if idx == 0:
                    all_extracted_data = page_data
                else:
                    # Merge data intelligently
                    all_extracted_data = self._merge_page_data(all_extracted_data, page_data)
            
            # Get confidence score
            confidence = all_extracted_data.pop('confidence_score', field_result.confidence)
            
            # Create result
            dynamic_extraction = DynamicExtraction(
                extracted_data=all_extracted_data,
                field_definitions=field_result.fields,
                confidence_score=confidence,
                model_used=self.claude_client.model
            )
            
            processing_time = time.time() - start_time
            
            logger.info(f"Dynamic extraction completed successfully in {processing_time:.2f} seconds")
            
            return DynamicExtractionResult(
                success=True,
                data=dynamic_extraction,
                processing_time=processing_time,
                pages_processed=len(images),
                api_calls_made=api_calls
            )
            
        except Exception as e:
            logger.error(f"Dynamic extraction failed: {e}", exc_info=True)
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
        Extract data from an image using dynamic field identification
        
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
        
        logger.info(f"Starting dynamic extraction from image: {image_path}")
        
        try:
            # Load image
            image = Image.open(image_path)
            
            # Preprocess if enabled
            if preprocess:
                logger.info("Preprocessing image...")
                image = self.preprocessor.preprocess(image, return_pil=True)
            
            # PASS 1: Identify fields
            logger.info("PASS 1: Identifying available fields...")
            field_result = self.field_identifier.identify_fields(image)
            
            if not field_result.fields:
                logger.warning("No fields identified in the document")
                return DynamicExtractionResult(
                    success=False,
                    error_message="No fields could be identified in the document",
                    processing_time=time.time() - start_time
                )
            
            logger.info(f"Identified {len(field_result.fields)} fields")
            
            # Convert fields for extraction
            fields_for_extraction = [
                {
                    "name": f.name,
                    "type": f.type,
                    "description": f.description,
                    "is_array": f.is_array
                }
                for f in field_result.fields
            ]
            
            # PASS 2: Extract data
            logger.info("PASS 2: Extracting data for identified fields...")
            extracted_data = self.claude_client.extract_dynamic_data(
                image,
                fields_for_extraction,
                field_result.document_type
            )
            
            # Get confidence score
            confidence = extracted_data.pop('confidence_score', field_result.confidence)
            
            # Create result
            dynamic_extraction = DynamicExtraction(
                extracted_data=extracted_data,
                field_definitions=field_result.fields,
                confidence_score=confidence,
                model_used=self.claude_client.model
            )
            
            processing_time = time.time() - start_time
            
            logger.info(f"Dynamic extraction completed successfully in {processing_time:.2f} seconds")
            
            return DynamicExtractionResult(
                success=True,
                data=dynamic_extraction,
                processing_time=processing_time,
                pages_processed=1,
                api_calls_made=2  # Field identification + data extraction
            )
            
        except Exception as e:
            logger.error(f"Dynamic extraction failed: {e}", exc_info=True)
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
def get_dynamic_extractor() -> DynamicPDFExtractor:
    """Get or create DynamicPDFExtractor instance"""
    return DynamicPDFExtractor()
