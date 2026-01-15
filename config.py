"""
Configuration management for PDF Bill Extraction System
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ============================================================================
# CLAUDE API CONFIGURATION
# ============================================================================

# Anthropic API Key (loaded from environment variable)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Claude Model Selection - Using Claude Sonnet 4 for maximum vision accuracy
CLAUDE_MODEL = "claude-sonnet-4-20250514"

# Alternative models (uncomment to switch)
# CLAUDE_MODEL = "claude-sonnet-3-5-20241022"  # Fallback to Sonnet 3.5
# CLAUDE_MODEL = "claude-opus-4-20250514"      # For even higher accuracy (more expensive)

# Claude API Parameters
CLAUDE_MAX_TOKENS = 4096  # Maximum tokens in response
CLAUDE_TEMPERATURE = 0.0  # Lower temperature for more deterministic/accurate extraction

# API Retry Configuration
MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds
RETRY_BACKOFF_FACTOR = 2  # exponential backoff multiplier

# ============================================================================
# IMAGE PREPROCESSING CONFIGURATION
# ============================================================================

# Image Quality Settings
IMAGE_DPI = 400  # Increased from 300 for better quality
IMAGE_FORMAT = "PNG"  # PNG for lossless quality, can use JPEG for smaller size

# Preprocessing Options (set to False to disable specific preprocessing steps)
ENABLE_CONTRAST_ENHANCEMENT = True  # CLAHE contrast enhancement
ENABLE_NOISE_REDUCTION = True       # Bilateral filtering
ENABLE_SHARPENING = True            # Unsharp mask
ENABLE_DESKEW = True                # Automatic rotation correction
ENABLE_BINARIZATION = False         # Convert to black & white (use for very clear scans)

# Advanced Preprocessing Parameters (Enhanced for maximum accuracy)
CLAHE_CLIP_LIMIT = 3.0              # Increased from 2.0 for stronger contrast
CLAHE_TILE_GRID_SIZE = (8, 8)
BILATERAL_FILTER_D = 11             # Increased from 9 for better noise reduction
BILATERAL_FILTER_SIGMA_COLOR = 90   # Increased from 75
BILATERAL_FILTER_SIGMA_SPACE = 90   # Increased from 75
SHARPEN_AMOUNT = 2.0                # Increased from 1.5 for better sharpness
SHARPEN_RADIUS = 1.5                # Increased from 1.0
SHARPEN_THRESHOLD = 0

# ============================================================================
# POPPLER CONFIGURATION
# ============================================================================

# Poppler Path (for pdf2image)
# Set this to your Poppler installation path if it's not in system PATH
POPPLER_PATH = r"C:\Program Files\poppler-25.12.0\Library\bin"

# ============================================================================
# EXTRACTION CONFIGURATION
# ============================================================================

# Multi-pass Extraction
ENABLE_MULTI_PASS_VALIDATION = True  # Extract twice and compare for accuracy
CONFIDENCE_THRESHOLD = 0.7           # Minimum confidence score to accept extraction

# Output Settings
PRETTY_PRINT_JSON = True  # Format JSON output with indentation
INCLUDE_METADATA = True   # Include extraction metadata (timestamp, model used, etc.)
INCLUDE_CONFIDENCE_SCORES = True  # Include confidence scores in output

# ============================================================================
# INVOICE EXTRACTION SCHEMA
# ============================================================================

# Hardcoded JSON schema template for invoice extraction
# The LLM will fill this template with actual values from the PDF
# Modify this schema to change which fields are extracted

INVOICE_EXTRACTION_SCHEMA = {
    "invoice_number": None,  # String - Unique invoice identifier
    "invoice_date": None,  # String - Date in original format (e.g., "15/01/2026")
    "factory_company_name": None,  # String - Name of the company issuing the invoice
    "billed_to_place_to_supply": None,  # String - Delivery/supply location
    "vendor_code": None,  # String - Unique vendor/supplier identifier
    "shipment_number": None,  # String - Tracking/shipment reference number
    "mode_of_transport": None,  # String - Transportation method (e.g., "Road", "Air", "Sea")
    "items": [],  # Array of objects - All line items with complete details
    "total_invoice_value": None  # Number - Final total amount of the invoice
}

# Field descriptions for LLM guidance
INVOICE_FIELD_DESCRIPTIONS = {
    "invoice_number": "The unique invoice number/reference (e.g., 'INV-2024-001', 'Bill No: 12345')",
    "invoice_date": "The date when the invoice was issued, keep original format",
    "factory_company_name": "The name of the company/factory issuing this invoice",
    "billed_to_place_to_supply": "The location/address where goods are to be supplied or billed to",
    "vendor_code": "The vendor code or supplier code (e.g., 'V001', 'VEND-123')",
    "shipment_number": "The shipment tracking number or delivery reference",
    "mode_of_transport": "The mode/method of transportation (Road/Rail/Air/Sea/etc.)",
    "items": "Array of all line items. Each item should be an object with all visible details like item name, description, quantity, rate, amount, HSN code, etc.",
    "total_invoice_value": "The final total amount/value of the invoice as a number"
}

# Example item structure (for reference - actual structure will be dynamic based on document)
EXAMPLE_ITEM_STRUCTURE = {
    "item_name": "Product Name",
    "description": "Product Description",
    "hsn_code": "HSN/SAC Code",
    "quantity": 10,
    "unit": "PCS",
    "rate": 100.00,
    "amount": 1000.00
}

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

# Logging Level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
LOG_LEVEL = "INFO"

# Log to file
ENABLE_FILE_LOGGING = True
LOG_FILE_PATH = Path("./logs/pdf_extraction.log")

# ============================================================================
# PATHS AND DIRECTORIES
# ============================================================================

# Output directories
OUTPUT_DIR = Path("./output")
TEMP_DIR = Path("./temp")
LOG_DIR = Path("./logs")

# Create directories if they don't exist
OUTPUT_DIR.mkdir(exist_ok=True)
TEMP_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ============================================================================
# VALIDATION
# ============================================================================

def validate_config():
    """Validate configuration settings"""
    errors = []
    
    if not ANTHROPIC_API_KEY:
        errors.append("ANTHROPIC_API_KEY is not set. Please set it in .env file.")
    
    if IMAGE_DPI < 150:
        errors.append(f"IMAGE_DPI is set to {IMAGE_DPI}. Recommended minimum is 150 for good OCR quality.")
    
    if CLAUDE_TEMPERATURE > 0.5:
        errors.append(f"CLAUDE_TEMPERATURE is {CLAUDE_TEMPERATURE}. For accurate extraction, use <= 0.2")
    
    return errors

# Run validation on import
_validation_errors = validate_config()
if _validation_errors:
    import warnings
    for error in _validation_errors:
        warnings.warn(f"Configuration Warning: {error}")
