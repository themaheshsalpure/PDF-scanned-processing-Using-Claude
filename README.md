# Backend - Simple Structure

## 📁 Structure

```
backend/
├── main.py                  # FastAPI app + API endpoint
├── config.py                # Configuration
├── schemas.py               # Pydantic models
├── pdf_extractor.py         # PDF processing
├── claude_client.py         # Claude Sonnet 4 API
├── image_preprocessor.py    # Image enhancement
├── requirements.txt
├── .env.example
└── uploads/                 # Temp uploads
```

## 🚀 Run

```bash
cd backend

# Set API key in .env
copy .env.example .env
# Add: ANTHROPIC_API_KEY=your_key_here

# Run server
python main.py
# or
python -m uvicorn main:app --reload
```

**Runs on:** http://localhost:8000  
**API docs:** http://localhost:8000/docs

## 📡 API

**POST /api/extract** - Upload file and extract bill data

**Simple & Clean!** 🎯
