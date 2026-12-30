from CBA.ingest_current_season import parse_month


def test_monthly_sina_parser_uses_regular_season_rows_and_ignores_live_summary():
    html = """
    <table>
      <tr><td>2026-12-29 19:35</td><td>深圳</td><td>93 : 84</td><td>宁波</td></tr>
      <tr><td>第20轮</td><td>2026-12-29 19:35</td><td>江苏</td><td>98:74</td><td>新疆</td></tr>
      <tr><td>第20轮</td><td>2026-12-30 19:35</td><td>天津</td><td>VS</td><td>同曦</td></tr>
      <tr><td>第1轮</td><td>2026-10-17 19:35</td><td>江苏</td><td>85:89</td><td>福建</td></tr>
    </table>
    """
    known = {
        "Shenzhen Leopards", "Ningbo Rockets", "Jiangsu Dragons",
        "Xinjiang Flying Tigers", "Tianjin Pioneers", "Nanjing Monkey Kings",
        "Fujian Sturgeons",
    }
    rows = parse_month(12, html, known)
    assert len(rows) == 1
    assert rows[0]["date"] == "2026-12-29"
    assert rows[0]["home_team"] == "Jiangsu Dragons"
    assert rows[0]["away_team"] == "Xinjiang Flying Tigers"
    assert (rows[0]["home_score"], rows[0]["away_score"]) == (98, 74)


def test_monthly_sina_parser_accepts_october_month_without_cross_month_rows():
    html = """
    <table>
      <tr><td>第1轮</td><td>2026-10-17 19:35</td><td>江苏</td><td>85:89</td><td>福建</td></tr>
      <tr><td>第9轮</td><td>2026-12-04 19:35</td><td>江苏</td><td>87:73</td><td>四川</td></tr>
    </table>
    """
    known = {"Jiangsu Dragons", "Fujian Sturgeons", "Sichuan Blue Whales"}
    rows = parse_month(10, html, known)
    assert len(rows) == 1
    assert rows[0]["date"] == "2026-10-17"
