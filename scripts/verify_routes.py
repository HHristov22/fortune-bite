"""Read-only public routing smoke check. No email or mutation requests."""
from urllib.request import urlopen
from urllib.error import HTTPError
from urllib.parse import urljoin
from html.parser import HTMLParser
import json
import sys

base=sys.argv[1]
class Resources(HTMLParser):
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and "src" in attrs:
            assets.add(attrs["src"])
        if tag=="link" and attrs.get("rel")=="stylesheet":
            assets.add(attrs["href"])

assets=set()
for path in ("/","/register","/login","/groups","/api/v1/health","/api/v1/ready","/api/v1/unknown"):
    try:
        response=urlopen(urljoin(base,path),timeout=15)
    except HTTPError as exc:
        response=exc
    assert response.status==(404 if path.endswith("unknown") else 200),(path,response.status)
    if path.startswith("/api"):
        assert "application/json" in response.headers["Content-Type"]
        json.load(response)
    else:
        html=response.read().decode()
        assert 'id="root"' in html
        Resources().feed(html)
    print(path,response.status)
assert assets
for path in sorted(assets):
    with urlopen(urljoin(base,path),timeout=10) as response:
        assert "text/html" not in response.headers["Content-Type"],path
        print(path,response.status)
