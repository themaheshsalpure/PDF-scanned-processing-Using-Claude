"""
Claude API client for vision-based bill extraction
"""
import anthropic
import base64
import json
import time
import logging
from typing import Dict, Any, Optional, List
from pathlib import Path
from PIL import Image
import io

from config import (
    ANTHROPIC_API_KEY,
    CLAUDE_MODEL,
    CLAUDE_MAX_TOKENS,
    CLAUDE_TEMPERATURE,
    MAX_RETRIES,
    RETRY_DELAY,
    RETRY_BACKOFF_FACTOR,
    INVOICE_EXTRACTION_SCHEMA,
    INVOICE_FIELD_DESCRIPTIONS
)
from schemas import BillExtraction, BILL_EXTRACTION_SCHEMA

logger = logging.getLogger(__name__)


class ClaudeVisionClient:
    """Client for interacting with Claude API for vision-based extraction"""
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Claude client
        
        Args:
            api_key: Anthropic API key (uses config if not provided)
        """
        self.api_key = api_key or ANTHROPIC_API_KEY
        
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY must be set in environment or config")
        
        self.client = anthropic.Anthropic(api_key=self.api_key)
        self.model = CLAUDE_MODEL
        
        logger.info(f"Initialized Claude client with model: {self.model}")
    
    def encode_image(self, image: Image.Image, format: str = "PNG") -> str:
        """
        Encode PIL Image to base64 string
        
        Args:
            image: PIL Image object
            format: Image format (PNG, JPEG)
            
        Returns:
            Base64 encoded string
        """
        buffer = io.BytesIO()
        image.save(buffer, format=format)
        buffer.seek(0)
        return base64.b64encode(buffer.read()).decode('utf-8')
    
    def extract_bill_data(self, 
                         image: Image.Image,
                         additional_instructions: Optional[str] = None) -> Dict[str, Any]:
        """
        Extract bill data from image using Claude Vision
        
        Args:
            image: PIL Image of the bill
            additional_instructions: Optional additional extraction instructions
            
        Returns:
            Dictionary containing extracted bill data
        """
        # Encode image
        image_data = self.encode_image(image)
        
        # Prepare the prompt
        prompt = self._build_extraction_prompt(additional_instructions)
        
        # Make API call with retries
        for attempt in range(MAX_RETRIES):
            try:
                logger.info(f"Calling Claude API (attempt {attempt + 1}/{MAX_RETRIES})...")
                
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=CLAUDE_MAX_TOKENS,
                    temperature=CLAUDE_TEMPERATURE,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {
                                        "type": "base64",
                                        "media_type": "image/png",
                                        "data": image_data
                                    }
                                },
                                {
                                    "type": "text",
                                    "text": prompt
                                }
                            ]
                        }
                    ]
                )
                
                # Extract text response
                result_text = response.content[0].text
                
                logger.info("Successfully received response from Claude")
                logger.debug(f"Response: {result_text[:200]}...")
                
                # Parse JSON response
                try:
                    result_data = json.loads(result_text)
                    return result_data
                except json.JSONDecodeError:
                    # Try to extract JSON from markdown code blocks
                    result_data = self._extract_json_from_text(result_text)
                    if result_data:
                        return result_data
                    else:
                        logger.error("Failed to parse JSON from response")
                        raise ValueError("Invalid JSON response from Claude")
                
            except anthropic.APIError as e:
                logger.error(f"Claude API error (attempt {attempt + 1}): {e}")
                
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY * (RETRY_BACKOFF_FACTOR ** attempt)
                    logger.info(f"Retrying in {delay} seconds...")
                    time.sleep(delay)
                else:
                    raise
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                raise
        
        raise RuntimeError("Failed to extract bill data after maximum retries")
    
    def call_claude_api(self, 
                       image: Image.Image,
                       prompt: str,
                       use_json_mode: bool = True) -> str:
        """
        Generic method to call Claude API with an image and prompt
        
        Args:
            image: PIL Image to analyze
            prompt: Text prompt for Claude
            use_json_mode: Whether to expect JSON response
            
        Returns:
            Text response from Claude
        """
        image_data = self.encode_image(image)
        
        for attempt in range(MAX_RETRIES):
            try:
                logger.info(f"Calling Claude API (attempt {attempt + 1}/{MAX_RETRIES})...")
                
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=CLAUDE_MAX_TOKENS,
                    temperature=CLAUDE_TEMPERATURE,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {
                                        "type": "base64",
                                        "media_type": "image/png",
                                        "data": image_data
                                    }
                                },
                                {
                                    "type": "text",
                                    "text": prompt
                                }
                            ]
                        }
                    ]
                )
                
                result_text = response.content[0].text
                logger.info("Successfully received response from Claude")
                
                return result_text
                
            except anthropic.APIError as e:
                logger.error(f"Claude API error (attempt {attempt + 1}): {e}")
                
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_DELAY * (RETRY_BACKOFF_FACTOR ** attempt)
                    logger.info(f"Retrying in {delay} seconds...")
                    time.sleep(delay)
                else:
                    raise
            except Exception as e:
                logger.error(f"Unexpected error: {e}")
                raise
        
        raise RuntimeError("Failed to call Claude API after maximum retries")
    
    def extract_dynamic_data(self,
                            image: Image.Image,
                            fields: List[Dict[str, Any]],
                            document_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Extract data based on dynamically identified fields
        
        Args:
            image: PIL Image of the document
            fields: List of field definitions to extract
            document_type: Optional document type for context
            
        Returns:
            Dictionary containing extracted data for specified fields
        """
        prompt = self._build_dynamic_extraction_prompt(fields, document_type)
        
        response_text = self.call_claude_api(image, prompt, use_json_mode=True)
        
        # Parse JSON response
        try:
            result_data = json.loads(response_text)
            return result_data
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            result_data = self._extract_json_from_text(response_text)
            if result_data:
                return result_data
            else:
                logger.error("Failed to parse JSON from response")
                raise ValueError("Invalid JSON response from Claude")
    
    def _build_dynamic_extraction_prompt(self, 
                                        fields: List[Dict[str, Any]],
                                        document_type: Optional[str] = None) -> str:
        """Build extraction prompt based on dynamic fields"""
        
        # Build field list
        field_descriptions = []
        for field in fields:
            field_name = field.get('name', 'unknown')
            field_type = field.get('type', 'string')
            field_desc = field.get('description', '')
            is_array = field.get('is_array', False)
            
            type_hint = f"({field_type})"
            if is_array:
                type_hint = f"(array of {field_type})"
            
            field_descriptions.append(f"  - **{field_name}** {type_hint}: {field_desc}")
        
        fields_text = "\n".join(field_descriptions)
        
        doc_type_text = f"This is a **{document_type}** document." if document_type else "Analyze this document."
        
        prompt = f"""You are an expert at extracting structured data from documents.

{doc_type_text}

Extract the following fields from this document image:

{fields_text}

**INSTRUCTIONS:**
1. Extract ONLY the fields listed above
2. Be precise and accurate with the data
3. For numeric fields, remove currency symbols and return just the number
4. For date fields, return dates as strings in their original format
5. For array fields (like line items), extract all instances
6. If a field is not visible or not applicable, use null
7. Provide a confidence_score (0.0 to 1.0) for your extraction accuracy
    
**OUTPUT FORMAT:**
Return ONLY a valid JSON object with the extracted field values. Do not include explanatory text.

Example structure:
```json
{{
  "field_name_1": "value",
  "field_name_2": 123.45,
  "field_name_3": ["item1", "item2"],
  "confidence_score": 0.95
}}
```

Now extract the data:"""
        
        return prompt
    
    
    def extract_all_data(self, image: Image.Image) -> Dict[str, Any]:
        """
        Extract ALL data from document in a single pass (fields AND values)
        
        Args:
            image: PIL Image of the document
            
        Returns:
            Dictionary with all extracted data
        """
        prompt = """You are an expert at extracting structured data from documents.

Analyze this document image and extract ALL information into a clean JSON format.

**CRITICAL INSTRUCTIONS FOR MAXIMUM ACCURACY:**
1. Carefully identify ALL field names/labels in the document - don't miss any
2. Extract the corresponding values with extreme precision
3. Double-check all numbers, dates, and amounts for accuracy
4. For tables or repeating items (like line items), extract ALL rows
5. Group related information logically
6. Use clear, descriptive field names exactly as they appear in the document
7. Convert numbers to actual number types (not strings) - be precise
8. Keep dates as strings in their original format
9. Include a confidence_score (0.0 to 1.0) for your extraction accuracy

**QUALITY REQUIREMENTS:**
- Read text carefully, character by character
- Verify calculations if totals are shown
- Cross-check related fields for consistency
- If a field is unclear, mark it but don't skip it

**OUTPUT FORMAT:**
Return ONLY a valid JSON object. Do NOT include any explanatory text outside the JSON.
The structure should match the document's layout and content.

Extract ALL visible information with maximum accuracy. Be thorough and precise.
Return the JSON now:"""
        
        response_text = self.call_claude_api(image, prompt, use_json_mode=True)
        
        # Parse JSON response
        try:
            result_data = json.loads(response_text)
            return result_data
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            result_data = self._extract_json_from_text(response_text)
            if result_data:
                return result_data
            else:
                logger.error("Failed to parse JSON from response")
                logger.error(f"Response was: {response_text[:500]}")
                raise ValueError("Invalid JSON response from Claude")
    
    def extract_with_dual_pass_validation(self, image: Image.Image) -> Dict[str, Any]:
        """
        Extract data with two-pass extraction and AI validation for maximum accuracy
        
        Args:
            image: PIL Image of the document
            
        Returns:
            Validated dictionary with all extracted data
        """
        logger.info("Starting dual-pass extraction with AI validation...")
        
        # First pass: Initial extraction
        logger.info("Pass 1: Initial extraction...")
        first_pass = self.extract_all_data(image)
        
        # Second pass: Independent extraction
        logger.info("Pass 2: Independent extraction...")
        second_pass = self.extract_all_data(image)
        
        # Third pass: AI validation and correction
        logger.info("Pass 3: AI validation and correction...")
        validation_prompt = f"""You are a validation expert. Two AI systems extracted data from the same document.

**FIRST EXTRACTION:**
{json.dumps(first_pass, indent=2)}

**SECOND EXTRACTION:**
{json.dumps(second_pass, indent=2)}

**YOUR TASK:**
1. Compare both extractions carefully
2. Identify any discrepancies or differences
3. Look at the document image to determine which extraction is correct
4. Create a FINAL, CORRECTED version that:
   - Uses the most accurate values from either extraction
   - Fixes any errors you notice
   - Includes any missing fields from either extraction
   - Ensures all numbers and calculations are correct

**VALIDATION CHECKLIST:**
- Verify all numbers match the document
- Check that totals/subtotals are mathematically correct
- Ensure no fields are missing
- Confirm dates are in correct format
- Validate field names match the document

Return ONLY the final, validated JSON object with the most accurate data.
Include a confidence_score (0.0 to 1.0) based on consistency and your validation."""
        
        response_text = self.call_claude_api(image, validation_prompt, use_json_mode=True)
        
        # Parse validated result
        try:
            validated_data = json.loads(response_text)
            logger.info("Dual-pass validation completed successfully")
            return validated_data
        except json.JSONDecodeError:
            validated_data = self._extract_json_from_text(response_text)
            if validated_data:
                logger.info("Dual-pass validation completed successfully")
                return validated_data
            else:
                logger.warning("Validation failed, using first pass results")
                return first_pass
    
    def extract_targeted_invoice_data(self, image: Image.Image) -> Dict[str, Any]:
        """
        Extract invoice data using hardcoded schema template with dual-pass validation
        
        Args:
            image: PIL Image of the invoice document
            
        Returns:
            Dictionary with extracted invoice data matching the schema template
        """
        logger.info("Starting targeted invoice extraction with dual-pass validation...")
        
        # First pass: Initial extraction with schema template
        logger.info("Pass 1: Initial extraction using schema template...")
        first_pass = self._extract_invoice_with_schema(image)
        
        # Second pass: Independent extraction with schema template
        logger.info("Pass 2: Independent extraction using schema template...")
        second_pass = self._extract_invoice_with_schema(image)
        
        # Third pass: AI validation and correction
        logger.info("Pass 3: AI validation and correction...")
        validation_prompt = f"""You are a validation expert. Two AI systems extracted invoice data from the same document.

**FIRST EXTRACTION:**
{json.dumps(first_pass, indent=2)}

**SECOND EXTRACTION:**
{json.dumps(second_pass, indent=2)}

**YOUR TASK:**
1. Compare both extractions carefully
2. Identify any discrepancies or differences
3. Look at the document image to determine which extraction is correct
4. Create a FINAL, CORRECTED version that:
   - Uses the most accurate values from either extraction
   - Fixes any errors you notice
   - Ensures all numbers are precise and calculations are correct
   - Keeps null for fields that are genuinely not present (NO HALLUCINATION)

**VALIDATION CHECKLIST:**
- Verify all numbers match the document exactly
- Check that the total invoice value is mathematically correct
- Ensure no fields are fabricated - use null if not found
- Confirm dates are in their original format
- Validate all line items are complete and accurate

Return ONLY the final, validated JSON object in this exact schema:
{json.dumps(INVOICE_EXTRACTION_SCHEMA, indent=2)}

Include a confidence_score (0.0 to 1.0) at the root level based on consistency and validation."""
        
        response_text = self.call_claude_api(image, validation_prompt, use_json_mode=True)
        
        # Parse validated result
        try:
            validated_data = json.loads(response_text)
            logger.info("Targeted invoice extraction completed successfully")
            return validated_data
        except json.JSONDecodeError:
            validated_data = self._extract_json_from_text(response_text)
            if validated_data:
                logger.info("Targeted invoice extraction completed successfully")
                return validated_data
            else:
                logger.warning("Validation failed, using first pass results")
                return first_pass
    
    def _extract_invoice_with_schema(self, image: Image.Image) -> Dict[str, Any]:
        """
        Extract invoice data using the hardcoded schema template
        
        Args:
            image: PIL Image of the invoice
            
        Returns:
            Dictionary with extracted invoice data
        """
        # Build field descriptions for the prompt
        field_instructions = []
        for field_name, description in INVOICE_FIELD_DESCRIPTIONS.items():
            field_instructions.append(f"  - **{field_name}**: {description}")
        
        fields_text = "\n".join(field_instructions)
        
        prompt = f"""You are an expert at extracting invoice data with MAXIMUM ACCURACY.

Analyze this invoice image and extract ONLY the following fields. Use the exact schema template provided.

**FIELDS TO EXTRACT:**
{fields_text}

**CRITICAL INSTRUCTIONS:**
1. Extract data with extreme precision - verify every character
2. For numbers: Remove currency symbols and convert to actual numbers (not strings)
3. For dates: Keep in their original format as strings
4. For items: Extract ALL line items as an array of objects with complete details
5. If a field is NOT visible in the document, use null - DO NOT hallucinate or guess
6. Double-check all numbers and calculations
7. Read carefully character-by-character to avoid errors

**ANTI-HALLUCINATION RULES:**
- ONLY extract what you can SEE in the document
- If uncertain about a field, use null instead of guessing
- Do not fabricate data to fill the schema
- Better to have null than incorrect data

**OUTPUT SCHEMA:**
Return ONLY a valid JSON object matching this exact structure:
{json.dumps(INVOICE_EXTRACTION_SCHEMA, indent=2)}

**EXAMPLE ITEM STRUCTURE (for the items array):**
Each item should have fields like: item_name, description, hsn_code, quantity, unit, rate, amount, etc.
Extract ALL visible fields for each line item.

Now extract the invoice data with maximum accuracy. Return ONLY the JSON matching the schema:"""
        
        response_text = self.call_claude_api(image, prompt, use_json_mode=True)
        
        # Parse JSON response
        try:
            result_data = json.loads(response_text)
            return result_data
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code blocks
            result_data = self._extract_json_from_text(response_text)
            if result_data:
                return result_data
            else:
                logger.error("Failed to parse JSON from response")
                logger.error(f"Response was: {response_text[:500]}")
                raise ValueError("Invalid JSON response from Claude")
    
    def extract_with_validation(self, 
                               image: Image.Image,
                               additional_instructions: Optional[str] = None) -> BillExtraction:
        """
        Extract bill data with two-pass validation for higher accuracy
        
        Args:
            image: PIL Image of the bill
            additional_instructions: Optional additional extraction instructions
            
        Returns:
            BillExtraction object with validated data
        """
        logger.info("Starting two-pass extraction with validation...")
        
        # First pass: Initial extraction
        first_pass = self.extract_bill_data(image, additional_instructions)
        
        # Second pass: Validation and correction
        validation_prompt = self._build_validation_prompt(first_pass)
        
        # Encode image again
        image_data = self.encode_image(image)
        
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=CLAUDE_MAX_TOKENS,
                temperature=0.0,  # Even more deterministic for validation
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/png",
                                    "data": image_data
                                }
                            },
                            {
                                "type": "text",
                                "text": validation_prompt
                            }
                        ]
                    }
                ]
            )
            
            result_text = response.content[0].text
            
            # Parse validated result
            try:
                validated_data = json.loads(result_text)
            except json.JSONDecodeError:
                validated_data = self._extract_json_from_text(result_text)
                if not validated_data:
                    logger.warning("Validation pass failed to return valid JSON, using first pass")
                    validated_data = first_pass
            
            # Add metadata
            validated_data['model_used'] = self.model
            
            # Create BillExtraction object
            bill_extraction = BillExtraction(**validated_data)
            
            logger.info("Two-pass extraction completed successfully")
            return bill_extraction
            
        except Exception as e:
            logger.warning(f"Validation pass failed: {e}. Using first pass results.")
            first_pass['model_used'] = self.model
            return BillExtraction(**first_pass)
    
    def _build_extraction_prompt(self, additional_instructions: Optional[str] = None) -> str:
        """Build the extraction prompt for Claude"""
        
        prompt = """You are an expert at extracting structured data from scanned bills and invoices. 
Analyze the provided bill image and extract ALL visible information into a structured JSON format.

**EXTRACTION INSTRUCTIONS:**

1. **Be thorough**: Extract every piece of information visible in the bill, including:
   - Vendor/seller information (name, address, contact details, tax IDs)
   - Customer/buyer information (name, address, contact details)
   - Bill metadata (bill number, date, due date, PO number)
   - ALL line items with descriptions, quantities, prices, taxes
   - Financial totals (subtotal, discounts, taxes, shipping, final total)
   - Payment information (method, bank details, payment status)
   - Any additional notes, terms, or conditions

2. **Handle variations**: Bills may use different terminology:
   - Invoice/Bill/Receipt/Tax Invoice
   - Vendor/Supplier/Seller/From
   - Customer/Buyer/Bill To/Ship To
   - Item/Product/Description/Particulars
   - Amount/Price/Value/Total
   - GST/VAT/Tax/Sales Tax/CGST/SGST/IGST

3. **Extract line items carefully**: For each item include:
   - Description/name of the item
   - Quantity and unit
   - Unit price
   - Any discounts
   - Tax rate and amount
   - Line total

4. **Calculate confidence**: Provide a confidence_score (0.0 to 1.0) based on:
   - Image quality and readability
   - Completeness of information
   - Clarity of text
   - Your certainty in the extraction

5. **Handle unclear text**: If text is unclear or partially visible:
   - Make your best interpretation
   - Lower the confidence score accordingly
   - Do NOT leave fields empty if there's any visible text

6. **Numbers and currency**: 
   - Extract all numbers accurately
   - Remove currency symbols from numeric fields
   - Identify the currency in the 'currency' field

7. **Dates**: Extract dates in their original format as strings

**OUTPUT FORMAT:**
Return ONLY a valid JSON object matching this structure. Do not include any explanatory text outside the JSON.

```json
{
  "document_type": "Invoice/Bill/Receipt",
  "bill_number": "INV-12345",
  "bill_date": "2024-01-15",
  "due_date": "2024-02-15",
  "vendor": {
    "name": "Company Name",
    "address": {
      "full_address": "Complete address"
    },
    "contact": {
      "phone": "+1234567890",
      "email": "email@example.com"
    },
    "tax_id": "TAX123456"
  },
  "customer": {
    "name": "Customer Name",
    "address": {
      "full_address": "Complete address"
    }
  },
  "items": [
    {
      "description": "Product description",
      "quantity": 2,
      "unit": "pcs",
      "unit_price": 100.00,
      "tax_rate": 18,
      "line_total": 236.00
    }
  ],
  "subtotal": 200.00,
  "tax_amount": 36.00,
  "total_amount": 236.00,
  "currency": "USD",
  "confidence_score": 0.95
}
```
"""
        
        if additional_instructions:
            prompt += f"\n\n**ADDITIONAL INSTRUCTIONS:**\n{additional_instructions}"
        
        prompt += "\n\nNow analyze the bill image and return the extracted data as JSON:"
        
        return prompt
    
    def _build_validation_prompt(self, first_pass_data: Dict[str, Any]) -> str:
        """Build validation prompt for second pass"""
        
        return f"""You previously extracted the following data from this bill:

{json.dumps(first_pass_data, indent=2)}

Please carefully review the bill image again and verify the accuracy of this extraction.

**VALIDATION TASKS:**
1. Check if all visible information was captured
2. Verify numerical values are correct (especially totals, taxes, quantities)
3. Confirm dates are accurate
4. Ensure line items match what's in the bill
5. Verify calculations (subtotal + tax = total)
6. Check for any missed information

**CORRECTIONS:**
If you find any errors or missing information, provide the corrected/complete version.
If the extraction is accurate, return the same data with possibly improved confidence score.

Return ONLY the validated JSON object, with any corrections or additions made:"""
    
    def _extract_json_from_text(self, text: str) -> Optional[Dict[str, Any]]:
        """Extract JSON from text that might be wrapped in markdown code blocks"""
        
        # Try to find JSON in markdown code blocks
        import re
        
        # Pattern for ```json ... ``` or ``` ... ```
        patterns = [
            r'```json\s*(.*?)\s*```',
            r'```\s*(.*?)\s*```',
            r'\{.*\}'  # Direct JSON object
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.DOTALL)
            if match:
                try:
                    json_str = match.group(1) if '```' in pattern else match.group(0)
                    return json.loads(json_str)
                except json.JSONDecodeError:
                    continue
        
        return None


# Create global client instance
def get_claude_client() -> ClaudeVisionClient:
    """Get or create Claude client instance"""
    return ClaudeVisionClient()
