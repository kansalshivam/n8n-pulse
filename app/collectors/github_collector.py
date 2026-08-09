"""
GitHub Search API collector.
"""
import logging
import time
from typing import Any, Dict, List
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

SEARCH_QUERIES = [
    "n8n workflow in:name,description",
    "n8n automation in:name,description",
    "n8n template in:name,description",
]

def collect_github_repos() -> List[Dict[str, Any]]:
    """Collects GitHub repositories based on configured search queries."""
    results = []
    seen_repos = set()
    
    headers = {
        "Accept": "application/vnd.github+json"
    }
    
    token = getattr(settings, 'GITHUB_TOKEN', None)
    if token:
        headers["Authorization"] = f"Bearer {token}"
        
    sleep_time = 2.0 if token else 6.0  # Per PROJECT_CONTEXT.md §9.1: 30/min auth → ≥2s; 10/min unauth → ≥6s
    
    with httpx.Client(headers=headers, timeout=10.0) as client:
        for query in SEARCH_QUERIES:
            try:
                url = f"https://api.github.com/search/repositories?q={query}&sort=stars&order=desc&per_page=100"
                response = client.get(url)
                response.raise_for_status()
                data = response.json()
                
                for item in data.get('items', []):
                    full_name = item.get('full_name')
                    
                    if not full_name or full_name in seen_repos:
                        continue
                        
                    seen_repos.add(full_name)
                    
                    results.append({
                        'platform': 'github',
                        'platform_id': full_name,
                        'name': item.get('name', ''),
                        'description': item.get('description', ''),
                        'stars': item.get('stargazers_count'),
                        'forks': item.get('forks_count'),
                        'source_url': item.get('html_url', ''),
                        'country': None,
                        'country_inferred': True,
                        'country_basis': 'not_available'
                    })
            except Exception as e:
                logger.error(f"Error executing GitHub search query '{query}': {e}")
            finally:
                time.sleep(sleep_time)
                
    return results
