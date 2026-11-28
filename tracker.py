import json, os, re, urllib.request, concurrent.futures, unicodedata, html
from html.parser import HTMLParser
from urllib.error import HTTPError
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.active=False; self.buf=''; self.items=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script' and dict(attrs).get('type')=='application/ld+json':
            self.active=True; self.buf=''
    def handle_data(self,data):
        if self.active: self.buf+=data
    def handle_endtag(self,tag):
        if tag=='script' and self.active:
            self.active=False
            try: self.items.append(json.loads(self.buf))
            except ValueError: pass
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
class Visible(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]; self.hidden=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.hidden+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if not self.hidden and data.strip(): self.parts.append(data.strip())

def fallback(s,raw):
    v=Visible(); v.feed(raw); t=unicodedata.normalize('NFKC',' '.join(v.parts))
    t=re.sub(r'\s+',' ',t)
    if s['name']=='Xbox':
        m=re.search(r'Grand Theft Auto VI\s+Rockstar Games.{0,100}?\$([0-9]+\.[0-9]{2})',t,re.I)
        if m and re.search(r'Xbox Series X\s*\|\s*S',t,re.I): return Decimal(m.group(1))
    if s['name']=='Best Buy':
        if not re.search(r'Grand Theft Auto VI Standard Edition\s*[-–]?\s*Xbox Series X,\s*Xbox Series S\s*\[Digital\]',t,re.I): return None
        m=re.search(r'Set deal alert\s*\$([0-9]+\.[0-9]{2}).{0,250}?Digital Delivery.{0,250}?Redeemable in US only',t,re.I)
        if m and re.search(r'Add to cart',t,re.I): return Decimal(m.group(1))
    if s['name']=='G2A':
        if not re.search(r'Can be activated in United States',t,re.I): return None
        m=re.search(r'Xbox Series X/S\s*·\s*GLOBAL\s*·\s*Key\s*·\s*Standard Edition\s+([0-9]+\.[0-9]{2})\s*USD',t,re.I)
        if m: return Decimal(m.group(1))
    if s['name'] in ('Kinguin','Kinguin US'):
        if not re.search(r'Can be activated in\s*:?\s*United States',t,re.I): return None
        if not re.search(r'Grand Theft Auto VI Xbox Series X\s*[|/]\s*S CD Key',t,re.I): return None
        m=re.search(r'Offers from other sellers\s+Lowest price\s+\$\s*([0-9]+\.[0-9]{2})',t,re.I)
        if m: return Decimal(m.group(1))
    if s['name']=='TopPlayer':
        if not re.search(r'Grand Theft Auto VI Xbox Series X\s*\|\s*S CD Key \(US\)',t,re.I): return None
        if not re.search(r'Edition\s*Standard(?=\b|from\s*\$)',t,re.I): return None
        if not re.search(r'Your country:\s*United States',t,re.I): return None
        m=re.search(r'Key\s*·\s*United States\s*A code you redeem on your own account\.\s*\$\s*([0-9]+\.[0-9]{2})',t,re.I)
        selected=re.search(r'\$([0-9]+\.[0-9]{2})\s+\d+\+?\s+keys? in stock\b',t,re.I)
        if m and selected and m.group(1)==selected.group(1): return Decimal(m.group(1))
    if s['name']=='LDShop':
        if not re.search(r'Can be activated in:\s*United States',t,re.I) or not re.search(r'Type:\s*Digital key',t,re.I): return None
        m=re.search(r'Standard Edition \(No Pre-order Bonus\)\s+From\s*\$\s*([0-9]+\.[0-9]{2})',t,re.I)
        if m: return Decimal(m.group(1))
    return None

def extract(s,raw,r):
    if s.get('kind')=='comparison':
        r['status']='Comparison discovery only; direct merchant verification required'
        return
    p=Parser(); p.feed(raw); prices=[]
    for item in walk(p.items):
        if 'Product' not in (item.get('@type') or []): continue
        desc=' '.join(str(item.get(k,'')) for k in ('name','description')).lower()
        if not re.search(r'grand theft auto (vi|6)\b|gta (vi|6)\b',desc): continue
        if not re.search(r'xbox series',desc): continue
        if re.search(r'ultimate|deluxe|account|vpn|physical|code.in.box|subscription|game pass|premium edition',desc): continue
        if not re.search(r'\bstandard\b',desc): continue
        if not re.search(r'\b(united states|us region|usa|us key)\b',desc): continue
        if not re.search(r'digital|redeemable|cd key|download code',desc): continue
        for offer in walk(item.get('offers',[])):
            if offer.get('@type')!='Offer' or offer.get('priceCurrency')!='USD': continue
            if str(offer.get('availability','')).split('/')[-1] not in ('InStock','PreOrder'): continue
            try:
                price=Decimal(str(offer['price']))
                if price.is_finite() and price>0: prices.append(price)
            except Exception: pass
    if not prices:
        candidate=fallback(s,raw)
        if candidate is not None: prices.append(candidate)
    prices=[p for p in prices if p.is_finite() and p>0]
    if prices: r.pop('diagnostics',None); r.update(price=float(min(prices)),status='Advertised USD price; fees and checkout unverified')
    else:
        v=Visible(); v.feed(raw); visible=' '.join(v.parts)
        r['diagnostics']={'html_bytes':len(raw),'visible_chars':len(visible),'jsonld_products':sum(1 for x in walk(p.items) if 'Product' in str(x.get('@type',''))),'usd_tokens':len(re.findall(r'\$\s*\d+\.\d{2}|\d+\.\d{2}\s*USD',visible)),'title_present':bool(re.search(r'Grand Theft Auto (VI|6)',visible,re.I)),'region_present':bool(re.search(r'United States|US only',visible,re.I))}


def check(s):
    r={**s,'status':'No qualifying structured offer','price':None}
    try:
        req=urllib.request.Request(s['url'],headers={'User-Agent':'Mozilla/5.0 (compatible; PersonalPriceTracker/1.0)', 'Accept':'text/html,application/xhtml+xml', 'Accept-Language':'en-US,en;q=0.9'})
        with urllib.request.urlopen(req,timeout=20) as f: raw=f.read(12000000).decode('utf-8','replace')
        extract(s,raw,r)
    except HTTPError as e: r['status']='Unavailable: HTTP '+str(e.code)
    except Exception as e: r['status']='Unavailable: '+type(e).__name__
    if s.get('kind')!='comparison' and r['price'] is None and r['status'] not in ('Unavailable: HTTP 403','Unavailable: HTTP 429','Unavailable: HTTP 401'):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True)
                try:
                    page=browser.new_page(locale='en-US')
                    response=page.goto(s['url'],wait_until='domcontentloaded',timeout=30000)
                    if response and response.status>=400:
                        r['browser_status']='HTTP '+str(response.status)
                    else:
                        page.wait_for_timeout(3500)
                        raw=page.content()
                        extract(s,raw,r)
                        if r['price'] is None:
                            visible=page.locator('body').inner_text(timeout=5000)
                            candidate=fallback(s,html.escape(visible))
                            if candidate is not None and candidate.is_finite() and candidate>0:
                                r.update(price=float(candidate),status='Advertised USD price; fees and checkout unverified')
                        r['browser_status']='Rendered; qualifying offer '+('found' if r['price'] is not None else 'not found')
                        if r['price'] is not None: r['method']='browser'
                finally: browser.close()
        except Exception as e: r['browser_status']=type(e).__name__
    elif r['price'] is not None: r['method']='html'
    return r
def main():
    path=Path('docs/data.json'); path.parent.mkdir(exist_ok=True)
    old=json.loads(path.read_text()) if path.exists() else {}
    last=old.get('last_prices',{}); alerts=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(check,json.loads(Path('sources.json').read_text())))
    now=datetime.now(timezone.utc).isoformat()
    execution={k:os.getenv(k) for k in ('GITHUB_EVENT_NAME','GITHUB_RUN_ID','GITHUB_SHA')}
    for row in rows:
        price=row['price']; name=row['name']
        if price is None: continue
        prev=last.get(name)
        if (prev is not None and Decimal(str(prev))-Decimal(str(price))>=Decimal('0.01')) or (price<=40 and (prev is None or prev>40)):
            alerts.append(f"{'PRIORITY — ' if price<=40 else ''}{name}: ${price:.2f} (previous: {prev}) — advertised only, fees unverified. {row['url']}")
        last[name]=price
    history=(old.get('history',[])+[{'time':now,'execution':execution,'prices':{r['name']:r['price'] for r in rows if r['price'] is not None}}])[-2016:]
    webhook=os.getenv('DISCORD_WEBHOOK')
    sent=old.get('initial_sheet_sent')
    delivery_history=old.get('alert_deliveries',[])
    def send(msg):
        req=urllib.request.Request(webhook,data=json.dumps({'content':msg,'allowed_mentions':{'parse':[]}}).encode(),headers={'Content-Type':'application/json','User-Agent':'PersonalPriceTracker/1.0'})
        with urllib.request.urlopen(req,timeout=15) as response:
            if not 200 <= response.status < 300: raise RuntimeError('Discord delivery failed')
    priced=sorted((r for r in rows if r['price'] is not None),key=lambda r:r['price'])
    prior=old.get('history',[])
    stable=set(prior[-1]['prices']) if prior else set()
    ready=len(rows)>=7 and len(stable.intersection(r['name'] for r in priced))>=2
    if webhook and not sent and ready:
        lines=['GTA VI — initial US Xbox digital price sheet (partial coverage)',now,'Advertised USD; checkout fees and coupons unverified.']
        lines.extend(f"{r['name']}: ${r['price']:.2f} — <{r['url']}>" for r in priced)
        lines.append('Unavailable / unverified: '+', '.join(r['name'] for r in rows if r['price'] is None))
        msg='\n'.join(lines)
        if len(msg)<=2000:
            send(msg)
            sent=now
    elif webhook and sent:
        for msg in alerts:
            send(msg)
            delivery_history.append({'time':now,'message':msg,'run_id':execution['GITHUB_RUN_ID']})
    path.write_text(json.dumps({'updated':now,'rows':rows,'last_prices':last,'history':history,'initial_sheet_sent':sent,'execution':execution,'alert_deliveries':delivery_history[-100:]},indent=2))
if __name__=='__main__': main()
