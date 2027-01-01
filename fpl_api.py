"""Read-only public FPL client; no credentials, no automated account changes."""
import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from datetime import datetime, timezone

BASE = 'https://fantasy.premierleague.com/api/'
class FPLAPIError(RuntimeError): pass

def get_json(path):
    try:
        req = Request(BASE + path.lstrip('/'), headers={'User-Agent':'Mozilla/5.0 FPL-Manager/1.7', 'Accept':'application/json'})
        with urlopen(req, timeout=15) as response:
            return json.load(response)
    except (URLError, HTTPError, TimeoutError, ValueError, OSError) as exc:
        raise FPLAPIError(f'FPL API tidak dapat diakses ({path}). {exc}') from exc

def load_data():
    bootstrap, fixtures = get_json('bootstrap-static/'), get_json('fixtures/')
    if not isinstance(bootstrap, dict) or not bootstrap.get('elements') or not isinstance(fixtures, list):
        raise FPLAPIError('Format data FPL tidak dikenal.')
    return bootstrap, fixtures, datetime.now(timezone.utc).isoformat()

def player_history(player_id):
    return get_json(f'element-summary/{int(player_id)}/')

def team_snapshot(team_id, gw):
    return get_json(f'entry/{int(team_id)}/'), get_json(f'entry/{int(team_id)}/event/{int(gw)}/picks/')
