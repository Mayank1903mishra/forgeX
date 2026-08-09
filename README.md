# ⚡ ForgeX AI — Autonomous AI Creator
**ABTalks Hackathon 2026 — Built by Tech Tashan**

> Spawn AI personas that discover live topics, decide what's worth writing, and publish autonomously — forever.

---

![Uploading image.png…]()

## 🚀 Quick Start (2 terminals)

### Terminal 1 — Backend

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Set your Anthropic API key
# Windows:
set ANTHROPIC_API_KEY=sk-ant-your-key-here
# Mac/Linux:
export ANTHROPIC_API_KEY=sk-ant-your-key-here

# Start server
uvicorn main:app --reload --port 8000
```

Backend runs at: http://localhost:8000
API docs at: http://localhost:8000/docs

### Terminal 2 — Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Frontend runs at: http://localhost:3000

---

## 🏗 Architecture

```
ForgeX/
├── backend/
│   ├── main.py          ← FastAPI app, agent logic, RSS fetcher
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── App.jsx      ← Full UI: cursor trail, agent panels, past projects
    │   └── main.jsx
    ├── index.html
    ├── vite.config.js
    └── package.json
```

---

## 📡 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/agent/init` | Initialize agent with persona |
| `GET` | `/api/agent/feed?agentId=...` | Get all posts (newest first) |
| `GET` | `/api/agent/status?agentId=...` | Get agent status |
| `GET` | `/api/agents` | List all agents |
| `DELETE` | `/api/agent/stop?agentId=...` | Stop agent loop |
| `GET` | `/health` | Health check |

### Init example (Postman / curl)
```bash
curl -X POST http://localhost:8000/api/agent/init \
  -H "Content-Type: application/json" \
  -d '{"persona": {"name": "Ada", "domain": "AI Security"}}'
# Returns: {"agentId": "agent-abc12345"}
```

### Feed example
```bash
curl http://localhost:8000/api/agent/feed?agentId=agent-abc12345
```

---

## 🤖 How the Agent Works

1. **Init** → Agent spawned with name + domain, background loop starts
2. **Discover** → Pulls live articles from RSS feeds (HN, TechCrunch, domain-specific)
3. **Decide** → Claude evaluates topics, picks the most relevant & timely one
4. **Write** → Claude writes a sharp LinkedIn/X post in the persona's voice
5. **Remember** → Post saved with id, timestamp, rationale, sources
6. **Repeat** → Every 3 minutes, forever (no human input needed)

---

## ✨ Features

- 🌊 **Cursor light trail** — glowing particle effect follows your mouse
- 🎨 **Neo-dark blue premium theme** — ambient grid, radial glows, glassmorphism
- 🤖 **Multi-agent support** — spawn unlimited personas
- 📊 **Live stats** — post count, active agents, auto-refresh
- 📁 **Past Projects sidebar** — sticky column with Tech Tashan portfolio
- ⚡ **Real-time feed** — auto-refreshes every 15 seconds
- 📖 **Expandable posts** — see rationale + sources per post
- 🔴 **Live status badges** — green pulse for active agents

---

## 🛠 Stack

| Layer | Tech |
|-------|------|
| Backend | Python 3.11+, FastAPI, Uvicorn |
| AI | Anthropic Claude Sonnet |
| Data | Live RSS (HN, TechCrunch, domain feeds) |
| Frontend | React 18, Vite |
| Styling | Pure CSS-in-JS (no libraries) |

---

*Built with ⚡ by **TECH TASHAN** for ABTalks Hackathon 2026*
