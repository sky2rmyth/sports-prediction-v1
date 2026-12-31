"""Research-branch safeguard: aggregate bookmaker prices only at the selected line."""
from __future__ import annotations
from statistics import median


def filter_line_matched_bookmaker_odds(page_markets: dict | None, odds: dict) -> dict:
    """Fail closed when AH/total prices are not paired at the selected market line.

    Legacy normalized schemas without bookmaker arrays retain their existing
    odds. When bookmaker rows exist, only same-book paired prices whose line
    exactly matches the selected consensus line may contribute to the median.
    """
    page = page_markets if isinstance(page_markets, dict) else {}
    if isinstance(page.get("page"), dict):
        page = page["page"]
    books = page.get("bookmakers")
    if not isinstance(books, list):
        return odds

    selection = page.get("automatic_line_selection")
    selection = selection if isinstance(selection, dict) else {}
    ah_selection = selection.get("asian_handicap")
    total_selection = selection.get("total")
    ah_line = ah_selection.get("line") if isinstance(ah_selection, dict) else None
    total_line = total_selection.get("line") if isinstance(total_selection, dict) else None

    out = dict(odds)
    specs = (
        ("asian_handicap", ah_line, "home_signed_line",
         ("home_handicap_odds", "away_handicap_odds"),
         ("home_handicap", "away_handicap"), "asian_handicap_odds_format"),
        ("total", total_line, "total_line",
         ("over_odds", "under_odds"), ("over", "under"),
         "total_odds_format"),
    )
    for market, selected, line_key, price_keys, output_keys, format_key in specs:
        # Do not trust a flat aggregate when individual bookmaker rows exist:
        # if the selected line cannot be established, no EV may be computed.
        for key in output_keys:
            out.pop(key, None)
        out.pop(format_key, None)
        if not isinstance(selected, (int, float)) or isinstance(selected, bool):
            out[f"{market}_odds_status"] = "REJECTED_SELECTED_LINE_MISSING"
            continue
        paired = []
        formats = set()
        for book in books:
            if not isinstance(book, dict) or str(book.get("market", "")).lower() != market:
                continue
            current = book.get("current") if isinstance(book.get("current"), dict) else {}
            line = current.get(line_key)
            if not isinstance(line, (int, float)) or isinstance(line, bool):
                continue
            if abs(float(line) - float(selected)) > 1e-6:
                continue
            prices = current.get("odds") if isinstance(current.get("odds"), dict) else {}
            values = [prices.get(k) for k in price_keys]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < float(v) < 100 for v in values):
                continue
            fmt = str(prices.get("odds_format", "auto")).lower()
            paired.append((float(values[0]), float(values[1]), fmt, str(book.get('company') or book.get('source_company') or 'UNKNOWN')))
            formats.add(fmt)
        if not paired:
            out[f"{market}_odds_status"] = "REJECTED_NO_PAIRED_PRICES_AT_SELECTED_LINE"
            continue
        if len(formats) != 1:
            out[f"{market}_odds_status"] = "REJECTED_MIXED_ODDS_FORMATS"
            continue
        out[output_keys[0]] = float(median([p[0] for p in paired]))
        out[output_keys[1]] = float(median([p[1] for p in paired]))
        out[f'{market}_best_{output_keys[0]}'] = max(paired, key=lambda p: p[0])[0]
        out[f'{market}_best_{output_keys[1]}'] = max(paired, key=lambda p: p[1])[1]
        out[f'{market}_best_{output_keys[0]}_company'] = max(paired, key=lambda p: p[0])[3]
        out[f'{market}_best_{output_keys[1]}_company'] = max(paired, key=lambda p: p[1])[3]
        out[format_key] = next(iter(formats))
        out[f"{market}_odds_status"] = "LINE_MATCHED"
        out[f"{market}_odds_book_count"] = len(paired)
    return out
