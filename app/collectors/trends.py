"""
Google Trends enrichment via trendspyg.
"""
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

def collect_trends_enrichment(geo_codes: List[str] = None) -> Dict[str, Any]:
    """Collects optional Google Trends enrichment data."""
    if geo_codes is None:
        geo_codes = ['US', 'IN']
        
    results = {}
    
    try:
        from trendspyg import download_google_trends_rss
        
        keywords = ['n8n', 'automation', 'workflow']
        
        for geo in geo_codes:
            geo_results = []
            try:
                # trendspyg returns a list of trend items (dicts or objects).
                # Filter for trends containing 'n8n', 'automation', or 'workflow'.
                
                trends_data = download_google_trends_rss(geo=geo)
                
                if trends_data:
                    for item in trends_data:
                        # Normalize item to dict if it's not
                        item_dict = dict(item) if isinstance(item, dict) else vars(item) if hasattr(item, '__dict__') else {}
                        
                        # We will look in 'title' or 'description' or 'trend' if it exists.
                        title = str(item_dict.get('title', item_dict.get('trend', ''))).lower()
                        desc = str(item_dict.get('description', '')).lower()
                        
                        if any(kw in title or kw in desc for kw in keywords):
                            geo_results.append({
                                'trend': item_dict.get('title', item_dict.get('trend', '')),
                                'traffic': item_dict.get('ht:approx_traffic', item_dict.get('traffic', ''))
                            })
                            
                results[geo] = geo_results
            except Exception as e:
                logger.warning(f"Error fetching trends for geo {geo}: {e}")
                results[geo] = []
                
    except Exception as e:
        logger.warning(f"Failed to collect trends enrichment: {e}")
        return {}
        
    return results
