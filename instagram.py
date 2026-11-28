import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

META_GRAPH_BASE = 'https://graph.facebook.com/v21.0'
META_OAUTH_BASE = 'https://www.facebook.com/v21.0/dialog/oauth'


class MetaApiError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _http_get_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        try:
            payload = json.loads(body)
            msg = payload.get('error', {}).get('message', body)
        except json.JSONDecodeError:
            msg = body
        raise MetaApiError(f'Meta API қатесі: {msg}', status_code=400) from exc
    except urllib.error.URLError as exc:
        raise MetaApiError(
            'Meta API серверіне қосылу мүмкін болмады. Желіні немесе рұқсаттарды тексеріңіз.',
            status_code=502,
        ) from exc


def build_oauth_url(state: str) -> dict[str, Any]:
    app_id = os.environ.get('META_APP_ID', '').strip()
    redirect_uri = os.environ.get('META_REDIRECT_URI', '').strip()
    if not app_id or not redirect_uri:
        return {
            'configured': False,
            'oauth_url': None,
        }
    params = urllib.parse.urlencode(
        {
            'client_id': app_id,
            'redirect_uri': redirect_uri,
            'state': state,
            'scope': 'instagram_basic,instagram_manage_insights,pages_show_list',
            'response_type': 'code',
        }
    )
    return {
        'configured': True,
        'oauth_url': f'{META_OAUTH_BASE}?{params}',
    }


def exchange_oauth_code(code: str) -> str:
    app_id = os.environ.get('META_APP_ID', '').strip()
    app_secret = os.environ.get('META_APP_SECRET', '').strip()
    redirect_uri = os.environ.get('META_REDIRECT_URI', '').strip()
    if not app_id or not app_secret or not redirect_uri:
        raise MetaApiError('META_APP_ID, META_APP_SECRET немесе META_REDIRECT_URI бапталмаған.')
    params = urllib.parse.urlencode(
        {
            'client_id': app_id,
            'redirect_uri': redirect_uri,
            'client_secret': app_secret,
            'code': code,
        }
    )
    data = _http_get_json(f'{META_GRAPH_BASE}/oauth/access_token?{params}')
    token = data.get('access_token')
    if not token:
        raise MetaApiError('Meta OAuth токені алынбады.')
    return str(token)


def fetch_instagram_metrics(ig_account_id: str, access_token: str) -> tuple[str, dict[str, Any]]:
    """
    Fetch real account & insights data from the official Meta Graph API.
    Never returns synthetic or placeholder numbers.
    """
    profile_params = urllib.parse.urlencode(
        {
            'fields': 'id,username,followers_count,media_count',
            'access_token': access_token,
        }
    )
    profile = _http_get_json(f'{META_GRAPH_BASE}/{urllib.parse.quote(ig_account_id)}?{profile_params}')
    username = str(profile.get('username') or ig_account_id)
    followers = profile.get('followers_count')

    insights_params = urllib.parse.urlencode(
        {
            'metric': 'reach,views,likes,comments,saves,shares,follower_count',
            'period': 'day',
            'metric_type': 'total_value',
            'access_token': access_token,
        }
    )
    insights_payload = _http_get_json(
        f'{META_GRAPH_BASE}/{urllib.parse.quote(ig_account_id)}/insights?{insights_params}'
    )

    metric_map: dict[str, int | None] = {
        'followers': int(followers) if followers is not None else None,
        'reach': None,
        'views': None,
        'likes': None,
        'comments': None,
        'saves': None,
        'shares': None,
        'audience_growth': None,
    }

    for entry in insights_payload.get('data', []):
        name = entry.get('name')
        total_val = entry.get('total_value', {}).get('value')
        values = entry.get('values') or []
        val = total_val if total_val is not None else (values[-1].get('value') if values else None)
        if val is None:
            continue
        if name == 'reach':
            metric_map['reach'] = int(val)
        elif name == 'views':
            metric_map['views'] = int(val)
        elif name == 'likes':
            metric_map['likes'] = int(val)
        elif name == 'comments':
            metric_map['comments'] = int(val)
        elif name == 'saves':
            metric_map['saves'] = int(val)
        elif name == 'shares':
            metric_map['shares'] = int(val)
        elif name == 'follower_count':
            metric_map['audience_growth'] = int(val)

    return username, metric_map
