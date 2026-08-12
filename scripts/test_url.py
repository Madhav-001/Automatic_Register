"""Quick smoke test for URL conversion logic."""
from app.services.google_sheets import extract_sheet_id, extract_gid, _gviz_csv_url

url = "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit#gid=0"

sheet_id = extract_sheet_id(url)
gid = extract_gid(url)
csv_url = _gviz_csv_url(sheet_id, gid=gid)

print("Sheet ID:", sheet_id)
print("GID     :", gid)
print("CSV URL :", csv_url)
