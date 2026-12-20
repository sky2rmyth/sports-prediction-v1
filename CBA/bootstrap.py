"""One-time CBA historical CSV bootstrap; no API key or authenticated API."""
from __future__ import annotations
import argparse,csv,gzip,hashlib,io,json,re,time,tarfile
from datetime import datetime
from pathlib import Path
from urllib.request import Request,urlopen

SOURCE_PAGE="https://bet-done.com/en/knowledge/databases/basketball/china-china-cba"
CSV_URL=SOURCE_PAGE+"/{year}.csv"
UA="Mozilla/5.0 (compatible; sports-prediction-v1/1.1; one-time-historical-training)"
EXPECTED_MIN={2015:236,2016:391,2017:396,2018:358,2019:457,2020:462,2021:452,2022:424,2023:468,2024:558,2025:330}
ALIASES={
"date":{"date","match_date","datetime","game_date","event_date","日期","比赛日期"},
"home_team":{"home","home_team","hometeam","team_home","team1","host","主队"},
"away_team":{"away","away_team","awayteam","team_away","team2","visitor","客队"},
"home_score":{"home_score","homescore","score_home","score1","team1_score","主队得分"},
"away_score":{"away_score","awayscore","score_away","score2","team2_score","客队得分"},
"score":{"score","result","final_score","final_result","比分"},
"match":{"match","fixture","game","teams","比赛","对阵"},
"home_odds":{"odds_home","home_odds","odds1","1","home_win_odds","home_win_1_closing_odds"},
"away_odds":{"odds_away","away_odds","odds2","2","away_win_odds","away_win_2_closing_odds"}}

def norm(s): return re.sub(r"[^a-z0-9\u4e00-\u9fff]+","_",(s or "").strip().lower()).strip("_")
def parse_date(s):
 s=(s or "").strip()
 for fmt in ("%Y-%m-%d","%Y/%m/%d","%d.%m.%Y","%d/%m/%Y","%Y-%m-%d %H:%M:%S","%d.%m.%Y %H:%M"):
  try:return datetime.strptime(s,fmt).date().isoformat()
  except ValueError:pass
 try:return datetime.fromisoformat(s.replace("Z","+00:00")).date().isoformat()
 except ValueError as e:raise ValueError(f"unrecognized date: {s!r}") from e
def split_pair(s,score=False):
 pattern=r"\s*[:：\-–—]\s*" if score else r"\s+(?:—|–|-|vs\.?|v\.?|:|：)\s+"
 p=re.split(pattern,(s or "").strip(),maxsplit=1,flags=re.I)
 if len(p)!=2 or not all(x.strip() for x in p):raise ValueError(f"cannot split pair: {s!r}")
 return p[0].strip(),p[1].strip()
def parse_csv_bytes(data,year,url):
 text=None
 for enc in ("utf-8-sig","cp1251","latin-1"):
  try:text=data.decode(enc);break
  except UnicodeDecodeError:pass
 dialect=csv.Sniffer().sniff(text[:8192],delimiters=",;\t|")
 reader=csv.DictReader(io.StringIO(text),dialect=dialect)
 if not reader.fieldnames:raise ValueError(f"{year}: missing CSV header")
 mapped={}
 for raw in reader.fieldnames:
  k=norm(raw)
  for target,names in ALIASES.items():
   if k in names or k.replace("_","") in {x.replace("_","") for x in names}:mapped[target]=raw;break
 rows=[]
 for line,raw in enumerate(reader,2):
  v=lambda key:(raw.get(mapped[key]) or "").strip() if key in mapped else ""
  home,away=v("home_team"),v("away_team")
  if (not home or not away) and v("match"):home,away=split_pair(v("match"))
  hs,aws=v("home_score"),v("away_score")
  if (not hs or not aws) and v("score"):hs,aws=split_pair(v("score"),True)
  if not all((v("date"),home,away,hs,aws)):
   if not any(str(x or "").strip() for x in raw.values()):continue
   raise ValueError(f"{year} row {line}: unsupported schema; headers={reader.fieldnames}")
  try:hs,aws=int(float(hs)),int(float(aws))
  except ValueError as e:raise ValueError(f"{year} row {line}: invalid score") from e
  if hs<0 or aws<0 or home.casefold()==away.casefold():raise ValueError(f"{year} row {line}: invalid game")
  rows.append({"source":"Bet-Done CBA season CSV","source_url":url,"season_year":year,"date":parse_date(v("date")),"home_team":home,"away_team":away,"home_score":hs,"away_score":aws,"home_odds_close":v("home_odds"),"away_odds_close":v("away_odds")})
 if not rows:raise ValueError(f"{year}: no completed games parsed")
 return rows
def fetch(url):
 req=Request(url,headers={"User-Agent":UA,"Accept":"text/csv,*/*"})
 with urlopen(req,timeout=45) as r:
  if r.status!=200:raise RuntimeError(f"HTTP {r.status}: {url}")
  return r.read()
def digest(path):
 h=hashlib.sha256()
 with path.open("rb") as f:
  for b in iter(lambda:f.read(1<<20),b""):h.update(b)
 return h.hexdigest()
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--start-year",type=int,default=2015);p.add_argument("--end-year",type=int,default=2025)
 p.add_argument("--output-dir",default="historical_archive/CBA");a=p.parse_args()
 if a.start_year<2015 or a.end_year>2025 or a.end_year<a.start_year:raise ValueError("available seasons: 2015-2025")
 root=Path(a.output_dir);raw=root/"raw";out=root/"normalized";raw.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
 all_rows=[];counts={}
 for year in range(a.start_year,a.end_year+1):
  url=CSV_URL.format(year=year);data=fetch(url);rp=raw/f"cba_{year}.csv";rp.write_bytes(data)
  rows=parse_csv_bytes(data,year,url);minimum=EXPECTED_MIN[year]
  if len(rows)<minimum:raise ValueError(f"{year}: {len(rows)} rows, expected at least {minimum}")
  counts[str(year)]={"rows":len(rows),"expected_minimum":minimum,"raw_sha256":digest(rp),"url":url}
  all_rows.extend(rows);time.sleep(1)
 seen=set()
 for r in all_rows:
  k=(r["date"],r["home_team"].casefold(),r["away_team"].casefold())
  if k in seen:raise ValueError(f"duplicate game: {k}")
  seen.add(k)
 source_rows=sorted(all_rows,key=lambda x:(x["date"],x["home_team"],x["away_team"]))
 excluded_ties=[r for r in source_rows if r["home_score"]==r["away_score"]]
 rows=[r for r in source_rows if r["home_score"]!=r["away_score"]]
 csvpath=out/"completed_games.csv.gz";fields=["source","source_url","season_year","date","home_team","away_team","home_score","away_score","home_odds_close","away_odds_close"]
 with gzip.open(csvpath,"wt",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 excluded_path=out/"excluded_regulation_ties.csv.gz"
 with gzip.open(excluded_path,"wt",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(excluded_ties)
 tarpath=raw/"betdone-cba-season-csvs.tar.gz"
 with tarfile.open(tarpath,"w:gz") as t:
  for rp in sorted(raw.glob("cba_*.csv")):t.add(rp,arcname=rp.name)
 manifest={"source_page":SOURCE_PAGE,"coverage":"2015-2025","retrieved_at_utc":datetime.utcnow().isoformat(timespec="seconds")+"Z","authentication":"none; direct public CSV downloads; no API key","license_note":"Downloadable files are not stated to have an open redistribution license; keep data in private/internal artifacts pending terms review.","season_counts":counts,"source_rows":len(source_rows),"completed_games":len(rows),"excluded_regulation_ties_without_overtime_final":len(excluded_ties),"excluded_file":{"path":str(excluded_path),"bytes":excluded_path.stat().st_size,"sha256":digest(excluded_path)},"normalized_file":{"path":str(csvpath),"bytes":csvpath.stat().st_size,"sha256":digest(csvpath)},"raw_archive":{"path":str(tarpath),"bytes":tarpath.stat().st_size,"sha256":digest(tarpath)}}
 (root/"bootstrap_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");print(json.dumps(manifest,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
