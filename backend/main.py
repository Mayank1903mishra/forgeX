from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uuid
import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Optional
import httpx
import anthropic
import xml.etree.ElementTree as ET

app = FastAPI(title="ForgeX AI Agent", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory store ──────────────────────────────────────────────────────────
agents: dict[str, dict] = {}          # agentId → {persona, posts, seen_urls, running}
client = anthropic.Anthropic()         # reads ANTHROPIC_API_KEY from env

# ── Pydantic models ──────────────────────────────────────────────────────────
class Persona(BaseModel):
    name: str
    domain: str

class InitRequest(BaseModel):
    persona: Persona

# ── RSS sources per domain keywords ──────────────────────────────────────────
DOMAIN_FEEDS = {
    "default": [
        "https://hnrss.org/frontpage",
        "https://feeds.feedburner.com/TechCrunch",
    ],
    "security": [
        "https://feeds.feedburner.com/TheHackersNews",
        "https://hnrss.org/frontpage?q=security",
    ],
    "machine learning": [
        "https://hnrss.org/frontpage?q=machine+learning",
        "https://hnrss.org/frontpage?q=LLM",
    ],
    "ai": [
        "https://hnrss.org/frontpage?q=AI",
        "https://hnrss.org/frontpage?q=artificial+intelligence",
    ],
    "robotics": [
        "https://hnrss.org/frontpage?q=robotics",
        "https://hnrss.org/frontpage?q=robot",
    ],
    "open source": [
        "https://hnrss.org/frontpage?q=open+source",
        "https://github.com/trending.atom",
    ],
}

def get_feeds_for_domain(domain: str) -> list[str]:
    domain_lower = domain.lower()
    for key, feeds in DOMAIN_FEEDS.items():
        if key in domain_lower:
            return feeds
    return DOMAIN_FEEDS["default"] + [f"https://hnrss.org/frontpage?q={domain.replace(' ', '+')}"]

# ── RSS fetcher ───────────────────────────────────────────────────────────────
async def fetch_rss_items(feed_url: str, limit: int = 8) -> list[dict]:
    items = []
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as http:
            r = await http.get(feed_url, headers={"User-Agent": "ForgeX-AI/1.0"})
            if r.status_code != 200:
                return []
            root = ET.fromstring(r.text)
            ns = {}
            # Try Atom
            if root.tag.endswith("feed"):
                entries = root.findall("{http://www.w3.org/2005/Atom}entry")
                for e in entries[:limit]:
                    title_el = e.find("{http://www.w3.org/2005/Atom}title")
                    link_el = e.find("{http://www.w3.org/2005/Atom}link")
                    summary_el = e.find("{http://www.w3.org/2005/Atom}summary")
                    title = title_el.text if title_el is not None else ""
                    link = link_el.get("href", "") if link_el is not None else ""
                    summary = summary_el.text if summary_el is not None else ""
                    if title and link:
                        items.append({"title": title, "url": link, "summary": summary or ""})
            else:
                # RSS 2.0
                for item in root.findall(".//item")[:limit]:
                    title = item.findtext("title", "")
                    link = item.findtext("link", "")
                    desc = item.findtext("description", "")
                    if title and link:
                        items.append({"title": title, "url": link, "summary": desc or ""})
    except Exception as e:
        print(f"RSS fetch error {feed_url}: {e}")
    return items

# ── Core agent loop ───────────────────────────────────────────────────────────
async def agent_loop(agent_id: str):
    agent = agents[agent_id]
    persona = agent["persona"]
    cycle = 0

    while agent.get("running", False):
        cycle += 1
        print(f"[{agent_id}] Cycle {cycle} — discovering topics...")

        # 1. Fetch articles
        feeds = get_feeds_for_domain(persona["domain"])
        all_items = []
        for feed_url in feeds:
            items = await fetch_rss_items(feed_url, limit=6)
            all_items.extend(items)

        if not all_items:
            print(f"[{agent_id}] No items found, sleeping...")
            await asyncio.sleep(60)
            continue

        # Deduplicate by URL, skip seen
        fresh = [i for i in all_items if i["url"] not in agent["seen_urls"]]
        if not fresh:
            await asyncio.sleep(60)
            continue

        # 2. Build context about published posts (memory)
        published_titles = [p["text"][:80] for p in agent["posts"][-10:]]
        memory_str = "\n".join(f"- {t}" for t in published_titles) if published_titles else "None yet."

        # 3. Ask Claude to pick the best topic and write the post
        topics_str = "\n".join(
            f"{idx+1}. Title: {i['title']}\n   URL: {i['url']}\n   Summary: {i['summary'][:200]}"
            for idx, i in enumerate(fresh[:10])
        )

        prompt = f"""You are {persona['name']}, an autonomous AI persona specializing in {persona['domain']}.

Your job:
1. Review these trending topics from live sources
2. Pick the ONE most insightful, timely topic worth writing about (avoid anything too generic or already covered)
3. Write a sharp LinkedIn/X-style post in your distinct voice — informed, concise, opinionated
4. Provide a rationale for why you chose it

TOPICS:
{topics_str}

PREVIOUSLY PUBLISHED (avoid repeating these angles):
{memory_str}

Respond ONLY with valid JSON, no markdown, no extra text:
{{
  "selected_index": <1-based index of chosen topic>,
  "text": "<your post — 150-280 chars, punchy, in your voice, include relevant insight NOT just a summary>",
  "rationale": "<2-3 sentences: why this topic, why now, why it beats alternatives>",
  "source_url": "<url of the chosen article>"
}}"""

        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}]
            )
            raw = response.content[0].text.strip()
            # Strip markdown fences if present
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
            data = json.loads(raw)

            post_text = data.get("text", "").strip()
            rationale = data.get("rationale", "").strip()
            source_url = data.get("source_url", "").strip()

            if not post_text:
                raise ValueError("Empty post text")

            # 4. Build post object
            post = {
                "id": f"p{len(agent['posts'])+1}-{uuid.uuid4().hex[:6]}",
                "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "text": post_text,
                "rationale": rationale,
                "sources": [source_url] if source_url else []
            }

            agent["posts"].append(post)
            agent["seen_urls"].add(source_url)
            print(f"[{agent_id}] Published post {post['id']}: {post_text[:60]}...")

        except Exception as e:
            print(f"[{agent_id}] Claude error: {e}")

        # Wait before next cycle (3 minutes)
        await asyncio.sleep(180)

# ── Endpoints ─────────────────────────────────────────────────────────────────
@app.post("/api/agent/init")
async def init_agent(request: InitRequest, background_tasks: BackgroundTasks):
    agent_id = f"agent-{uuid.uuid4().hex[:8]}"
    agents[agent_id] = {
        "persona": {"name": request.persona.name, "domain": request.persona.domain},
        "posts": [],
        "seen_urls": set(),
        "running": True,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    background_tasks.add_task(agent_loop, agent_id)
    print(f"Agent initialized: {agent_id} — {request.persona.name} / {request.persona.domain}")
    return {"agentId": agent_id}

@app.get("/api/agent/feed")
async def get_feed(agentId: str):
    if agentId not in agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    posts = sorted(agents[agentId]["posts"], key=lambda p: p["createdAt"], reverse=True)
    return {"posts": posts}

@app.get("/api/agent/status")
async def get_status(agentId: str):
    if agentId not in agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent = agents[agentId]
    return {
        "agentId": agentId,
        "persona": agent["persona"],
        "postCount": len(agent["posts"]),
        "running": agent["running"],
        "createdAt": agent["created_at"]
    }

@app.get("/api/agents")
async def list_agents():
    return {
        "agents": [
            {
                "agentId": aid,
                "persona": a["persona"],
                "postCount": len(a["posts"]),
                "running": a["running"],
                "createdAt": a["created_at"]
            }
            for aid, a in agents.items()
        ]
    }

@app.delete("/api/agent/stop")
async def stop_agent(agentId: str):
    if agentId not in agents:
        raise HTTPException(status_code=404, detail="Agent not found")
    agents[agentId]["running"] = False
    return {"message": f"Agent {agentId} stopped"}

@app.get("/health")
async def health():
    return {"status": "ok", "agents": len(agents)}
