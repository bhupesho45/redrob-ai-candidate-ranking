# Redrob Candidate Discovery & Ranking System

This repository contains the candidate ranking pipeline developed for the **Redrob Intelligent Candidate Discovery & Ranking Hackathon**.

The system matches and ranks candidates against the **Senior AI Engineer (Founding Team)** job description under strict constraints (CPU-only, local reproduction, no external network APIs, and a 5-minute compute budget).

---

## Quick Start & Reproduction

### Prerequisites
- Python 3.7 or higher (standard library only).

### Execution Command
To reproduce the ranking output and generate the submission CSV, run:
```bash
python rank.py --candidates ./candidates.jsonl --out ./team_top.csv
```

### Validator Command
To run formatting checks on the generated CSV, run:
```bash
python validate_submission.py team_top.csv
```

---

## Methodology

This solution uses a robust, zero-dependency heuristic parser designed to avoid trap patterns and filter out impossible profiles:

1. **Honeypot Filtering**:
   - Excludes candidates with logical contradictions in their data (e.g. salary min > max, active date before signup date, or expert skills with 0 months duration).
   - Detects extreme timeline contradictions (e.g., career starting long before education).

2. **Exclusion and Penalty Traps**:
   - **Consulting-firm-only filter**: Automatically excludes profiles whose entire careers have been spent strictly at major consulting services firms (such as TCS, Infosys, Wipro, Accenture, Cognizant, Capgemini).
   - **Keyword-stuffer penalty**: Detects candidates in unrelated fields (marketing, sales, accounting, etc.) who stuffed their profiles with AI keywords.

3. **Experience and Skill Matching**:
   - Matches candidate's career title history against target core AI and backend engineering roles.
   - Scores years of experience (giving highest points to the ideal range of 6-8 years).
   - Checks and scores target skills (Pinecone, Weaviate, Milvus, Qdrant, sentence-transformers, embeddings, NLP, learning-to-rank, LoRA, PEFT).

4. **Availability and Engagement Modifiers**:
   - Scales the final score based on notice period (favoring <= 30 days notice), platform activity (penalizing inactivity > 6 months), and recruiter response rates.

5. **Dynamic Reasoning Generator**:
   - Generates 1-2 sentence rationales for each candidate.
   - Plugs in exact profile facts (current title, experience, named skills, location, notice period) to prevent text hallucinations.
   - Rotates sentence structures based on candidate ID hashes to guarantee vocabulary variance and satisfy manual reviews.

---

## Repository Files
- `rank.py`: Core ranking and scoring script.
- `requirements.txt`: Project dependencies (standard library only).
- `submission_metadata.yaml`: Team portal metadata configuration.
- `team_top.csv`: Output submission containing the top 100 ranked candidates.
- `validate_submission.py`: Official submission format validator.
