# Copyright 2026 Google LLC
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# SINGLE SOURCE: this file lives in the capsule repo (brain/lib/) and is loaded
# at runtime through the symlink ~/INFRA/agents-brain/lib/memanto_engine.py.
# Never replace that symlink with a local copy (silent drift) — and remember
# the symlink targets the repo *working tree*: a branch checkout or PR merge
# in real-agent-setup instantly changes what the runtime loads on this machine.
# See lesson: learned-lessons/technical/symlink_single_source_git_checkout_risico.md

import os
import json
import uuid
import datetime
import math
import re
import hashlib
import time
import tempfile
from typing import List, Dict, Any, Optional
from google import genai
from google.genai import types

def _load_env_manually():
    """Loads environment variables from standard .env file locations if present."""
    paths = [
        os.path.join(os.path.expanduser("~"), ".gemini", ".env"),
        os.path.join(os.path.expanduser("~"), ".env"),
        os.path.join(os.getcwd(), ".env")
    ]
    for path in paths:
        if os.path.exists(path):
            try:
                with open(path, "r") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, val = line.split("=", 1)
                            key = key.strip()
                            val = val.strip().strip("'\"")
                            if key and key not in os.environ:
                                os.environ[key] = val
            except Exception:
                pass

# Predefined 13 Memanto Memory Categories
MEMANTO_CATEGORIES = {
    "Instruction": {"stable": True, "decay_rate": 0.0005},  # Very slow decay; pin essential entries
    "Fact": {"stable": True, "decay_rate": 0.0005},         # ~1400d to confidence 0.5; pin essential entries
    "Decision": {"stable": True, "decay_rate": 0.001},
    "Goal": {"stable": True, "decay_rate": 0.001},
    "Commitment": {"stable": True, "decay_rate": 0.02},
    "Preference": {"stable": True, "decay_rate": 0.0005},   # Very slow decay; pin essential entries
    "Relationship": {"stable": True, "decay_rate": 0.01},
    "Context": {"stable": False, "decay_rate": 0.05},
    "Event": {"stable": False, "decay_rate": 0.03},
    "Learning": {"stable": True, "decay_rate": 0.0},
    "Observation": {"stable": False, "decay_rate": 0.02},
    "Artifact": {"stable": True, "decay_rate": 0.0},
    "Error": {"stable": True, "decay_rate": 0.0}
}

class MemantoMemory:
    def __init__(self, memory_file: str = "data/memanto_memory.json", cache_file: Optional[str] = None):
        _load_env_manually()
        self.memory_file = memory_file
        os.makedirs(os.path.dirname(self.memory_file) if os.path.dirname(self.memory_file) else "data", exist_ok=True)
        self.memories: List[Dict[str, Any]] = []
        self._load_memories()

        # Vector embedding cache setup (per-item hash -> vector)
        self.cache_file = cache_file or os.path.join(
            os.path.dirname(self.memory_file) if os.path.dirname(self.memory_file) else "data",
            "embedding_cache.json"
        )
        self.cache: Dict[str, List[float]] = {}
        self._load_cache()

        # Lazy genai client initialization (only created on first LLM/embedding call
        # so offline ops like `remember --category Event` stay fast and quiet).
        self.api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.use_vertex = os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "False").lower() == "true"
        self.model_name = os.getenv("MEMANTO_MODEL", "gemini-3.5-flash")
        self.embedding_model = "gemini-embedding-2"
        self._client = None
        self._client_initialized = False

    @property
    def client(self):
        if self._client_initialized:
            return self._client
        self._client_initialized = True
        try:
            if self.api_key:
                self._client = genai.Client(api_key=self.api_key)
                print("[Memanto] Initialized Gemini AI Studio Client (Key present)")
            else:
                vertex_project = os.getenv("VERTEX_PROJECT_ID", "")
                if vertex_project and vertex_project != "your-vertex-project-id":
                    self._client = genai.Client(
                        vertexai=True,
                        project=vertex_project,
                        location=os.getenv("VERTEX_LOCATION", "us-central1")
                    )
                    print(f"[Memanto] Initialized Gemini Vertex AI Client (Keyless/ADC) on project: {vertex_project}")
                else:
                    print(
                        "[Memanto] WARNING: no GEMINI_API_KEY and no VERTEX_PROJECT_ID set — "
                        "LLM/embedding calls skipped (conflict check disabled, recall uses keyword fallback). "
                        "Provide the key via ~/.gemini/.env (if running in a sandbox, ~/.config/ may be hidden)."
                    )
                    self._client = None
        except Exception as e:
            self._client = None
            print(f"[Memanto] Initialization failed or delayed: {e}")
        return self._client

    def _hash_text(self, text: str) -> str:
        """Computes deterministic SHA256 hash of normalized text for embedding cache key."""
        return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()

    def _load_cache(self):
        """Loads vector cache from disk if available."""
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, "r") as f:
                    self.cache = json.load(f)
            except Exception as e:
                print(f"[Memanto] Error loading embedding cache: {e}")
                self.cache = {}
        else:
            self.cache = {}

    def _save_cache(self):
        """Atomically persists active memory vector embeddings to disk, pruning obsolete entries."""
        try:
            active_hashes = {
                self._hash_text(m["text"])
                for m in self.memories
                if not m.get("superseded_by") and m.get("confidence", 0.0) > 0
            }
            if self.memories:
                self.cache = {h: vec for h, vec in self.cache.items() if h in active_hashes}

            cache_dir = os.path.dirname(self.cache_file) or "."
            os.makedirs(cache_dir, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=cache_dir, delete=False, suffix=".tmp") as tf:
                json.dump(self.cache, tf)
                tf.flush()
                os.fsync(tf.fileno())
                tmp_name = tf.name
            os.replace(tmp_name, self.cache_file)
        except Exception as e:
            print(f"[Memanto] Error writing embedding cache: {e}")

    def _ensure_embedded(self, texts: List[str], verbose: bool = True) -> None:
        """Ensures that all given texts have cached embeddings.
        Batches missing items into chunks <= 100, sleeps ~65s between chunks
        to respect the 100 items/min Gemini free-tier rate limit, retries on 429
        up to 2 times, and atomically persists to disk."""
        if not self.client:
            print("[Memanto] WARNING: no LLM client — entry stored WITHOUT a vector; semantic recall will miss it.")
            return
        if not texts:
            return

        missing_items = []
        seen = set()
        for t in texts:
            h = self._hash_text(t)
            if h not in self.cache and h not in seen:
                seen.add(h)
                missing_items.append((h, t))

        if not missing_items:
            return

        for chunk_start in range(0, len(missing_items), 100):
            if chunk_start > 0:
                if verbose:
                    print(f"[Memanto] Rate-limit pacing: sleeping 65s before embedding chunk {chunk_start // 100 + 1}...")
                time.sleep(65)

            chunk = missing_items[chunk_start:chunk_start + 100]
            chunk_hashes = [item[0] for item in chunk]
            chunk_texts = [item[1] for item in chunk]

            resp = None
            for attempt in range(3):
                try:
                    resp = self.client.models.embed_content(
                        model=self.embedding_model,
                        contents=[types.Content(parts=[types.Part(text=t)]) for t in chunk_texts]
                    )
                    break
                except Exception as err:
                    err_str = str(err)
                    if ("429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower()) and attempt < 2:
                        if verbose:
                            print(f"[Memanto] 429 quota hit (attempt {attempt+1}/3). Retrying in 65s...")
                        time.sleep(65)
                    else:
                        raise err

            if resp and resp.embeddings:
                for h, emb in zip(chunk_hashes, resp.embeddings):
                    self.cache[h] = emb.values
                self._save_cache()

    def warmup_cache(self, verbose: bool = True) -> int:
        """Precomputes embeddings for all active memories that lack cache entries.
        Returns the NET change in cached vectors: newly embedded items minus the
        stale hashes pruned by _save_cache, so a negative value means pruning
        outweighed new embeddings (it is not an "items embedded" counter)."""
        if not self.client:
            return 0
        active_memories = [
            m for m in self.memories
            if not m.get("superseded_by") and m.get("confidence", 0.0) >= 0.05
        ]
        active_texts = [m["text"] for m in active_memories]
        before_count = len(self.cache)
        self._ensure_embedded(active_texts, verbose=verbose)
        return len(self.cache) - before_count

    def _load_memories(self):
        """Loads memory instances from disk and applies decay calculations."""
        if os.path.exists(self.memory_file):
            try:
                with open(self.memory_file, "r") as f:
                    self.memories = json.load(f)
                self._apply_temporal_decay()
            except Exception as e:
                print(f"[Memanto] Error loading memory file: {e}")
                self.memories = []

    def _save_memories(self):
        """Persists active memory states to disk."""
        try:
            with open(self.memory_file, "w") as f:
                json.dump(self.memories, f, indent=2)
        except Exception as e:
            print(f"[Memanto] Error writing memory file: {e}")

    def _apply_temporal_decay(self):
        """Calculates and applies confidence decay based on elapsed time.
        Pinned entries are immune to decay.

        Idempotent: decay is applied only for the time since the last
        calculation (`last_decayed_at`, falling back to `created_at`), so
        repeated loads in the same second no longer re-apply the full period
        factor — decay advances per elapsed time, not per call."""
        now = datetime.datetime.now()
        updated = False
        for item in self.memories:
            if item.get("pinned") or item.get("superseded_by") or item.get("confidence", 0.0) <= 0.0:
                continue

            ts = item.get("last_decayed_at") or item["created_at"]
            try:
                reference = datetime.datetime.fromisoformat(ts)
            except (TypeError, ValueError):
                reference = datetime.datetime.now()
            if reference.tzinfo is not None:
                reference = reference.replace(tzinfo=None)
            days_elapsed = (now - reference).total_seconds() / (24 * 3600)

            category = item.get("category", "Context")
            decay_rate = MEMANTO_CATEGORIES.get(category, {}).get("decay_rate", 0.02)

            if decay_rate > 0.0 and days_elapsed > 0.5:
                # Exponential decay formula
                original_confidence = item.get("confidence", 1.0)
                new_confidence = original_confidence * math.exp(-decay_rate * days_elapsed)

                # Minimum threshold
                if new_confidence < 0.05:
                    new_confidence = 0.0

                if abs(original_confidence - new_confidence) > 0.01:
                    item["confidence"] = round(new_confidence, 3)
                    item["last_decayed_at"] = now.isoformat()
                    updated = True

        if updated:
            self._save_memories()

    def detect_conflicts(self, new_text: str, category: str) -> Optional[str]:
        """Scans existing active memories of the same category for semantic contradictions (single batched LLM call)."""
        if category not in ["Decision", "Preference", "Fact", "Instruction"]:
            return None # Static categories are checked; transient events/contexts are not

        active_memories = [
            m for m in self.memories 
            if m["category"] == category 
            and not m.get("superseded_by") 
            and m.get("confidence", 0.0) > 0.3
        ]

        if not active_memories or not self.client:
            return None

        listing = "\n".join(f'M{i + 1}: "{m["text"]}"' for i, m in enumerate(active_memories))
        prompt = f"""
        You are the core conflict-detection subsystem of the Memanto Sovereign Active Memory layer.
        Compare a newly proposed memory against a numbered list of existing memories in the '{category}' category.

        [Existing Memories]
        {listing}

        [Newly Proposed Memory]
        "{new_text}"

        Determine for each existing memory whether the proposed memory:
        - CONTRADICTS: directly conflicts or negates the existing one.
        - UPDATES: is a direct update, refinement, or revision of the existing one (e.g. changing version numbers, status updates).
        - COMPATIBLE: complementary or completely independent.

        Respond with EXACTLY one token: "NONE" if every existing memory is COMPATIBLE,
        otherwise "<label> <RELATION>" (e.g. "M3 UPDATES") for the FIRST conflicting memory.
        Do not output any other character or explanation.
        """
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
                
            # Thought Signatures Compliance: Extract text safely
            parts = response.candidates[0].content.parts if response.candidates else []
            text_part = next((p.text for p in parts if p.text), "")
            decision = text_part.strip().upper() if text_part else ""

            if decision and decision != "NONE":
                tokens = decision.replace(":", " ").split()
                label = next((t for t in tokens if re.fullmatch(r"M\d+", t)), None)
                relation = next((t for t in tokens if t in ("CONTRADICTS", "UPDATES")), "UPDATES")
                match = re.fullmatch(r"M(\d+)", label) if label else None
                if match and 1 <= int(match.group(1)) <= len(active_memories):
                    old_memory = active_memories[int(match.group(1)) - 1]
                    print(f"🧠 [Conflict Detector] New memory in '{category}' {relation} existing memory: '{old_memory['text']}'")
                    return old_memory["id"]
        except Exception as e:
            msg = str(e)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                print("[Conflict Detector] Skipped: Gemini API quota exhausted (429). Entry stored WITHOUT conflict check.")
            else:
                print(f"[Conflict Detector] Contradiction check failed: {e}")
        return None

    # ─── Update / Forget ─────────────────────────────────────────────────────
    def update_memory(self, memory_id: str, text: str) -> bool:
        """Replace the text of an existing memory entry."""
        for item in self.memories:
            if item["id"] == memory_id:
                item["text"] = text
                item["last_updated"] = datetime.datetime.now().isoformat()
                self._save_memories()
                return True
        return False

    def forget_memory(self, memory_id: str) -> bool:
        """Soft-delete a memory entry (excluded from recall/prime; kept in store as history)."""
        for item in self.memories:
            if item["id"] == memory_id:
                item["superseded_by"] = "manual-forget"
                item["pinned"] = False
                self._save_memories()
                return True
        return False

    # ─── Pin / Unpin ────────────────────────────────────────────────────────
    def pin_memory(self, memory_id: str) -> bool:
        """Pin a memory entry — confidence becomes permanent (no decay)."""
        for item in self.memories:
            if item["id"] == memory_id:
                item["pinned"] = True
                self._save_memories()
                return True
        return False

    def unpin_memory(self, memory_id: str) -> bool:
        """Unpin a memory entry — decay resumes from current confidence."""
        for item in self.memories:
            if item["id"] == memory_id:
                item["pinned"] = False
                item["last_decayed_at"] = datetime.datetime.now().isoformat()
                self._save_memories()
                return True
        return False

    # ─── Core Primitive 1: REMEMBER ──────────────────────────────────────────
    def remember(
        self, 
        text: str, 
        category: str, 
        confidence: float = 1.0, 
        source: str = "agent", 
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """Stores a new memory. Resolves semantic contradictions pro-actively."""
        if category not in MEMANTO_CATEGORIES:
            raise ValueError(f"Invalid Memanto Category. Must be one of: {list(MEMANTO_CATEGORIES.keys())}")
            
        memory_id = str(uuid.uuid4())
        timestamp = datetime.datetime.now().isoformat()
        
        # Conflict detection & resolution step
        conflict_id = self.detect_conflicts(text, category)
        if conflict_id:
            # Supersede the old memory
            for item in self.memories:
                if item["id"] == conflict_id:
                    item["superseded_by"] = memory_id
                    item["confidence"] = 0.0
                    print(f"Superseding older memory {conflict_id} with new memory {memory_id}")
        
        new_memory = {
            "id": memory_id,
            "text": text,
            "category": category,
            "confidence": round(confidence, 3),
            "source": source,
            "created_at": timestamp,
            "last_accessed": timestamp,
            "access_count": 0,
            "metadata": metadata or {},
            "superseded_by": None,
            "pinned": False
        }
        
        self.memories.append(new_memory)
        self._save_memories()
        return memory_id

    # ─── Core Primitive 2: RECALL ────────────────────────────────────────────
    def recall(
        self, 
        query: str, 
        category: Optional[str] = None, 
        min_confidence: float = 0.05, 
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """Queries memory. Uses a hybrid embedding/text similarity engine with confidence-weighting."""
        self._apply_temporal_decay()
        
        # Filter active and relevant items
        candidates = [
            m for m in self.memories 
            if not m.get("superseded_by") 
            and m.get("confidence", 0.0) >= min_confidence
        ]
        
        if category:
            candidates = [c for c in candidates if c["category"] == category]
            
        if not candidates:
            return []

        # 1. Primary Vector Cosine Similarity
        # Empty query = "give recent items": embedding is then pointless (and a 400 from the API),
        # so go straight to the keyword/recency fallback.
        scores = []
        if query and query.strip() and self.client:
            try:
                candidate_texts = [c["text"] for c in candidates]
                candidate_hashes = [self._hash_text(t) for t in candidate_texts]

                # Ensure candidate embeddings are in cache (pacing + retries)
                self._ensure_embedded(candidate_texts)

                # Verify all candidate hashes are in cache
                if not all(h in self.cache for h in candidate_hashes):
                    raise RuntimeError("Incomplete candidate embeddings in cache")

                candidate_vectors = [self.cache[h] for h in candidate_hashes]

                # Embed query (exactly 1 API call per recall!)
                query_emb = self.client.models.embed_content(
                    model=self.embedding_model,
                    contents=query
                )
                query_vec = query_emb.embeddings[0].values

                for idx, item in enumerate(candidates):
                    emb_vec = candidate_vectors[idx]
                    # Compute Cosine similarity
                    dot_product = sum(q * e for q, e in zip(query_vec, emb_vec))
                    norm_q = math.sqrt(sum(q * q for q in query_vec))
                    norm_e = math.sqrt(sum(e * e for e in emb_vec))
                    similarity = dot_product / (norm_q * norm_e) if norm_q and norm_e else 0.0

                    # Weight score by memory confidence
                    final_score = similarity * item.get("confidence", 1.0)
                    scores.append((final_score, item))
            except Exception as e:
                print(f"[Memanto] Vector recall failed ({e}). Falling back to keyword overlap...")
                scores = []

        # 2. Fallback: Keyword Overlap scoring if embeddings fail or are missing
        if not scores:
            query_words = set(query.lower().split())
            for item in candidates:
                item_words = set(item["text"].lower().split())
                overlap = len(query_words.intersection(item_words))
                union = len(query_words.union(item_words))
                jaccard = overlap / union if union > 0 else 0.0
                
                # Confidence multiplier
                final_score = jaccard * item.get("confidence", 1.0)
                scores.append((final_score, item))

        # Sort and return top candidates
        scores.sort(key=lambda x: x[0], reverse=True)
        results = []
        now_str = datetime.datetime.now().isoformat()
        
        for score, item in scores[:limit]:
            # Update access statistics
            item["last_accessed"] = now_str
            item["access_count"] = item.get("access_count", 0) + 1
            item_copy = item.copy()
            item_copy["relevance_score"] = round(score, 4)
            results.append(item_copy)
            
        self._save_memories()
        return results

    # ─── Core Primitive 3: ANSWER ────────────────────────────────────────────
    def answer(self, query: str, category: Optional[str] = None) -> str:
        """Generates a query response fully grounded in recalled memory context."""
        recalled = self.recall(query, category=category, limit=6)
        
        if not recalled:
            return "No relevant memories found to answer this query."
            
        if not self.client:
            # Fallback simple list
            summary = "\n".join([f"- [{m['category']}] {m['text']} (Confidence: {m['confidence']})" for m in recalled])
            return f"Answer grounded in flat memories:\n{summary}"

        context_str = ""
        for idx, m in enumerate(recalled):
            context_str += f"[{idx+1}] Category: {m['category']} | Confidence: {m['confidence']} | Text: {m['text']}\n"

        prompt = f"""
        You are the answer synthesis module of the Memanto Sovereign Active Memory layer.
        Answer the following user query directly and ONLY using the retrieved context from the agent's memory.

        RULES:
        1. Be completely factual. Do not synthesize or assume details outside of the memory entries.
        2. Reference the source categories when helpful.
        3. If the memory contains contradictory information or updates, explain it using the context provided.
        4. If the retrieved memory is not relevant to the query, state: "No relevant memories found."

        [Recalled Memories]
        {context_str}

        [User Query]
        "{query}"

        Response:
        """
        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=prompt
            )
            # Thought Signatures Safe Extract
            parts = response.candidates[0].content.parts if response.candidates else []
            text_part = next((p.text for p in parts if p.text), "")
            return text_part.strip() if text_part else (response.text.strip() if response.text else "No response generated.")
        except Exception as e:
            return f"Error synthesizing answer from memory: {e}"
