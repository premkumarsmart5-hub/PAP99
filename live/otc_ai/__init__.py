"""OTC AI signal engine for Premamulu Live.

SIGNALS ONLY. Nothing in this package can place, change or close a trade: it reads closed candles through the
server's existing read-only candle cache (Store), calculates indicators, runs three rule strategies and an
expiry-specific boosted-tree model, and records CALL / PUT / NO TRADE decisions and their outcomes.
"""
