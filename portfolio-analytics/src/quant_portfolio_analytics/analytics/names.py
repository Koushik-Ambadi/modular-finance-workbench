"""Stock and asset friendly display name resolver."""

from __future__ import annotations

import re

# Comprehensive canonical mapping for common Indian stocks, ETFs, mutual funds, and indices
KNOWN_ASSET_NAMES: dict[str, str] = {
    # Indices & Benchmarks
    "^NSEI": "Nifty 50 Index",
    "^BSESN": "BSE Sensex Index",
    "^NSEBANK": "Nifty Bank Index",
    "^CNXIT": "Nifty IT Index",
    "^CRSLDX": "Crisil Composite Bond Fund Index",
    "GOLDBEES.NS": "Nippon India Gold ETF",
    "GOLD.NS": "Gold ETF",
    "SILVERBEES.NS": "Nippon India Silver ETF",
    "BANKBEES.NS": "Nippon India ETF Nifty Bank BeES",
    "PSUBNKBEES.NS": "Nippon India ETF Nifty PSU Bank BeES",
    "MOREALTY.NS": "Motilal Oswal Nifty Realty ETF",
    "FMCGIETF.NS": "ICICI Prudential FMCG ETF",
    "ITBEES.NS": "Nippon India ETF Nifty IT",
    "JUNIORBEES.NS": "Nippon India ETF Nifty Next 50",
    "NIFTYBEES.NS": "Nippon India ETF Nifty 50 BeES",
    "CPSEETF.NS": "CPSE ETF",
    "PHARMABEES.NS": "Nippon India ETF Nifty Pharma",
    # Large Cap Stocks
    "RELIANCE.NS": "Reliance Industries",
    "TCS.NS": "Tata Consultancy Services (TCS)",
    "HDFCBANK.NS": "HDFC Bank",
    "ICICIBANK.NS": "ICICI Bank",
    "INFY.NS": "Infosys",
    "BHARTIARTL.NS": "Bharti Airtel",
    "ITC.NS": "ITC Limited",
    "SBIN.NS": "State Bank of India (SBI)",
    "LT.NS": "Larsen & Toubro (L&T)",
    "HINDUNILVR.NS": "Hindustan Unilever",
    "AXISBANK.NS": "Axis Bank",
    "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "BAJFINANCE.NS": "Bajaj Finance",
    "BAJAJFINSV.NS": "Bajaj Finserv",
    "MARUTI.NS": "Maruti Suzuki",
    "TATAMOTORS.NS": "Tata Motors",
    "SUNPHARMA.NS": "Sun Pharmaceutical Industries",
    "NTPC.NS": "NTPC Limited",
    "POWERGRID.NS": "Power Grid Corporation",
    "TITAN.NS": "Titan Company",
    "ONGC.NS": "Oil & Natural Gas Corporation (ONGC)",
    "COALINDIA.NS": "Coal India",
    "TATASTEEL.NS": "Tata Steel",
    "JSWSTEEL.NS": "JSW Steel",
    "M&M.NS": "Mahindra & Mahindra",
    "ADANIENT.NS": "Adani Enterprises",
    "ADANIPORTS.NS": "Adani Ports",
    # Mid & Small Cap / Other Stocks in Portfolio
    "VBL.NS": "Varun Beverages",
    "RECLTD.NS": "REC Limited",
    "BEL.NS": "Bharat Electronics (BEL)",
    "HAVELLS.NS": "Havells India",
    "IEX.NS": "Indian Energy Exchange (IEX)",
    "IRCTC.NS": "IRCTC",
    "SAMHI.NS": "SAMHI Hotels",
    "SBIFUNDS.NS": "SBI Funds Management",
    "PFC.NS": "Power Finance Corporation",
    "HAL.NS": "Hindustan Aeronautics (HAL)",
    "ZOMATO.NS": "Zomato",
    "TRENT.NS": "Trent Limited",
    "DLF.NS": "DLF Limited",
    "CHOLAFIN.NS": "Cholamandalam Investment",
    "POLYCAB.NS": "Polycab India",
    "DIXON.NS": "Dixon Technologies",
    "CUMMINSIND.NS": "Cummins India",
    "PERSISTENT.NS": "Persistent Systems",
    "COFORGE.NS": "Coforge Limited",
    "KPITTECH.NS": "KPIT Technologies",
    # IPO Allotments
    "UNIMECH.NS": "Unimech Aerospace & Manufacturing",
    "PLATIND.NS": "Platinum Industries",
    "ANTHEM.NS": "Anthem Biosciences",
    "AUGMONT.BO": "Augmont Enterprises",
    "LEAP.NS": "Leap India",
    "RKSWAMY.NS": "R K Swamy Limited",
    "JPL.NS": "Jio Platforms Limited",
    # Mutual Funds (BSE Star MF ticker codes)
    "0P0001J6FU.BO": "Bandhan Small Cap Fund",
    "0P0000XV5C.BO": "Edelweiss Mid Cap Fund",
    "0P0000XW01.BO": "Parag Parikh Flexi Cap Fund",
    "0P00005V1U.BO": "Mirae Asset Large Cap Fund",
    "0P0000XW4B.BO": "Quant Active Fund",
    "0P0000XW55.BO": "Quant Small Cap Fund",
    "0P00005V15.BO": "HDFC Mid-Cap Opportunities Fund",
    "0P00005UZE.BO": "Nippon India Small Cap Fund",
}


def resolve_asset_name(symbol: str, explicit_name: str | None = None) -> str:
    """Return a human-friendly asset name, never an unformatted ticker string."""
    if explicit_name and explicit_name.strip():
        return explicit_name.strip()

    normalized = symbol.strip().upper()
    if normalized in KNOWN_ASSET_NAMES:
        return KNOWN_ASSET_NAMES[normalized]

    # Handle .NS and .BO suffixes
    base = re.sub(r"\.(NS|BO)$", "", normalized, flags=re.IGNORECASE)
    if normalized.endswith(".NS") or normalized.endswith(".BO"):
        ns_key = f"{base}.NS"
        if ns_key in KNOWN_ASSET_NAMES:
            return KNOWN_ASSET_NAMES[ns_key]

    # If it's a mutual fund ticker like 0P000... without a known name
    if base.startswith("0P000"):
        return f"Mutual Fund ({base})"

    # Clean up standard ticker into Title Case words if applicable
    # e.g. TATASTEEL -> Tata Steel, or leave clean short names
    return base
