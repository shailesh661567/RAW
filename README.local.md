# Cognitive OS

A multi-mode AI reasoning system with 12 specialized cognitive modes, automated orchestration, insight tracking, and knowledge querying.

## Overview

Cognitive OS is an internal tool that automates a sophisticated cognitive pipeline:

- **12 Specialized Modes**: Critical MET, Strategic Operator, Frontier Research, Founder Hard-Truth, Performance, Anti-Self-Sabotage, Systems Architect, High-Rigor Writing, High-Rigor Technical, Decision Clarity, Behavioral Economist, Product Strategy
- **5-Stage Pipeline**: Understand → Strategize → Remove Obstacles → Build Systems → Communicate
- **Single-Mode Isolation**: Only one mode runs at a time, with constraints propagating between steps
- **Insight Extraction**: Automatic extraction of decisions, constraints, hypotheses, risks, and unknowns
- **Knowledge Querying**: Search and query across all pipeline runs

## Architecture

```
cognitive_os/
├── backend/           # Python FastAPI backend
│   ├── app/
│   │   ├── modes/     # 12 cognitive mode definitions
│   │   ├── orchestrator/  # Pipeline routing and execution
│   │   ├── storage/   # SQLite + ChromaDB
│   │   ├── insights/  # Insight extraction and graph
│   │   ├── api/       # REST endpoints
│   │   └── main.py    # FastAPI app
│   └── data/          # Artifacts and database
│
└── frontend/          # React + Vite frontend
    └── src/
        ├── pages/     # Dashboard, NewRun, RunDetail, Knowledge, Modes
        ├── components/
        └── api/       # API client
```

## Quick Start

### Backend Setup

1. Navigate to the backend directory:
```bash
cd backend
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Create a `.env` file with your OpenAI API key:
```
OPENAI_API_KEY=sk-your-api-key-here
OPENAI_MODEL=gpt-4o
DEBUG=false
```

5. Start the backend server:
```bash
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://localhost:8000`. API docs at `http://localhost:8000/docs`.

### Frontend Setup

1. Navigate to the frontend directory:
```bash
cd frontend
```

2. Install dependencies:
```bash
npm install
```

3. Start the development server:
```bash
npm run dev
```

The frontend will be available at `http://localhost:5173`.

## Usage

### Creating a Pipeline Run

1. Navigate to "New Run" in the sidebar
2. Fill in:
   - **Title**: Short name for the run
   - **Context Dump**: Detailed description of the situation (min 50 chars)
   - **Objectives**: What you're trying to accomplish
   - **Risk Profile**: Stakes and failure definition

3. Click "Start Pipeline"

### Executing Steps

From the run detail page:

1. Click "Select Mode" to see the recommended mode
2. Click "Execute Step" to run the mode
3. View the output, constraints locked, and insights extracted
4. Repeat until the pipeline completes

### Querying Knowledge

Navigate to "Knowledge" to:
- **Search**: Find insights, constraints, and decisions across runs
- **Ask**: Get AI-generated answers with citations from your knowledge base

## The 12 Modes

| Mode | Purpose | Stage |
|------|---------|-------|
| Critical MET | Master integrator for complex problems | 1 |
| Strategic Operator | Company-level strategy and GTM | 2 |
| Frontier Research | Deep thinking and novel frameworks | 1 |
| Founder Hard-Truth | Identity-level honesty | 1, 3 |
| Brutally Honest Performance | Execution and daily discipline | 4 |
| Anti-Self-Sabotage | Break subconscious loops | 3 |
| Systems Architect | Design scalable systems | 2, 4 |
| High-Rigor Writing | World-class communication | 5 |
| High-Rigor Technical | Deep technical reasoning | 2, 4 |
| Decision Clarity | Choose between options with EV logic | 1 |
| Behavioral Economist | Incentives and behavior design | 3 |
| Product Strategy | Shape wedge and roadmap to PMF | 2 |

## API Endpoints

### Runs
- `POST /api/v1/runs/` - Create a new run
- `GET /api/v1/runs/` - List all runs
- `GET /api/v1/runs/{run_id}` - Get run details
- `POST /api/v1/runs/{run_id}/execute` - Execute a step
- `POST /api/v1/runs/{run_id}/run-full` - Run full pipeline

### Modes
- `GET /api/v1/modes/` - List all modes
- `GET /api/v1/modes/{mode_name}` - Get mode details
- `GET /api/v1/modes/stages` - Get stage definitions

### Insights
- `GET /api/v1/insights/run/{run_id}` - Get run insights
- `GET /api/v1/insights/run/{run_id}/graph` - Get insight graph

### Query
- `POST /api/v1/query/search` - Search knowledge base
- `POST /api/v1/query/ask` - Ask a question

## Key Concepts

### Single-Mode Isolation
Only one mode runs at a time. Each step:
1. Consumes context + prior constraints
2. Produces structured output + artifacts
3. Locks constraints for next step

### Constraint Propagation
Constraints locked by one mode become binding inputs for subsequent modes, ensuring coherence across the pipeline.

### Insight Extraction
Each mode output is automatically parsed to extract:
- **Decisions**: Choices made
- **Constraints**: Rules locked
- **Hypotheses**: Theories proposed
- **Risks**: Dangers identified
- **Unknowns**: Knowledge gaps
- **Actions**: Recommended steps

## Development

### Backend
```bash
cd backend
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm run dev
```

### Database
The SQLite database is created automatically in `backend/data/cognitive_os.db`.

To reset:
```bash
rm backend/data/cognitive_os.db
```

## License

MIT



