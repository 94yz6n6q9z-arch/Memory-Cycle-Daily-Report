"""Whose word counts.

Google News lists more than 2,000 websites, and some of them print whatever brings readers. The preview of 29 December
2026 opened with “Micron cuts its outlook”, because a website called JournalArta had it in a headline. Micron had raised
its outlook five days before. So the weekly report reads only the publishers named here. One story of the first group is
enough to change a status. For all others a second publisher has to say the same.

Left out on purpose are Stocktwits, Mashable, TradingKey and scanx.trade. They print 10% to 31% of their stories again
under a new date, elsewhere it is mostly under 1% (18,104 headlines of the daily report, May to December 2026). In a
preview one of them had a lawsuit of June as news of 26 December.
"""
from __future__ import annotations

import re

# Names without blanks, dots and “The”. They also stand for longer ones (“cnbc” for “CNBC Technology”), except with “=”.

# Companies, authorities and research firms themselves, news agencies, large papers, trade papers with own reporters.
FIRST = """
trendforce dramexchange counterpoint idc= gartner omdia techinsights semi= canalys yole
secform4 koreanfiling= koreanfiling finnhub= businesswire prnewswire globenewswire samsungnewsroom samsungglobalnewsroom
skhynixnewsroom microntechnology= nvidia openai anthropic= googleresearch huggingface arxiv asteralabs
reuters bloomberg yonhap apnews associatedpress= afp= kyodo dowjones nikkei focustaiwan newsis newspim
wsj= wallstreetjournal financialtimes ft= newyorktimes washingtonpost cnbc cnn bbc guardian= barrons marketwatch
economist= information= axios fortune= southchinamorningpost scmp straitstimes businesstimes= japantimes taipeitimes
digitimes taiwannews= cna=
koreaherald kedglobal koreaeconomic koreajoongang koreatimes koreadaily koreabizwire koreaittimes investor= pulse= mk=
seouleconomic sedaily chosun maeil businesskorea elec= eleckorea thelec dongailbo hankyoreh etnews edaily moneytoday
asiabusinessdaily heraldbusiness financialnews= news1= aju digitaltimes digitaldaily digitaltoday hankookilbo
joongangilbo kyunghyang seoulshinmun segyeilbo munhwailbo kookminilbo bell= zdnet sbs kbs ytn= mbc= jtbc= etoday
eetimes semiconductorengineering register= tomshardware blocksfiles electronicsweekly semianalysis= hpcwire
datacenterdynamics ieeespectrum
"""

# Papers and finance or technology sites that mostly retell what others found out.
SECOND = """
yahoo aol= msn= nasdaq= investing= investingcom investinglive benzinga seekingalpha motleyfool fool= tipranks thestreet
247wallst investopedia morningstar marketbeat marketscreener moomoo futu longbridge tradingview biggo tikr= gurufocus
investorsbusinessdaily barchart streetinsider zacks simplywallst proactivefinancial businessinsider qz= quartz= forbes
globeandmail sherwood kiplinger cryptobriefing bloomingbit coindesk= internationalbusinesstimes= ibtimes=
economictimes businessstandard= livemint mint= moneycontrol ndtv hindustantimes indianexpress timesofindia hindu=
hindubusinessline businessline businesstoday financialexpress indiatoday australianfinancialreview afr= telegraph=
independent= times= star= edgemalaysia aljazeera newyorkpost upi= newsweek time= usatoday losangelestimes cbsnews nbcnews abcnews npr= foxbusiness politico hill=
globaleconomic businesspost bizwatch bloter dealsite newsworks inews24 moneys= guru= itchosun
techpowerup wccftech videocardz tweaktown techspot hothardware pcgamer pcmag pcworld notebookcheck igorslab arstechnica
verge= wired= techradar techcrunch venturebeat siliconangle engadget cnet= gizmodo macrumors 9to5mac appleinsider
androidauthority sammobile gsmarena guru3d kitguru anandtech storagereview storagenewsletter servethehome evertiq
nextplatform lightreading sdxcentral digitaltrends neowin techtimes techtarget techrepublic computerworld infoworld
electronicdesign eenews newelectronics futurumgroup astutegroup 36kr pandaily globaltimes chinadaily caixin yicai
"""

EDGES = {"www", "en", "eu", "english", "m", "amp", "news", "finance", "markets", "biz", "com", "net", "org", "co", "kr", "uk",
         "us", "ca", "au", "in", "de", "sg", "ng", "io", "ai", "https:", "http:", ""}


def _names(text: str) -> re.Pattern:
    names = sorted(text.split(), key=len, reverse=True)
    return re.compile("|".join(name[:-1] + "$" if name.endswith("=") else name for name in names))


SURE, RETOLD = _names(FIRST), _names(SECOND)


def _plain(publisher: str) -> str:
    """“The Korea Herald” → koreaherald, “finance.biggo.com” → biggo."""
    name = publisher.lower().strip()
    if "." in name and " " not in name:
        name = "".join(part for part in re.split(r"[./]", name) if part not in EDGES)
    return re.sub(r"[\W_]+", "", name.removeprefix("the "))


def sure(publisher: str) -> bool:
    """Is one story of it enough?"""
    return bool(SURE.match(_plain(publisher)))


def known(publisher: str) -> bool:
    return sure(publisher) or bool(RETOLD.match(_plain(publisher)))


def one(publisher: str) -> str:
    """The same for “Yahoo Finance” and “Yahoo Finance UK”."""
    name = _plain(publisher)
    found = SURE.match(name) or RETOLD.match(name)
    return found[0] if found else name
