"""NBA display-name and Chinese-name aliases for the historical team-ID model."""
from __future__ import annotations
import re

TEAM_IDS = {
    "atlanta hawks": "1610612737", "boston celtics": "1610612738",
    "new orleans pelicans": "1610612740", "chicago bulls": "1610612741",
    "cleveland cavaliers": "1610612739", "dallas mavericks": "1610612742",
    "denver nuggets": "1610612743", "golden state warriors": "1610612744",
    "houston rockets": "1610612745", "los angeles clippers": "1610612746",
    "los angeles lakers": "1610612747", "miami heat": "1610612748",
    "milwaukee bucks": "1610612749", "minnesota timberwolves": "1610612750",
    "brooklyn nets": "1610612751", "new york knicks": "1610612752",
    "orlando magic": "1610612753", "indiana pacers": "1610612754",
    "philadelphia 76ers": "1610612755", "phoenix suns": "1610612756",
    "portland trail blazers": "1610612757", "sacramento kings": "1610612758",
    "san antonio spurs": "1610612759", "oklahoma city thunder": "1610612760",
    "toronto raptors": "1610612761", "utah jazz": "1610612762",
    "memphis grizzlies": "1610612763", "washington wizards": "1610612764",
    "detroit pistons": "1610612765", "charlotte hornets": "1610612766",
}
ABBREVIATIONS = {
    "ATL":"1610612737","BOS":"1610612738","NOP":"1610612740","CHI":"1610612741",
    "CLE":"1610612739","DAL":"1610612742","DEN":"1610612743","GSW":"1610612744",
    "HOU":"1610612745","LAC":"1610612746","LAL":"1610612747","MIA":"1610612748",
    "MIL":"1610612749","MIN":"1610612750","BKN":"1610612751","NYK":"1610612752",
    "ORL":"1610612753","IND":"1610612754","PHI":"1610612755","PHX":"1610612756",
    "POR":"1610612757","SAC":"1610612758","SAS":"1610612759","OKC":"1610612760",
    "TOR":"1610612761","UTA":"1610612762","MEM":"1610612763","WAS":"1610612764",
    "DET":"1610612765","CHA":"1610612766",
}
CHINESE = {
    "亚特兰大老鹰":"ATL","波士顿凯尔特人":"BOS","新奥尔良鹈鹕":"NOP",
    "芝加哥公牛":"CHI","克利夫兰骑士":"CLE","达拉斯独行侠":"DAL","达拉斯小牛":"DAL",
    "丹佛掘金":"DEN","金州勇士":"GSW","休斯顿火箭":"HOU","洛杉矶快船":"LAC",
    "洛杉矶湖人":"LAL","迈阿密热火":"MIA","密尔沃基雄鹿":"MIL","明尼苏达森林狼":"MIN",
    "布鲁克林篮网":"BKN","纽约尼克斯":"NYK","奥兰多魔术":"ORL","印第安纳步行者":"IND",
    "费城76人":"PHI","费城七六人":"PHI","菲尼克斯太阳":"PHX","波特兰开拓者":"POR",
    "萨克拉门托国王":"SAC","圣安东尼奥马刺":"SAS","俄克拉荷马雷霆":"OKC",
    "多伦多猛龙":"TOR","犹他爵士":"UTA","孟菲斯灰熊":"MEM","华盛顿奇才":"WAS",
    "底特律活塞":"DET","夏洛特黄蜂":"CHA",
}

def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def resolve_team(model, label: str) -> str:
    raw = label.strip()
    if raw in model.teams:
        return raw
    if raw in ABBREVIATIONS:
        candidate = ABBREVIATIONS[raw]
    elif raw in CHINESE:
        candidate = ABBREVIATIONS[CHINESE[raw]]
    else:
        norm = _norm(raw)
        candidate = next((team_id for name, team_id in TEAM_IDS.items()
                          if _norm(name) == norm), None)
        if candidate is None:
            candidate = ABBREVIATIONS.get(raw.upper())
    if candidate is not None and candidate in model.teams:
        return candidate
    known = { _norm(k): k for k in model.teams }
    if _norm(raw) in known:
        return known[_norm(raw)]
    raise ValueError(f"Unknown NBA team '{label}'. Use a supported full name, Chinese name, abbreviation, or historical team ID.")
