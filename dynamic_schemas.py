"""
Dynamic schemas for flexible field extraction
"""
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class FieldDefinition(BaseModel):
    """Definition of a field identified in the document"""
    name: str = Field(..., description="Field name as it appears in the document")
    type: str = Field(..., description="Data type: string, number, date, boolean, array, object")
    description: Optional[str] = Field(None, description="Brief description of the field")
    is_array: bool = Field(False, description="Whether this field contains multiple values")
    nested_fields: Optional[List['FieldDefinition']] = Field(None, description="For array/object types, nested field structure")


class FieldIdentificationResult(BaseModel):
    """Result from field identification pass"""
    fields: List[FieldDefinition] = Field(..., description="List of identified fields")
    document_type: Optional[str] = Field(None, description="Detected document type (invoice, receipt, etc.)")
    confidence: float = Field(..., description="Confidence score for field identification (0-1)")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


class DynamicExtraction(BaseModel):
    """Flexible extraction result with dynamic fields"""
    extracted_data: Dict[str, Any] = Field(..., description="Dynamically extracted data")
    field_definitions: List[FieldDefinition] = Field(..., description="Schema of extracted fields")
    confidence_score: Optional[float] = Field(None, description="Overall confidence score (0-1)")
    extraction_timestamp: datetime = Field(default_factory=datetime.now, description="When extraction was performed")
    model_used: Optional[str] = Field(None, description="AI model used for extraction")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


class DynamicExtractionResult(BaseModel):
    """Complete extraction result with dynamic schema"""
    success: bool = Field(..., description="Whether extraction was successful")
    data: Optional[DynamicExtraction] = Field(None, description="Extracted data with dynamic schema")
    error_message: Optional[str] = Field(None, description="Error message if extraction failed")
    processing_time: Optional[float] = Field(None, description="Processing time in seconds")
    pages_processed: Optional[int] = Field(None, description="Number of pages processed")
    api_calls_made: Optional[int] = Field(None, description="Number of API calls made")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }
