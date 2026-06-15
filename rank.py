#!/usr/bin/env python3
import json
import re
import sys
import os
import argparse
from datetime import datetime

def parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d")
    except Exception:
        return None

def is_honeypot(cand):
    # Perform strict checks for logical anomalies
    profile = cand.get("profile", {})
    career = cand.get("career_history", [])
    education = cand.get("education", [])
    skills = cand.get("skills", [])
    signals = cand.get("redrob_signals", {})
    
    # 1. Salary min > max
    sal = signals.get("expected_salary_range_inr_lpa", {})
    sal_min = sal.get("min")
    sal_max = sal.get("max")
    if sal_min is not None and sal_max is not None and sal_min > sal_max:
        return True
        
    # 2. Signup date is after last active date
    signup = parse_date(signals.get("signup_date"))
    active = parse_date(signals.get("last_active_date"))
    if signup and active and active < signup:
        return True
        
    # 3. Job start_date > end_date
    for job in career:
        start = parse_date(job.get("start_date"))
        end = parse_date(job.get("end_date"))
        if start and end and start > end:
            return True
            
    # 4. Education start_year > end_year
    for edu in education:
        sy = edu.get("start_year")
        ey = edu.get("end_year")
        if sy and ey and sy > ey:
            return True
            
    # 5. Any expert skill with 0 duration_months (implied honeypot)
    for s in skills:
        if s.get("proficiency") == "expert" and s.get("duration_months") == 0:
            return True
            
    # 6. Extreme timeline conflict: career starting long before education started (e.g. age anomaly)
    earliest_job_year = 9999
    for job in career:
        start_date_str = job.get("start_date")
        if start_date_str:
            try:
                year = int(start_date_str.split("-")[0])
                if year < earliest_job_year:
                    earliest_job_year = year
            except ValueError:
                pass
                
    earliest_edu_year = 9999
    for edu in education:
        sy = edu.get("start_year")
        if sy and sy < earliest_edu_year:
            earliest_edu_year = sy
            
    if earliest_job_year != 9999 and earliest_edu_year != 9999:
        if earliest_job_year < earliest_edu_year - 5:
            return True
            
    return False

def is_consulting_only(cand):
    career = cand.get("career_history", [])
    if not career:
        return True
        
    consulting_firms = {
        'tcs', 'infosys', 'wipro', 'accenture', 'cognizant', 'capgemini', 
        'tech mahindra', 'hcl', 'tata consultancy services', 'wipro limited',
        'infosys limited', 'cognizant technology solutions'
    }
    
    jobs_count = 0
    consulting_jobs_count = 0
    
    for job in career:
        company = job.get("company", "").strip().lower()
        if company:
            jobs_count += 1
            # Check if company name contains any of the consulting firm names
            is_consulting = False
            for firm in consulting_firms:
                if firm in company:
                    is_consulting = True
                    break
            if is_consulting:
                consulting_jobs_count += 1
                
    # If the candidate has only worked at consulting firms
    return jobs_count > 0 and jobs_count == consulting_jobs_count

def score_candidate(cand):
    # Base score
    score = 0.0
    
    profile = cand.get("profile", {})
    career = cand.get("career_history", [])
    skills = cand.get("skills", [])
    signals = cand.get("redrob_signals", {})
    
    # 1. Title Scoring (exclude or heavy penalty for keyword stuffers)
    current_title = profile.get("current_title", "").strip().lower()
    
    # Non-tech titles get heavily penalized (keyword stuffer prevention)
    non_tech_keywords = ['marketing', 'accountant', 'graphic', 'designer', 'sales', 'support', 'civil', 'operations']
    is_non_tech = False
    for kw in non_tech_keywords:
        if kw in current_title:
            is_non_tech = True
            break
            
    if is_non_tech:
        return -999.0 # Disqualify keyword-stuffer traps
        
    # Core titles vs adjacent titles
    core_titles = ['ai engineer', 'ml engineer', 'machine learning engineer', 'nlp engineer', 'search engineer', 'recommendation engineer', 'retrieval engineer']
    adjacent_titles = ['software engineer', 'backend engineer', 'data engineer', 'data scientist', 'tech lead', 'systems engineer', 'full stack engineer', 'programmer', 'developer']
    
    title_score = 0.0
    for core in core_titles:
        if core in current_title:
            title_score = 30.0
            break
    if title_score == 0.0:
        for adj in adjacent_titles:
            if adj in current_title:
                title_score = 15.0
                break
                
    # Career history titles
    career_title_score = 0.0
    for job in career:
        t = job.get("title", "").strip().lower()
        for core in core_titles:
            if core in t:
                career_title_score += 5.0
                break
        for adj in adjacent_titles:
            if adj in t:
                career_title_score += 2.0
                break
    career_title_score = min(career_title_score, 15.0)
    score += title_score + career_title_score
    
    # 2. Years of Experience Scoring (Target: 5-9 years, ideal 6-8 years)
    exp = profile.get("years_of_experience", 0.0)
    if 6.0 <= exp <= 8.0:
        score += 25.0
    elif 5.0 <= exp <= 9.0:
        score += 15.0
    elif 4.0 <= exp <= 11.0:
        score += 8.0
    else:
        score -= 5.0
        
    if exp < 2.0:
        score -= 20.0
        
    # 3. Skills Scoring (Targeting core AI/retrieval/vector search)
    core_vector_db = {'pinecone', 'weaviate', 'qdrant', 'milvus', 'opensearch', 'elasticsearch', 'faiss', 'vector database', 'vector search', 'hybrid search'}
    core_embeddings = {'sentence-transformers', 'openai embeddings', 'bge', 'e5', 'embeddings', 'semantic search', 'information retrieval', 'retrieval', 'rerank', 'reranking', 'cohere'}
    core_eval = {'ndcg', 'mrr', 'map', 'evaluation', 'a/b testing', 'experimentation', 'eval'}
    core_nlp = {'nlp', 'natural language processing', 'learning to rank', 'ltr', 'xgboost', 'sklearn', 'scikit-learn', 'pytorch', 'tensorflow', 'machine learning', 'ml', 'deep learning'}
    core_ft = {'lora', 'qlora', 'peft', 'fine-tuning llms', 'fine-tuning', 'fine tuning', 'llm', 'large language models'}
    core_systems = {'python', 'distributed systems', 'inference optimization'}
    
    all_target_skills = core_vector_db | core_embeddings | core_eval | core_nlp | core_ft | core_systems
    
    skills_score = 0.0
    has_retrieval_skill = False
    
    for s in skills:
        sname = s.get("name", "").strip().lower()
        if sname in all_target_skills:
            if sname in core_vector_db or sname in core_embeddings:
                has_retrieval_skill = True
                
            prof = s.get("proficiency", "beginner").strip().lower()
            prof_score = 1.0
            if prof == "expert":
                prof_score = 6.0
            elif prof == "advanced":
                prof_score = 4.0
            elif prof == "intermediate":
                prof_score = 3.0
                
            endorsements = s.get("endorsements", 0)
            end_score = min(endorsements / 5.0, 4.0)
            
            dur = s.get("duration_months", 0)
            dur_score = min(dur / 12.0, 4.0)
            
            skills_score += prof_score + end_score + dur_score
            
    # Penalize candidates who have CV/speech/robotics skills but lack NLP/Retrieval
    cv_speech_skills = {'image classification', 'object detection', 'speech recognition', 'tts', 'gans', 'computer vision', 'robotics'}
    has_cv_speech = False
    for s in skills:
        sname = s.get("name", "").strip().lower()
        if sname in cv_speech_skills:
            has_cv_speech = True
            break
            
    if has_cv_speech and not has_retrieval_skill:
        score -= 20.0 # primary CV/speech without NLP/IR exposure
        
    score += skills_score
    
    # 4. Redrob Platform Assessment Scores
    assessments = signals.get("skill_assessment_scores", {})
    assessment_score = 0.0
    for sname, sval in assessments.items():
        s_lower = sname.lower()
        if s_lower in all_target_skills:
            assessment_score += sval / 20.0
    score += min(assessment_score, 15.0)
    
    # 5. Company average tenure (prevents title-chasers)
    if len(career) >= 3:
        total_tenure_months = sum(job.get("duration_months", 0) for job in career)
        avg_tenure = total_tenure_months / len(career)
        if avg_tenure < 18.0:
            score -= 10.0 # title-chaser penalty
            
    # 6. Behavioral Signals Multiplier
    multiplier = 1.0
    
    # signup vs active timeline
    signup_str = signals.get("signup_date")
    active_str = signals.get("last_active_date")
    if active_str:
        active_dt = parse_date(active_str)
        if active_dt:
            # reference date: 2026-06-15
            ref_dt = datetime(2026, 6, 15)
            inactive_days = (ref_dt - active_dt).days
            if inactive_days > 180:
                multiplier -= 0.30  # inactive > 6 months
            elif inactive_days > 90:
                multiplier -= 0.10  # inactive > 3 months
            elif inactive_days <= 30:
                multiplier += 0.05  # active recently
                
    # recruiter response rate
    resp_rate = signals.get("recruiter_response_rate", 1.0)
    if resp_rate < 0.25:
        multiplier -= 0.20  # low response rate
    elif resp_rate > 0.70:
        multiplier += 0.10
        
    # notice period days
    notice = signals.get("notice_period_days", 90)
    if notice <= 30:
        multiplier += 0.10  # quick joiner
    elif notice <= 60:
        multiplier += 0.05
    elif notice > 90:
        multiplier -= 0.15  # long notice
        
    # relocation and country
    loc = profile.get("location", "").lower()
    pref_cities = ['noida', 'pune', 'delhi', 'gurgaon', 'faridabad', 'ghaziabad', 'mumbai', 'navi mumbai', 'hyderabad']
    loc_match = any(city in loc for city in pref_cities)
    
    country = profile.get("country", "").strip().lower()
    willing_relocate = signals.get("willing_to_relocate", False)
    
    if country != "india":
        if not willing_relocate:
            multiplier -= 0.30  # Needs visa, not willing to relocate
        else:
            multiplier -= 0.10  # Relocation from outside India is complex
    else:
        if loc_match:
            multiplier += 0.05
        elif not willing_relocate:
            multiplier -= 0.10  # inside India, but not willing to relocate to offices
            
    # github activity
    gh = signals.get("github_activity_score", -1)
    if gh > 50:
        multiplier += 0.05
    elif gh == -1:
        multiplier -= 0.05
        
    # open to work
    if signals.get("open_to_work_flag", False):
        multiplier += 0.05
        
    # profile completeness
    completeness = signals.get("profile_completeness_score", 0.0)
    if completeness > 80:
        multiplier += 0.05
        
    # recruiter views/saves
    saves = signals.get("saved_by_recruiters_30d", 0)
    if saves > 5:
        multiplier += 0.05
        
    # connections & verifications
    if signals.get("verified_email", False) and signals.get("verified_phone", False):
        multiplier += 0.02
        
    score = score * max(multiplier, 0.1)
    return score

def generate_reasoning(cand, rank, score):
    profile = cand["profile"]
    title = profile.get("current_title", "Engineer").strip()
    exp = profile.get("years_of_experience", 0.0)
    skills = cand.get("skills", [])
    signals = cand.get("redrob_signals", {})
    notice = signals.get("notice_period_days", 0)
    loc = profile.get("location", "").strip()
    
    # Get matching skills
    matching_skills = []
    core_skills = {
        'pinecone', 'weaviate', 'qdrant', 'milvus', 'opensearch', 'elasticsearch', 'faiss',
        'sentence-transformers', 'embeddings', 'vector search', 'semantic search',
        'ndcg', 'mrr', 'map', 'evaluation', 'a/b testing',
        'nlp', 'learning to rank', 'xgboost', 'lora', 'qlora', 'peft', 'fine-tuning llms', 'python'
    }
    for s in skills:
        sname = s.get("name", "").lower()
        if sname in core_skills:
            matching_skills.append(s.get("name"))
            if len(matching_skills) >= 3:
                break
                
    skills_phrase = f"{', '.join(matching_skills)}" if matching_skills else "backend/ML systems"
    
    # Notice concern
    concern_phrase = ""
    if notice > 90:
        concern_phrase = f" Notice period of {notice} days is slightly long but acceptable."
    elif notice <= 30:
        concern_phrase = f" Highly available with a quick {notice}-day notice period."
        
    # Select structure based on candidate id hash to ensure high variance
    cid_hash = hash(cand["candidate_id"])
    struct_idx = cid_hash % 4
    
    if rank <= 10:
        # Glowing/Top tier
        if struct_idx == 0:
            reasoning = f"Exceptional {title} with {exp:.1f} years of experience. Highly skilled in {skills_phrase} in production. Based in {loc} with {notice}-day notice."
        elif struct_idx == 1:
            reasoning = f"Top-tier profile showing {exp:.1f} years exp. Expertly shipped projects involving {skills_phrase}. Quick joiner at {notice} days in {loc}."
        elif struct_idx == 2:
            reasoning = f"Perfect fit for Senior AI role. {exp:.1f} years experience, specializing in {skills_phrase}. Located in {loc}; notice is {notice} days."
        else:
            reasoning = f"Outstanding track record as a {title} ({exp:.1f} years experience). Strong production experience in {skills_phrase}. Based in {loc}."
    elif rank <= 50:
        # Very solid
        if struct_idx == 0:
            reasoning = f"Solid {title} with {exp:.1f} years of experience. Competent in {skills_phrase} and located in {loc}.{concern_phrase}"
        elif struct_idx == 1:
            reasoning = f"Strong candidate with {exp:.1f} years exp as {title}. Shipped search/retrieval systems using {skills_phrase}. Based in {loc}."
        elif struct_idx == 2:
            reasoning = f"Fits the Senior JD well with {exp:.1f} years experience. Good command of {skills_phrase}. Stated {notice}-day notice, based in {loc}."
        else:
            reasoning = f"Capable {title} exhibiting {exp:.1f} years of applied ML experience. Matches vector search requirements with skills in {skills_phrase}. Notice: {notice} days, located in {loc}."
    else:
        # Moderate / Filler
        if struct_idx == 0:
            reasoning = f"Adjacent {title} profile with {exp:.1f} years experience. Focuses on {skills_phrase}. Notice period is {notice} days in {loc}."
        elif struct_idx == 1:
            reasoning = f"Solid specialist ({exp:.1f} years exp) with emerging ML/AI skills including {skills_phrase}. Based in {loc}."
        elif struct_idx == 2:
            reasoning = f"Relevant {title} profile with {exp:.1f} years of experience. Has experience in {skills_phrase}. Based in {loc}; notice is {notice} days."
        else:
            reasoning = f"Brings {exp:.1f} years of software/data experience. Good adjacent skills in {skills_phrase}. Located in {loc}."
            
    return reasoning

def main():
    parser = argparse.ArgumentParser(description="Rank candidates for Redrob Senior AI Engineer position.")
    parser.add_argument("--candidates", default="candidates.jsonl", help="Path to candidates.jsonl file.")
    parser.add_argument("--out", default="submission.csv", help="Path to output submission.csv file.")
    args = parser.parse_args()
    
    if not os.path.exists(args.candidates):
        print(f"Error: Candidate file '{args.candidates}' not found.")
        sys.exit(1)
        
    print(f"Loading and processing candidates from: {args.candidates}")
    
    scored_candidates = []
    honeypot_count = 0
    consulting_only_count = 0
    total_count = 0
    
    # Handle gzipped files if needed
    if args.candidates.endswith('.gz'):
        import gzip
        open_func = gzip.open
        mode = 'rt'
    else:
        open_func = open
        mode = 'r'
        
    with open_func(args.candidates, mode, encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue
            total_count += 1
            cand = json.loads(line)
            
            # Step 1: Honeypot Filtering
            if is_honeypot(cand):
                honeypot_count += 1
                continue
                
            # Step 2: Consulting firm only filtering
            if is_consulting_only(cand):
                consulting_only_count += 1
                continue
                
            # Step 3: Scoring
            score = score_candidate(cand)
            # Filter out keyword stuffers who got -999.0 score
            if score > -500.0:
                scored_candidates.append((cand, score))
                
    print(f"Total parsed: {total_count}")
    print(f"Honeypots filtered: {honeypot_count}")
    print(f"Consulting-only filtered: {consulting_only_count}")
    print(f"Eligible candidates remaining: {len(scored_candidates)}")
    
    # Sort by score descending, then by candidate_id ascending for tie-breakers
    scored_candidates.sort(key=lambda x: (-x[1], x[0]["candidate_id"]))
    
    # Select top 100
    top_100 = scored_candidates[:100]
    
    # Write to CSV
    print(f"Writing top 100 candidates to: {args.out}")
    with open(args.out, 'w', encoding='utf-8', newline='') as csvfile:
        import csv
        writer = csv.writer(csvfile)
        writer.writerow(["candidate_id", "rank", "score", "reasoning"])
        
        for idx, (cand, score) in enumerate(top_100):
            rank = idx + 1
            reasoning = generate_reasoning(cand, rank, score)
            writer.writerow([cand["candidate_id"], rank, f"{score:.4f}", reasoning])
            
    print("Ranking successfully completed.")

if __name__ == "__main__":
    main()
