"""
Field identification module for dynamic extraction
"""
import logging
from typing import List
from PIL import Image
import json

from dynamic_schemas import FieldDefinition, FieldIdentificationResult

logger = logging.getLogger(__name__)


FIELD_IDENTIFICATION_PROMPT = """Analyze this document image carefully and identify ALL field names, labels, and data points that are present.

For each field you identify, determine:
1. **Field Name**: The exact label/name as it appears in the document
2. **Data Type**: Choose from: string, number, date, boolean, array (for repeating items like line items), or object (for grouped data)
3. **Description**: Brief description of what this field contains
4. **Is Array**: True if this field represents multiple items (like a table of line items)

Important guidelines:
- Look for ALL labels and field names, including headers, footers, and line items
- For tables or repeating sections (like "Items" or "Products"), mark as array type and identify the nested fields
- For dates, use "date" type
- For monetary amounts, use "number" type
- For text fields, use "string" type
- Group related fields logically (e.g., vendor information, customer information, line items)

Return ONLY a JSON object in this exact format:
{
  "document_type": "invoice|receipt|bill|purchase_order|other",
  "confidence": 0.95,
  "fields": [
    {
      "name": "Field Name",
      "type": "string|number|date|boolean|array|object",
      "description": "What this field represents",
      "is_array": false,
      "nested_fields": []
    }
  ]
}

Be thorough and identify every piece of information visible in the document."""


class FieldIdentifier:
    """Identifies available fields in a document"""
    
    def __init__(self, claude_client):
        """
        Initialize field identifier
        
        Args:
            claude_client: Claude API client instance
        """
        self.claude_client = claude_client
    
    def identify_fields(self, image: Image.Image) -> FieldIdentificationResult:
        """
        Identify all fields present in the document
        
        Args:
            image: PIL Image of the document
            
        Returns:
            FieldIdentificationResult with identified fields
        """
        logger.info("Starting field identification...")
        
        try:
            # Call Claude to identify fields
            response = self.claude_client.call_claude_api(
                image=image,
                prompt=FIELD_IDENTIFICATION_PROMPT,
                use_json_mode=True
            )
            
            # Parse response
            result_data = json.loads(response)
            
            # Convert to FieldDefinition objects
            fields = []
            for field_dict in result_data.get("fields", []):
                # Handle nested fields if present
                nested_fields = None
                if field_dict.get("nested_fields"):
                    nested_fields = [
                        FieldDefinition(**nested_field) 
                        for nested_field in field_dict["nested_fields"]
                    ]
                    field_dict["nested_fields"] = nested_fields
                
                fields.append(FieldDefinition(**field_dict))
            
            # Create result
            result = FieldIdentificationResult(
                fields=fields,
                document_type=result_data.get("document_type"),
                confidence=result_data.get("confidence", 0.0)
            )
            
            logger.info(f"Identified {len(fields)} fields with {result.confidence:.2%} confidence")
            logger.debug(f"Document type: {result.document_type}")
            
            return result
            
        except Exception as e:
            logger.error(f"Field identification failed: {e}", exc_info=True)
            # Return empty result on failure
            return FieldIdentificationResult(
                fields=[],
                confidence=0.0,
                document_type="unknown"
            )
    
    def generate_extraction_schema(self, fields: List[FieldDefinition]) -> dict:
        """
        Generate a JSON schema for extraction based on identified fields
        
        Args:
            fields: List of identified fields
            
        Returns:
            JSON schema dictionary
        """
        schema = {
            "type": "object",
            "properties": {},
            "required": []
        }
        
        for field in fields:
            field_schema = self._field_to_schema(field)
            schema["properties"][field.name] = field_schema
        
        return schema
    
    def _field_to_schema(self, field: FieldDefinition) -> dict:
        """Convert FieldDefinition to JSON schema property"""
        type_mapping = {
            "string": "string",
            "number": "number",
            "date": "string",
            "boolean": "boolean",
            "array": "array",
            "object": "object"
        }
        
        schema_type = type_mapping.get(field.type, "string")
        
        field_schema = {
            "type": schema_type,
            "description": field.description or field.name
        }
        
        # Handle array types
        if field.is_array and field.nested_fields:
            field_schema["items"] = {
                "type": "object",
                "properties": {}
            }
            for nested_field in field.nested_fields:
                field_schema["items"]["properties"][nested_field.name] = self._field_to_schema(nested_field)
        
        return field_schema
