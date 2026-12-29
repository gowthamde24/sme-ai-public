"""Words a CUSTOMER may write around a question ("location please sir"): recognised and ignored when reading a message, never said by the assistant (kept apart so the no-sir/madam test still checks every reply line)."""
import re

POLITE = re.compile(r"(?<!\S)(please|pls|plz|kindly|sir|madam|mam|maam|anna|akka|bro|ji|andi|andee|garu|అండి|అండీ|గారు|జీ|जी|कृपया|सर|ದಯವಿಟ್ಟು|ಸರ್)(?!\S)")

# how a customer addresses the shop in a price question ("hello mam sarees price kavali", "rate entha sir"): known words when every word of a price question must be understood (prices.py),
# never said by the assistant
TITLES = frozenset("sir sirji madam mam maam ma'am bhaiya bhai bhaisahab didi सर मैडम भैया भाई दीदी సార్ మేడం ಸರ್ ಮೇಡಂ".split())
