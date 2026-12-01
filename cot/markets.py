"""Major futures markets: given a friendly name, a group, a Yahoo price ticker (for the price trigger and the
historical win rates) and, for financial futures, the Traders in Financial Futures (TFF) report as well.

code    = CFTC contract market code (Legacy "Futures Only" report)
name_re = fallback: regex on the CFTC market name, in case the code changes
fin     = also read the TFF report (dealers / asset managers / leveraged funds)

Every other market in the COT report (with enough open interest) is still scanned - just without prices.
"""

MAJORS = [
    # Grains
    dict(code="002602", name="Corn", group="Grains", ticker="ZC=F", name_re=r"^CORN - CHICAGO BOARD"),
    dict(code="005602", name="Soybeans", group="Grains", ticker="ZS=F", name_re=r"^SOYBEANS - CHICAGO BOARD"),
    dict(code="001602", name="Wheat (Chicago SRW)", group="Grains", ticker="ZW=F", name_re=r"^WHEAT-SRW - CHICAGO"),
    dict(code="001612", name="Wheat (KC HRW)", group="Grains", ticker="KE=F", name_re=r"^WHEAT-HRW - CHICAGO"),
    dict(code="007601", name="Soybean Oil", group="Grains", ticker="ZL=F", name_re=r"^SOYBEAN OIL - CHICAGO"),
    dict(code="026603", name="Soybean Meal", group="Grains", ticker="ZM=F", name_re=r"^SOYBEAN MEAL - CHICAGO"),
    dict(code="004603", name="Oats", group="Grains", ticker="ZO=F", name_re=r"^OATS - CHICAGO"),
    dict(code="039601", name="Rough Rice", group="Grains", ticker="ZR=F", name_re=r"^ROUGH RICE - CHICAGO"),
    # Softs
    dict(code="073732", name="Cocoa", group="Softs", ticker="CC=F", name_re=r"^COCOA - ICE"),
    dict(code="083731", name="Coffee", group="Softs", ticker="KC=F", name_re=r"^COFFEE C - ICE"),
    dict(code="080732", name="Sugar #11", group="Softs", ticker="SB=F", name_re=r"^SUGAR NO\. 11 - ICE"),
    dict(code="033661", name="Cotton", group="Softs", ticker="CT=F", name_re=r"^COTTON NO\. 2 - ICE"),
    dict(code="040701", name="Orange Juice", group="Softs", ticker="OJ=F", name_re=r"^FRZN CONCENTRATED ORANGE JUICE"),
    # Livestock
    dict(code="057642", name="Live Cattle", group="Livestock", ticker="LE=F", name_re=r"^LIVE CATTLE - CHICAGO MERC"),
    dict(code="061641", name="Feeder Cattle", group="Livestock", ticker="GF=F", name_re=r"^FEEDER CATTLE - CHICAGO MERC"),
    dict(code="054642", name="Lean Hogs", group="Livestock", ticker="HE=F", name_re=r"^LEAN HOGS - CHICAGO MERC"),
    # Metals
    dict(code="088691", name="Gold", group="Metals", ticker="GC=F", name_re=r"^GOLD - COMMODITY EXCHANGE"),
    dict(code="084691", name="Silver", group="Metals", ticker="SI=F", name_re=r"^SILVER - COMMODITY EXCHANGE"),
    dict(code="085692", name="Copper", group="Metals", ticker="HG=F", name_re=r"^COPPER.*COMMODITY EXCHANGE"),
    dict(code="076651", name="Platinum", group="Metals", ticker="PL=F", name_re=r"^PLATINUM - NEW YORK MERC"),
    dict(code="075651", name="Palladium", group="Metals", ticker="PA=F", name_re=r"^PALLADIUM - NEW YORK MERC"),
    # Energy
    dict(code="067651", name="Crude Oil (WTI)", group="Energy", ticker="CL=F", name_re=r"^(CRUDE OIL, LIGHT SWEET|WTI-PHYSICAL) - NEW YORK MERC"),
    dict(code="022651", name="Heating Oil (ULSD)", group="Energy", ticker="HO=F", name_re=r"^(NY HARBOR ULSD|#2 HEATING OIL).*NEW YORK MERC"),
    dict(code="111659", name="Gasoline (RBOB)", group="Energy", ticker="RB=F", name_re=r"^(GASOLINE RBOB|GASOLINE BLENDSTOCK \(RBOB\)) - NEW YORK MERC"),
    dict(code="023651", name="Natural Gas", group="Energy", ticker="NG=F", name_re=r"^(NAT GAS NYME|NATURAL GAS) - NEW YORK MERC"),
    # Currencies
    dict(code="099741", name="Euro FX", group="Currencies", ticker="6E=F", fin=True, name_re=r"^EURO FX - CHICAGO MERC"),
    dict(code="097741", name="Japanese Yen", group="Currencies", ticker="6J=F", fin=True, name_re=r"^JAPANESE YEN - CHICAGO MERC"),
    dict(code="096742", name="British Pound", group="Currencies", ticker="6B=F", fin=True, name_re=r"^BRITISH POUND.* - CHICAGO MERC"),
    dict(code="092741", name="Swiss Franc", group="Currencies", ticker="6S=F", fin=True, name_re=r"^SWISS FRANC - CHICAGO MERC"),
    dict(code="090741", name="Canadian Dollar", group="Currencies", ticker="6C=F", fin=True, name_re=r"^CANADIAN DOLLAR - CHICAGO MERC"),
    dict(code="232741", name="Australian Dollar", group="Currencies", ticker="6A=F", fin=True, name_re=r"^AUSTRALIAN DOLLAR - CHICAGO MERC"),
    dict(code="112741", name="NZ Dollar", group="Currencies", ticker="6N=F", fin=True, name_re=r"^N(EW )?Z(EALAND)? DOLLAR - CHICAGO MERC"),
    dict(code="095741", name="Mexican Peso", group="Currencies", ticker="6M=F", fin=True, name_re=r"^MEXICAN PESO - CHICAGO MERC"),
    dict(code="098662", name="US Dollar Index", group="Currencies", ticker="DX-Y.NYB", fin=True, name_re=r"^U\.?S\.? DOLLAR INDEX - ICE"),
    # Interest rates
    dict(code="042601", name="2-Year T-Note", group="Rates", ticker="ZT=F", fin=True, name_re=r"^(2-YEAR U\.S\. TREASURY NOTES|UST 2Y NOTE) - CHICAGO BOARD"),
    dict(code="044601", name="5-Year T-Note", group="Rates", ticker="ZF=F", fin=True, name_re=r"^(5-YEAR U\.S\. TREASURY NOTES|UST 5Y NOTE) - CHICAGO BOARD"),
    dict(code="043602", name="10-Year T-Note", group="Rates", ticker="ZN=F", fin=True, name_re=r"^(10-YEAR U\.S\. TREASURY NOTES|UST 10Y NOTE) - CHICAGO BOARD"),
    dict(code="020601", name="30-Year T-Bond", group="Rates", ticker="ZB=F", fin=True, name_re=r"^(U\.S\. TREASURY BONDS|UST BOND) - CHICAGO BOARD"),
    # Equity indices
    dict(code="13874A", name="E-mini S&P 500", group="Equities", ticker="ES=F", fin=True, name_re=r"^E-MINI S&P 500.* - CHICAGO MERC"),
    dict(code="209742", name="E-mini Nasdaq-100", group="Equities", ticker="NQ=F", fin=True, name_re=r"^NASDAQ.*(MINI).* - CHICAGO MERC"),
    dict(code="124603", name="E-mini Dow ($5)", group="Equities", ticker="YM=F", fin=True, name_re=r"^DJIA x \$5 - CHICAGO BOARD"),
    dict(code="239742", name="E-mini Russell 2000", group="Equities", ticker="RTY=F", fin=True, name_re=r"^RUSSELL E-MINI - CHICAGO MERC"),
    dict(code="1170E1", name="VIX Futures", group="Equities", ticker=None, fin=True, name_re=r"^VIX FUTURES - CBOE"),
    # Crypto
    dict(code="133741", name="Bitcoin (CME)", group="Crypto", ticker="BTC=F", fin=True, name_re=r"^BITCOIN - CHICAGO MERC"),
    dict(code="146021", name="Ether (CME)", group="Crypto", ticker="ETH=F", fin=True, name_re=r"^ETHER CASH SETTLED - CHICAGO MERC"),
]

# CFTC subgroup names -> the groups used on the website (for the markets that are not in MAJORS)
SUBGROUP_MAP = {
    "GRAINS": "Grains", "OILSEED AND PRODUCTS": "Grains", "SOFTS": "Softs", "LIVESTOCK": "Livestock",
    "DAIRY PRODUCTS": "Dairy", "PRECIOUS METALS": "Metals", "BASE METALS": "Metals",
    "PETROLEUM AND PRODUCTS": "Energy", "NATURAL GAS AND PRODUCTS": "Energy", "ELECTRICITY": "Power",
    "CURRENCY": "Currencies", "CURRENCY(NON-MAJOR)": "Currencies", "INTEREST RATES": "Rates",
    "STOCK INDICES": "Equities", "OTHER FINANCIAL INSTRUMENTS": "Other financial", "EMISSIONS": "Emissions & credits",
}

# Name rules for the other markets (checked first, in order) - the CFTC's own groups are too broad
NAME_RULES = [
    (r"\bRECS?\b|SREC|\bRINS?\b|CARBON|LOW CARBON|RGGI|EMISSION|ALTER ENERGY CREDIT|SOLAR|ALLOWANCE", "Emissions & credits"),
    (r"PEAK|OFF-PK|OFF PK|\bPJM\b|MISO|ERCOT|CAISO|\bSP-?15\b|MID-C|NEPOOL|ISO NE|NYISO|PALO VERDE|\bHUB\b.*\b(DA|RT)\b|ELECTRIC|POWER", "Power"),
    (r"BITCOIN|ETHER|\bPERP\b|SOLANA|\bSOL\b|XRP|CARDANO|DOGECOIN|LITECOIN|AVALANCHE|POLKADOT|CHAINLINK|STELLAR|SHIBA|SUI\b|ZCASH|ONDO|HBAR|CRYPTO", "Crypto"),
    (r"\bUST\b|TREASURY|FED FUNDS|SOFR|SHORT TERM RATE|EURODOLLAR|\bERIS\b|SWAP|T-NOTE|T-BOND|\bBOND\b|INT RATE", "Rates"),
    (r"E-MINI|S&P|NASDAQ|DJIA|DOW JONES|RUSSELL|NIKKEI|MSCI|\bVIX\b|STOCK INDEX|\bINDEX\b", "Equities"),
    (r"MILK|BUTTER|CHEESE|WHEY", "Dairy"),
    (r"LUMBER", "Other commodities"),
]

# Futures symbol (what you type in TradingView, add "1!" for the continuous contract) and exchange, by CFTC code.
# The exchange is only shown on the website / e-mail when it isn't CME.
SYMBOLS = {
    "002602": ("ZC", "CBOT"), "005602": ("ZS", "CBOT"), "001602": ("ZW", "CBOT"), "001612": ("KE", "CBOT"),
    "007601": ("ZL", "CBOT"), "026603": ("ZM", "CBOT"), "004603": ("ZO", "CBOT"), "039601": ("ZR", "CBOT"),
    "073732": ("CC", "ICE US"), "083731": ("KC", "ICE US"), "080732": ("SB", "ICE US"), "033661": ("CT", "ICE US"),
    "040701": ("OJ", "ICE US"),
    "057642": ("LE", "CME"), "061641": ("GF", "CME"), "054642": ("HE", "CME"),
    "088691": ("GC", "COMEX"), "084691": ("SI", "COMEX"), "085692": ("HG", "COMEX"),
    "076651": ("PL", "NYMEX"), "075651": ("PA", "NYMEX"),
    "067651": ("CL", "NYMEX"), "022651": ("HO", "NYMEX"), "111659": ("RB", "NYMEX"), "023651": ("NG", "NYMEX"),
    "099741": ("6E", "CME"), "097741": ("6J", "CME"), "096742": ("6B", "CME"), "092741": ("6S", "CME"),
    "090741": ("6C", "CME"), "232741": ("6A", "CME"), "112741": ("6N", "CME"), "095741": ("6M", "CME"),
    "098662": ("DX", "ICE US"),
    "042601": ("ZT", "CBOT"), "044601": ("ZF", "CBOT"), "043602": ("ZN", "CBOT"), "020601": ("ZB", "CBOT"),
    "13874A": ("ES", "CME"), "209742": ("NQ", "CME"), "124603": ("YM", "CBOT"), "239742": ("RTY", "CME"),
    "1170E1": ("VX", "CFE"), "133741": ("BTC", "CME"), "146021": ("ETH", "CME"),
}
TV_PREFIX = {"CME": "CME", "CBOT": "CBOT", "NYMEX": "NYMEX", "COMEX": "COMEX", "ICE US": "ICEUS", "CFE": "CBOE"}

# CFTC exchange names -> short names
EXCH_SHORT = {
    "CHICAGO MERCANTILE EXCHANGE": "CME", "CHICAGO BOARD OF TRADE": "CBOT", "NEW YORK MERCANTILE EXCHANGE": "NYMEX",
    "COMMODITY EXCHANGE INC.": "COMEX", "ICE FUTURES U.S.": "ICE US", "ICE FUTURES ENERGY DIV": "ICE Energy",
    "CBOE FUTURES EXCHANGE": "CFE", "MIAX FUTURES EXCHANGE": "MIAX", "COINBASE DERIVATIVES, LLC": "Coinbase",
    "NODAL EXCHANGE": "Nodal", "MINNEAPOLIS GRAIN EXCHANGE": "MGEX", "ICE FUTURES EUROPE": "ICE Europe",
}
