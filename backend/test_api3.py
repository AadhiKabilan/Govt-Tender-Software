import urllib.request
import json

# Test manufacturers endpoint
print("=== Manufacturers ===")
resp = urllib.request.urlopen('http://localhost:8000/api/manufacturers')
data = json.loads(resp.read().decode())
print(f"Total: {data['total']}")
for m in data['items'][:3]:
    print(f"  {m['id']}: {m['name'][:50]}...")

# Test products endpoint with manufacturer_id filter
print("\n=== Products (with manufacturer_id filter) ===")
resp = urllib.request.urlopen('http://localhost:8000/api/manufacturers/products?manufacturer_id=1')
data = json.loads(resp.read().decode())
print(f"Total: {data['total']}")
for p in data['items'][:3]:
    print(f"  {p['id']}: {p['name']} (mfg: {p.get('manufacturer_name', 'N/A')})")

# Test users endpoint
print("\n=== Users ===")
resp = urllib.request.urlopen('http://localhost:8000/api/users')
data = json.loads(resp.read().decode())
print(f"Total: {data['total']}")
for u in data['items']:
    print(f"  {u['id']}: {u['username']} ({u['role']})")

# Test tender sources
print("\n=== Tender Sources ===")
resp = urllib.request.urlopen('http://localhost:8000/api/scrapers/sources')
data = json.loads(resp.read().decode())
for s in data:
    print(f"  {s['id']}: {s['name']} - {s['url']}")

# Test tenders endpoint
print("\n=== Tenders ===")
resp = urllib.request.urlopen('http://localhost:8000/api/tenders?page_size=3')
data = json.loads(resp.read().decode())
print(f"Total: {data['total']}")
for t in data['items']:
    print(f"  {t['id']}: {t['title'][:50]}... ({t['status']})")

# Test inventory endpoint
print("\n=== Inventory ===")
resp = urllib.request.urlopen('http://localhost:8000/api/inventory?page_size=3')
data = json.loads(resp.read().decode())
print(f"Total: {data['total']}")
for i in data['items']:
    print(f"  {i['id']}: {i['name']} (mfg: {i.get('manufacturer_name', 'N/A')})")