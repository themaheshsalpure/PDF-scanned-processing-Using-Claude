"""
Pydantic schemas for structured bill data extraction
"""
from typing import List, Optional, Dict, Any
from datetime import datetime, date
from pydantic import BaseModel, Field, validator
from decimal import Decimal


class Address(BaseModel):
    """Address information"""
    street: Optional[str] = Field(None, description="Street address")
    city: Optional[str] = Field(None, description="City")
    state: Optional[str] = Field(None, description="State/Province")
    postal_code: Optional[str] = Field(None, description="Postal/ZIP code")
    country: Optional[str] = Field(None, description="Country")
    full_address: Optional[str] = Field(None, description="Complete address as single string")


class ContactInfo(BaseModel):
    """Contact information"""
    phone: Optional[str] = Field(None, description="Phone number")
    email: Optional[str] = Field(None, description="Email address")
    website: Optional[str] = Field(None, description="Website URL")
    fax: Optional[str] = Field(None, description="Fax number")


class VendorInfo(BaseModel):
    """Vendor/Supplier information"""
    name: Optional[str] = Field(None, description="Vendor/Company name")
    address: Optional[Address] = Field(None, description="Vendor address")
    contact: Optional[ContactInfo] = Field(None, description="Contact details")
    tax_id: Optional[str] = Field(None, description="Tax ID / GST Number / VAT Number")
    registration_number: Optional[str] = Field(None, description="Business registration number")


class CustomerInfo(BaseModel):
    """Customer/Bill-to information"""
    name: Optional[str] = Field(None, description="Customer name")
    address: Optional[Address] = Field(None, description="Customer address")
    contact: Optional[ContactInfo] = Field(None, description="Contact details")
    customer_id: Optional[str] = Field(None, description="Customer ID or account number")


class BillItem(BaseModel):
    """Individual line item in the bill"""
    item_number: Optional[int] = Field(None, description="Line item number")
    description: Optional[str] = Field(None, description="Item description")
    quantity: Optional[float] = Field(None, description="Quantity")
    unit: Optional[str] = Field(None, description="Unit of measurement (pcs, kg, etc.)")
    unit_price: Optional[float] = Field(None, description="Price per unit")
    discount: Optional[float] = Field(None, description="Discount amount or percentage")
    tax_rate: Optional[float] = Field(None, description="Tax rate percentage")
    tax_amount: Optional[float] = Field(None, description="Tax amount")
    line_total: Optional[float] = Field(None, description="Total for this line item")
    hsn_code: Optional[str] = Field(None, description="HSN/SAC code (for Indian bills)")
    
    @validator('quantity', 'unit_price', 'discount', 'tax_rate', 'tax_amount', 'line_total', pre=True)
    def parse_float(cls, v):
        """Parse string numbers to float"""
        if v is None:
            return v
        if isinstance(v, str):
            # Remove currency symbols and commas
            v = v.replace(',', '').replace('$', '').replace('₹', '').replace('€', '').strip()
            try:
                return float(v)
            except ValueError:
                return None
        return v


class TaxBreakdown(BaseModel):
    """Tax breakdown (for GST/VAT itemization)"""
    tax_type: Optional[str] = Field(None, description="Type of tax (CGST, SGST, IGST, VAT, etc.)")
    rate: Optional[float] = Field(None, description="Tax rate percentage")
    taxable_amount: Optional[float] = Field(None, description="Amount on which tax is calculated")
    tax_amount: Optional[float] = Field(None, description="Tax amount")


class PaymentInfo(BaseModel):
    """Payment details"""
    payment_method: Optional[str] = Field(None, description="Payment method used")
    payment_terms: Optional[str] = Field(None, description="Payment terms")
    bank_name: Optional[str] = Field(None, description="Bank name")
    account_number: Optional[str] = Field(None, description="Bank account number")
    ifsc_code: Optional[str] = Field(None, description="IFSC/SWIFT code")
    payment_status: Optional[str] = Field(None, description="Paid/Unpaid/Partial")
    amount_paid: Optional[float] = Field(None, description="Amount already paid")
    amount_due: Optional[float] = Field(None, description="Amount remaining")


class BillExtraction(BaseModel):
    """Complete bill extraction with all fields"""
    
    # Document metadata
    document_type: Optional[str] = Field(None, description="Type of document (Invoice, Receipt, Bill, etc.)")
    bill_number: Optional[str] = Field(None, description="Bill/Invoice number")
    bill_date: Optional[str] = Field(None, description="Bill date")
    due_date: Optional[str] = Field(None, description="Payment due date")
    po_number: Optional[str] = Field(None, description="Purchase Order number")
    
    # Party information
    vendor: Optional[VendorInfo] = Field(None, description="Vendor/seller information")
    customer: Optional[CustomerInfo] = Field(None, description="Customer/buyer information")
    
    # Line items
    items: Optional[List[BillItem]] = Field(default_factory=list, description="List of line items")
    
    # Financial totals
    subtotal: Optional[float] = Field(None, description="Subtotal before taxes and discounts")
    discount_amount: Optional[float] = Field(None, description="Total discount amount")
    discount_percentage: Optional[float] = Field(None, description="Discount percentage")
    tax_amount: Optional[float] = Field(None, description="Total tax amount")
    tax_breakdown: Optional[List[TaxBreakdown]] = Field(default_factory=list, description="Detailed tax breakdown")
    shipping_charges: Optional[float] = Field(None, description="Shipping/delivery charges")
    other_charges: Optional[float] = Field(None, description="Other miscellaneous charges")
    total_amount: Optional[float] = Field(None, description="Final total amount")
    
    # Payment information
    payment: Optional[PaymentInfo] = Field(None, description="Payment details")
    
    # Additional fields
    currency: Optional[str] = Field(None, description="Currency code (USD, INR, EUR, etc.)")
    notes: Optional[str] = Field(None, description="Additional notes or terms")
    terms_and_conditions: Optional[str] = Field(None, description="Terms and conditions")
    
    # Extraction metadata
    confidence_score: Optional[float] = Field(None, description="Overall confidence score (0-1)")
    extraction_timestamp: Optional[datetime] = Field(default_factory=datetime.now, description="When extraction was performed")
    model_used: Optional[str] = Field(None, description="AI model used for extraction")
    
    # Catch-all for any additional fields
    additional_data: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Any other extracted data")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            date: lambda v: v.isoformat(),
        }


class ExtractionResult(BaseModel):
    """Complete extraction result with status and metadata"""
    success: bool = Field(..., description="Whether extraction was successful")
    bill_data: Optional[BillExtraction] = Field(None, description="Extracted bill data")
    error_message: Optional[str] = Field(None, description="Error message if extraction failed")
    processing_time: Optional[float] = Field(None, description="Processing time in seconds")
    pages_processed: Optional[int] = Field(None, description="Number of pages processed")
    api_calls_made: Optional[int] = Field(None, description="Number of API calls made")
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }


# JSON Schema for Claude structured output
BILL_EXTRACTION_SCHEMA = {
    "name": "bill_extraction",
    "description": "Extract all fields from a scanned bill/invoice image",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "document_type": {"type": ["string", "null"]},
            "bill_number": {"type": ["string", "null"]},
            "bill_date": {"type": ["string", "null"]},
            "due_date": {"type": ["string", "null"]},
            "po_number": {"type": ["string", "null"]},
            "vendor": {
                "type": ["object", "null"],
                "properties": {
                    "name": {"type": ["string", "null"]},
                    "address": {"type": ["object", "null"]},
                    "contact": {"type": ["object", "null"]},
                    "tax_id": {"type": ["string", "null"]},
                    "registration_number": {"type": ["string", "null"]}
                }
            },
            "customer": {
                "type": ["object", "null"],
                "properties": {
                    "name": {"type": ["string", "null"]},
                    "address": {"type": ["object", "null"]},
                    "contact": {"type": ["object", "null"]},
                    "customer_id": {"type": ["string", "null"]}
                }
            },
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": ["string", "null"]},
                        "quantity": {"type": ["number", "null"]},
                        "unit_price": {"type": ["number", "null"]},
                        "line_total": {"type": ["number", "null"]}
                    }
                }
            },
            "subtotal": {"type": ["number", "null"]},
            "tax_amount": {"type": ["number", "null"]},
            "total_amount": {"type": ["number", "null"]},
            "currency": {"type": ["string", "null"]},
            "confidence_score": {"type": ["number", "null"]}
        },
        "required": []
    }
}
