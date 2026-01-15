"""
Main PDF extraction engine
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
    ENABLE_MULTI_PASS_VALIDATION,
    INCLUDE_METADATA,
    CONFIDENCE_THRESHOLD,
    TEMP_DIR,
    POPPLER_PATH
)
from image_preprocessor import preprocessor
from claude_client import get_claude_client
from schemas import BillExtraction, ExtractionResult

logger = logging.getLogger(__name__)


class PDFExtractor:
    """Main class for extracting data from scanned PDF bills"""
    
    def __init__(self):
        """Initialize the PDF extractor"""
        self.claude_client = get_claude_client()
        self.preprocessor = preprocessor
        
    def extract_from_pdf(self, 
                        pdf_path: Union[str, Path],
                        additional_instructions: Optional[str] = None,
                        preprocess: bool = True,
                        page_numbers: Optional[List[int]] = None) -> ExtractionResult:
        """
        Extract bill data from a PDF file
        
        Args:
            pdf_path: Path to the PDF file
            additional_instructions: Optional additional extraction instructions
            preprocess: Whether to apply image preprocessing
            page_numbers: Specific pages to process (None = all pages, 1-indexed)
            
        Returns:
            ExtractionResult object with extracted data
        """
        start_time = time.time()
        pdf_path = Path(pdf_path)
        
        if not pdf_path.exists():
            return ExtractionResult(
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
                return ExtractionResult(
                    success=False,
                    error_message="No images to process"
                )
            
            # Process each page
            all_results = []
            api_calls = 0
            
            for idx, image in enumerate(images):
                page_num = page_numbers[idx] if page_numbers else idx + 1
                logger.info(f"Processing page {page_num}...")
                
                # Preprocess image if enabled
                if preprocess:
                    logger.info("Applying image preprocessing...")
                    processed_image = self.preprocessor.preprocess(image, return_pil=True)
                    
                    # Optionally save preprocessed image for debugging
                    debug_path = TEMP_DIR / f"{pdf_path.stem}_page_{page_num}_preprocessed.png"
                    processed_image.save(debug_path)
                    logger.debug(f"Saved preprocessed image to: {debug_path}")
                else:
                    processed_image = image
                
                # Extract data using Claude
                if ENABLE_MULTI_PASS_VALIDATION:
                    bill_data = self.claude_client.extract_with_validation(
                        processed_image,
                        additional_instructions
                    )
                    api_calls += 2  # Two passes
                else:
                    raw_data = self.claude_client.extract_bill_data(
                        processed_image,
                        additional_instructions
                    )
                    raw_data['model_used'] = self.claude_client.model
                    bill_data = BillExtraction(**raw_data)
                    api_calls += 1
                
                # Check confidence threshold
                if bill_data.confidence_score and bill_data.confidence_score < CONFIDENCE_THRESHOLD:
                    logger.warning(
                        f"Page {page_num} confidence score ({bill_data.confidence_score:.2f}) "
                        f"below threshold ({CONFIDENCE_THRESHOLD})"
                    )
                
                all_results.append(bill_data)
            
            # Combine results if multiple pages
            if len(all_results) == 1:
                final_result = all_results[0]
            else:
                # For multi-page bills, combine the data intelligently
                final_result = self._combine_multi_page_results(all_results)
            
            processing_time = time.time() - start_time
            
            logger.info(f"Extraction completed successfully in {processing_time:.2f} seconds")
            
            return ExtractionResult(
                success=True,
                bill_data=final_result,
                processing_time=processing_time,
                pages_processed=len(images),
                api_calls_made=api_calls
            )
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}", exc_info=True)
            processing_time = time.time() - start_time
            
            return ExtractionResult(
                success=False,
                error_message=str(e),
                processing_time=processing_time
            )
    
    def extract_from_image(self,
                          image_path: Union[str, Path],
                          additional_instructions: Optional[str] = None,
                          preprocess: bool = True) -> ExtractionResult:
        """
        Extract bill data from an image file
        
        Args:
            image_path: Path to the image file
            additional_instructions: Optional additional extraction instructions
            preprocess: Whether to apply image preprocessing
            
        Returns:
            ExtractionResult object with extracted data
        """
        start_time = time.time()
        image_path = Path(image_path)
        
        if not image_path.exists():
            return ExtractionResult(
                success=False,
                error_message=f"Image file not found: {image_path}"
            )
        
        logger.info(f"Starting extraction from image: {image_path}")
        
        try:
            # Load image
            image = Image.open(image_path)
            
            # Preprocess if enabled
            if preprocess:
                logger.info("Applying image preprocessing...")
                processed_image = self.preprocessor.preprocess(image, return_pil=True)
            else:
                processed_image = image
            
            # Extract data
            api_calls = 0
            if ENABLE_MULTI_PASS_VALIDATION:
                bill_data = self.claude_client.extract_with_validation(
                    processed_image,
                    additional_instructions
                )
                api_calls = 2
            else:
                raw_data = self.claude_client.extract_bill_data(
                    processed_image,
                    additional_instructions
                )
                raw_data['model_used'] = self.claude_client.model
                bill_data = BillExtraction(**raw_data)
                api_calls = 1
            
            processing_time = time.time() - start_time
            
            logger.info(f"Extraction completed successfully in {processing_time:.2f} seconds")
            
            return ExtractionResult(
                success=True,
                bill_data=bill_data,
                processing_time=processing_time,
                pages_processed=1,
                api_calls_made=api_calls
            )
            
        except Exception as e:
            logger.error(f"Extraction failed: {e}", exc_info=True)
            processing_time = time.time() - start_time
            
            return ExtractionResult(
                success=False,
                error_message=str(e),
                processing_time=processing_time
            )
    
    def _combine_multi_page_results(self, results: List[BillExtraction]) -> BillExtraction:
        """
        Combine results from multiple pages intelligently
        
        Args:
            results: List of BillExtraction objects from each page
            
        Returns:
            Combined BillExtraction object
        """
        logger.info(f"Combining {len(results)} page results...")
        
        # Use the first page as base
        combined = results[0]
        
        # Combine line items from all pages
        all_items = []
        for result in results:
            if result.items:
                all_items.extend(result.items)
        
        combined.items = all_items
        
        # Use the last page's totals (usually the final page has the grand total)
        last_page = results[-1]
        combined.subtotal = last_page.subtotal
        combined.tax_amount = last_page.tax_amount
        combined.total_amount = last_page.total_amount
        
        # Average the confidence scores
        confidence_scores = [r.confidence_score for r in results if r.confidence_score]
        if confidence_scores:
            combined.confidence_score = sum(confidence_scores) / len(confidence_scores)
        
        logger.info(f"Combined results: {len(all_items)} total items")
        
        return combined
    
    def save_result(self, 
                   result: ExtractionResult,
                   output_path: Union[str, Path],
                   pretty: bool = True) -> None:
        """
        Save extraction result to JSON file
        
        Args:
            result: ExtractionResult object
            output_path: Path to save the JSON file
            pretty: Whether to format JSON with indentation
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Convert to dict
        result_dict = result.model_dump(exclude_none=True)
        
        # Save to file
        with open(output_path, 'w', encoding='utf-8') as f:
            if pretty:
                json.dump(result_dict, f, indent=2, ensure_ascii=False)
            else:
                json.dump(result_dict, f, ensure_ascii=False)
        
        logger.info(f"Saved extraction result to: {output_path}")


# Create global extractor instance
def get_extractor() -> PDFExtractor:
    """Get or create PDFExtractor instance"""
    return PDFExtractor()
