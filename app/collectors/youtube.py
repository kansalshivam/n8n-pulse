"""
YouTube Data API v3 collector.
"""
import logging
import time
from typing import Any, Dict, List
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import httplib2
from app.config import settings

logger = logging.getLogger(__name__)

SEARCH_QUERIES = [
    {"q": "n8n workflow tutorial", "regionCode": "US", "order": "viewCount"},
    {"q": "n8n workflow tutorial", "regionCode": "IN", "order": "viewCount"},
    {"q": "n8n automation", "regionCode": "US", "order": "viewCount"},
    {"q": "n8n automation", "regionCode": "IN", "order": "viewCount"},
    {"q": "n8n AI agent", "regionCode": "US", "order": "relevance"},
    {"q": "n8n AI agent", "regionCode": "IN", "order": "relevance"},
    {"q": "n8n gmail automation", "regionCode": "US", "order": "relevance"},
    {"q": "n8n slack integration", "regionCode": "US", "order": "relevance"},
    {"q": "n8n google sheets", "regionCode": "US", "order": "relevance"},
    {"q": "n8n webhook tutorial", "regionCode": "US", "order": "relevance"},
    {"q": "n8n openai", "regionCode": "US", "order": "relevance"},
    {"q": "n8n tutorial", "regionCode": "IN", "order": "relevance"},
    {"q": "n8n whatsapp", "regionCode": "IN", "order": "relevance"},
]

def _backoff_call(request: Any, max_attempts: int = 5) -> Any:
    """Helper for exponential retry on 403/429."""
    for attempt in range(max_attempts):
        try:
            return request.execute()
        except HttpError as e:
            if e.resp.status in [403, 429] and attempt < max_attempts - 1:
                sleep_time = (2 ** attempt) + 1
                logger.warning(f"Rate limited or forbidden. Sleeping for {sleep_time}s. Attempt {attempt + 1}/{max_attempts}")
                time.sleep(sleep_time)
            else:
                raise

def collect_youtube_videos() -> List[Dict[str, Any]]:
    """Collects YouTube videos based on configured search queries."""
    if not settings.YOUTUBE_API_KEY:
        logger.warning("YOUTUBE_API_KEY is not set. Skipping YouTube collection.")
        return []

    try:
        http = httplib2.Http(timeout=15)
        youtube = build('youtube', 'v3', developerKey=settings.YOUTUBE_API_KEY, http=http)
    except Exception as e:
        logger.error(f"Failed to build YouTube service: {e}")
        return []

    # Map of video_id to set of region codes
    video_regions_map = {}

    for query in SEARCH_QUERIES:
        try:
            request = youtube.search().list(part='id', type='video', maxResults=25, **query)
            response = _backoff_call(request)
            for item in response.get('items', []):
                video_id = item['id'].get('videoId')
                if video_id:
                    if video_id not in video_regions_map:
                        video_regions_map[video_id] = set()
                    video_regions_map[video_id].add(query['regionCode'])
        except Exception as e:
            logger.error(f"Error executing YouTube search query '{query}': {e}")
            continue

    all_video_ids = list(video_regions_map.keys())
    results = []

    # Batch fetch stats, 50 at a time
    for i in range(0, len(all_video_ids), 50):
        batch_ids = all_video_ids[i:i+50]
        try:
            request = youtube.videos().list(part='snippet,statistics', id=','.join(batch_ids))
            response = _backoff_call(request)
        except Exception as e:
            logger.error(f"Error fetching batch of YouTube video stats: {e}")
            continue
            
        for item in response.get('items', []):
            try:
                video_id = item['id']
                snippet = item.get('snippet', {})
                stats = item.get('statistics', {})
                
                title = snippet.get('title', '')
                channel_title = snippet.get('channelTitle', '')
                
                views_raw = stats.get('viewCount')
                likes_raw = stats.get('likeCount')
                comments_raw = stats.get('commentCount')
                
                views = int(views_raw) if views_raw is not None else None
                likes = int(likes_raw) if likes_raw is not None else None
                comments = int(comments_raw) if comments_raw is not None else None
                
                like_to_view_ratio = None
                comment_to_view_ratio = None
                
                if views is not None and views > 0:
                    if likes is not None:
                        like_to_view_ratio = likes / views
                    if comments is not None:
                        comment_to_view_ratio = comments / views
                
                regions = video_regions_map.get(video_id, set())
                
                for region in regions:
                    results.append({
                        'platform': 'youtube',
                        'platform_id': f"{video_id}_{region}",  # Include country to allow separate entries per region
                        'name': title,
                        'description': channel_title,
                        'views': views,
                        'likes': likes,
                        'comments': comments,
                        'like_to_view_ratio': like_to_view_ratio,
                        'comment_to_view_ratio': comment_to_view_ratio,
                        'source_url': f"https://www.youtube.com/watch?v={video_id}",
                        'country': region,
                        'country_inferred': True,
                        'country_basis': 'youtube_regionCode_search'
                    })
            except Exception as e:
                logger.warning(f"Error processing YouTube video item: {e}")
                continue

    return results
