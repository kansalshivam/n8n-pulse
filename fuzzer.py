import urllib.request
import urllib.parse
import urllib.error

urls = [
    "http://127.0.0.1:8000/workflows?platform=" + urllib.parse.quote("youtube' OR '1'='1"),
    "http://127.0.0.1:8000/workflows?platform=" + urllib.parse.quote("<script>alert(1)</script>"),
    "http://127.0.0.1:8000/workflows?platform=" + ("a"*100000),
    "http://127.0.0.1:8000/workflows?platform=" + urllib.parse.quote("../../../etc/passwd"),
    "http://127.0.0.1:8000/workflows?limit=-1",
    "http://127.0.0.1:8000/workflows?limit=0",
    "http://127.0.0.1:8000/workflows?limit=99999999999999999999",
    "http://127.0.0.1:8000/workflows?limit=abc",
    "http://127.0.0.1:8000/workflows?limit=3.5"
]

for i, u in enumerate(urls):
    print(f"Testing {i}...")
    try:
        r = urllib.request.urlopen(u)
        print(f"Success: {r.status}")
    except urllib.error.HTTPError as e:
        print(f"Error {e.code}: {e.read().decode('utf-8')[:200]}")
    except Exception as e:
        print(f"Other Error: {e}")
