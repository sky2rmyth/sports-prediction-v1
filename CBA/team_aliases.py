"""CBA Chinese/display-name aliases for the independently trained CBA team state."""
from __future__ import annotations
import re

ALIASES = {
    # Short labels used by the official monthly schedule page.
    "北京":"Beijing Ducks", "新疆":"Xinjiang Flying Tigers", "江苏":"Jiangsu Dragons",
    "深圳":"Shenzhen Leopards", "宁波":"Ningbo Rockets", "四川":"Sichuan Blue Whales",
    "广州":"Guangzhou Loong Lions", "天津":"Tianjin Pioneers", "福建":"Fujian Sturgeons",
    "辽宁":"Liaoning Flying Leopards", "青岛":"Qingdao Eagles", "上海":"Shanghai Sharks",
    "浙江":"Zhejiang Golden Bulls", "广厦":"Zhejiang Guangsha Lions",
    "广东":"Guangdong Southern Tigers", "山东":"Shandong Heroes",
    "山西":"Shanxi Loongs", "吉林":"Jilin Northeast Tigers",
    "北控":"Beijing Royal Fighters", "同曦":"Nanjing Monkey Kings",

    "北京首钢":"Beijing Ducks", "北京鸭":"Beijing Ducks",
    "新疆广汇":"Xinjiang Flying Tigers", "新疆广汇能源":"Xinjiang Flying Tigers", "新疆飞虎":"Xinjiang Flying Tigers",
    "八一":"Bayi Rockets", "八一火箭":"Bayi Rockets",
    "浙江广厦":"Zhejiang Guangsha Lions", "浙江浙商证券":"Zhejiang Guangsha Lions", "广厦":"Zhejiang Guangsha Lions",
    "广东宏远":"Guangdong Southern Tigers", "广东东莞大益":"Guangdong Southern Tigers", "广东东阳光":"Guangdong Southern Tigers",
    "山东高速":"Shandong Heroes", "山东男篮":"Shandong Heroes",
    "江苏龙":"Jiangsu Dragons", "江苏肯帝亚":"Jiangsu Dragons",
    "福建浔兴":"Fujian Sturgeons", "福建鲟":"Fujian Sturgeons", "福建晋江文旅":"Fujian Sturgeons",
    "辽宁本钢":"Liaoning Flying Leopards", "辽宁飞豹":"Liaoning Flying Leopards",
    "青岛国信":"Qingdao Eagles", "青岛国信制药":"Qingdao Eagles", "青岛崂山啤酒":"Qingdao Eagles", "青岛雄鹰":"Qingdao Eagles",
    "上海大鲨鱼":"Shanghai Sharks", "上海久事":"Shanghai Sharks",
    "浙江稠州":"Zhejiang Golden Bulls", "浙江稠州金租":"Zhejiang Golden Bulls", "浙江金牛":"Zhejiang Golden Bulls",
    "深圳烈豹":"Shenzhen Leopards", "深圳马可波罗":"Shenzhen Leopards",
    "广州龙狮":"Guangzhou Loong Lions", "广州队":"Guangzhou Loong Lions",
    "四川蓝鲸":"Sichuan Blue Whales", "四川金强":"Sichuan Blue Whales", "四川锦城":"Sichuan Blue Whales", "四川":"Sichuan Blue Whales",
    "南京同曦":"Nanjing Monkey Kings", "南京同曦宙光":"Nanjing Monkey Kings", "同曦":"Nanjing Monkey Kings",
    "天津先行者":"Tianjin Pioneers", "天津荣钢":"Tianjin Pioneers",
    "山西汾酒":"Shanxi Loongs", "山西猛龙":"Shanxi Loongs",
    "吉林东北虎":"Jilin Northeast Tigers", "吉林长白山恩都里":"Jilin Northeast Tigers", "吉林男篮":"Jilin Northeast Tigers",
    "北京北控":"Beijing Royal Fighters", "北京控股":"Beijing Royal Fighters", "北控":"Beijing Royal Fighters",
    "宁波富邦":"Ningbo Rockets", "宁波町渥":"Ningbo Rockets", "宁波火箭":"Ningbo Rockets",
}

def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def resolve_team(model, label: str) -> str:
    raw = label.strip()
    if raw in model.teams:
        return raw
    candidate = ALIASES.get(raw)
    if candidate and candidate in model.teams:
        return candidate
    known = {_norm(k): k for k in model.teams}
    if _norm(raw) in known:
        return known[_norm(raw)]
    raise ValueError(f"Unknown CBA team '{label}'. Use the exact historical team name or a supported Chinese alias.")
