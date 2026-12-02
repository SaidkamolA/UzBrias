"""Build CSVs and features from the procurement snapshots in data/raw."""
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path
from statistics import mean, median, pstdev
import json
import re
import unicodedata
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'raw'
OUT = ROOT / 'data' / 'processed'
STIR = re.compile(r'\d{9}$')
GROUP_FIELDS = ['customer_stir', 'category', 'lot_type']
TENDER_COLUMNS = ['tender_id', 'lot_number', 'title', 'customer_stir', 'customer_name',
                   'region', 'category', 'lot_type', 'currency', 'currency_basis', 'starting_price_uzs',
                   'published_date', 'award_date', 'winner_stir', 'winning_price_uzs',
                   'portal_bidders', 'status', 'is_road_candidate', 'cohort',
                   'bid_coverage', 'source_url', 'protocol_url']
BID_COLUMNS = ['tender_id', 'company_stir', 'bid_price_uzs', 'is_winner', 'is_reserve',
               'is_disqualified', 'submitted_date', 'source_url']
COMPANY_COLUMNS = ['company_stir', 'company_name', 'registration_date', 'address',
                   'region', 'address_normalized', 'registry_verified', 'registry_as_of',
                   'registry_source_url', 'source_url', 'location_source_url',
                   'location_source_type', 'location_source_as_of', 'location_checked_at',
                   'location_status', 'location_notes']
LINK_COLUMNS = ['company_a_stir', 'company_b_stir', 'link_type', 'joint_tender_count',
                'first_seen', 'last_seen', 'as_of_date', 'source_url']

def ident(value):
    s = str(value or '')
    return s if STIR.fullmatch(s) else None

def money(value):
    try:
        number = float(value)
        return round(number, 2) if 0 < number < float('inf') else None
    except (ValueError, TypeError):
        return None

def day(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None

def normalized_address(value):
    if pd.isna(value):
        return None
    value = unicodedata.normalize('NFKC', str(value)).casefold()
    value = re.sub(r"['’‘ʻʼ`]", '', value)
    value = re.sub(r'[^\w]+', ' ', value).strip()
    # A region, town or postal code alone is too weak for this match.
    return value if len(value.split()) >= 4 and re.search(r'\b\d+[a-zа-я]?\b', value) else None

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))

def main():
    OUT.mkdir(exist_ok=True, parents=True)
    tracked = Counter()
    tenders, bids = [], []
    companies = {}
    seen_lots = set()
    catalog = read_json(RAW / 'shaffof' / 'catalog_snapshot.json')
    exports = {p.stem.removeprefix('result_'): read_json(p)
               for p in (RAW/'shaffof').glob('result_*.json')}
    for row in catalog:
        tender_id = str(row['id'])
        if tender_id in seen_lots:
            tracked['duplicate_tenders'] += 1
            continue
        seen_lots.add(tender_id)
        if not row.get('unique_name') or day(row.get('confirmed_date')) is None:
            tracked['invalid_tender_identity_or_date'] += 1
            continue
        if row.get('cohort') != 'reference_2024' and (str(row['status']) != '5' or not row.get('winner_id')):
            tracked['outside_completed_status5'] += 1
            continue
        if row.get('currency') not in (None, 'UZS'):
            tracked['unsupported_currency'] += 1
            continue
        start = money(row.get('start_price'))
        if start is None:
            tracked['invalid_start_price'] += 1
            continue
        key = f'MC-{tender_id}'
        url = f'https://tender.mc.uz/tender-list/tender/{tender_id}/view'
        result = exports.get(tender_id, {})
        details = result.get('tender') or {}
        winners = []
        observed = []
        seen_bidders = set()
        reported = row.get('bidders_count')
        if not isinstance(reported, int) or reported <= 0:
            reported = None
        for b in result.get('bidders', []):
            code = ident(b.get('inn'))
            if code is None:
                tracked['bid_missing_stir'] += 1
                continue
            if code in seen_bidders:
                tracked['duplicate_bid_stir_per_lot'] += 1
                continue
            seen_bidders.add(code)
            rejected = bool(b.get('is_winner_rejected'))
            disqualified = bool(b.get('is_disqualified'))
            winner = (bool(b.get('is_winner')) and not rejected and not disqualified
                      and b.get('id') == details.get('winner_id'))
            bid = dict(tender_id=key, company_stir=code, bid_price_uzs=money(b.get('offer')),
                       is_winner=winner, is_reserve=bool(b.get('is_reserve_winner')),
                       is_disqualified=disqualified, submitted_date=day(b.get('created_at')),
                       source_url=url)
            if winner:
                winners.append(bid)
            observed.append(bid)
            companies.setdefault(code, dict(company_stir=code, company_name=b.get('name'),
                                             registry_verified=False, source_url=url))
        if len(winners) != 1 or (winners and details.get('winner_id') != row.get('winner_id')):
            if result:
                tracked['results_unconfirmed_winner'] += 1
            for bid in observed:
                if bid['is_winner']:
                    bid['is_winner'] = None
            winners = []
        if observed:
            coverage = 'complete' if len(observed) == reported and all(b['bid_price_uzs'] is not None for b in observed) else 'partial'
        else:
            coverage = 'no_result_snapshot'
        bids.extend(observed)
        published = day(row.get('confirmed_date'))
        awarded = day(row.get('winner_determined_date') or row.get('transaction_date'))
        if awarded and awarded < published:
            tracked['award_before_publication'] += 1
            awarded = None
        tenders.append(dict(
            tender_id=key, lot_number=str(row['unique_name']), title=row.get('name'),
            customer_stir=ident((row.get('customer') or {}).get('inn')),
            customer_name=(row.get('customer') or {}).get('name'),
            region=(row.get('region') or {}).get('name'),
            category=(row.get('service_type') or {}).get('name'),
            lot_type=row.get('lot_type'), currency='UZS',
            currency_basis='reported' if row.get('currency')=='UZS' else 'assumed_from_portal_context',
            starting_price_uzs=start,
            published_date=published, award_date=awarded,
            winner_stir=winners[0]['company_stir'] if winners else None,
            winning_price_uzs=winners[0]['bid_price_uzs'] if winners else None,
            portal_bidders=reported, status='completed_status5',
            is_road_candidate=bool(row.get('is_road_candidate')),
            cohort=row.get('cohort', 'catalog_2026'),
            bid_coverage=coverage, source_url=url, protocol_url=details.get('protocol_url')))
    t = pd.DataFrame(tenders,columns=TENDER_COLUMNS)
    b = pd.DataFrame(bids,columns=BID_COLUMNS)
    c = pd.DataFrame(companies.values(),columns=COMPANY_COLUMNS).astype(object)
    c['registry_verified'] = c['registry_verified'].astype(bool)
    linked_registry = defaultdict(set)
    registry_csv = RAW / 'registry_verified.csv'
    registry_as_of = {}
    if registry_csv.exists():
        records = pd.read_csv(registry_csv, dtype=str).fillna('')
        # One dated snapshot per company. Person names, birth dates and raw phone
        # numbers should never be supplied in this CSV.
        records = records[records['company_stir'].isin(c['company_stir'])]
        if records['company_stir'].duplicated().any():
            raise ValueError('One authorized registry snapshot per STIR')
        c = c.set_index('company_stir')
        for row in records.to_dict('records'):
            code = row['company_stir']
            if not day(row['as_of_date']) or not row['source_url'].startswith(
                    ('https://registr.stat.uz/', 'https://my.gov.uz/')):
                raise ValueError(f'Missing official dated registry source for {code}')
            registry_as_of[code] = row['as_of_date']
            for field in ('registration_date','region','address'):
                c.at[code,field] = row[field] or None
            c.at[code,'address_normalized'] = addr = normalized_address(row['address'])
            c.at[code,'registry_verified'] = True
            c.at[code,'registry_as_of'] = row['as_of_date']
            c.at[code,'registry_source_url'] = row['source_url']
            for kind in ('founder','director','phone'):
                for token in row[kind+'_tokens'].split('|'):
                    if not token:
                        continue
                    if not re.fullmatch(r'[a-f0-9]{32,64}', token):
                        raise ValueError('Supply pseudonymous tokens (hex), never names or phone numbers.')
                    linked_registry[kind, token].add(code)
            if addr:
                linked_registry['address',addr].add(code)
        c = c.reset_index()

    # Supplemental public company locations support geographic comparisons.
    # They do not confer registry verification or create affiliation links.
    locations_csv = RAW / 'company_locations.csv'
    if locations_csv.exists():
        locations = pd.read_csv(locations_csv, dtype=str).fillna('')
        if locations['company_stir'].duplicated().any():
            raise ValueError('One company location record per STIR is required.')
        locations = locations[locations['company_stir'].isin(c['company_stir'])]
        c = c.set_index('company_stir')
        for row in locations.to_dict('records'):
            code = row['company_stir']
            if c.at[code, 'registry_verified']:
                continue
            if row['region'] and (not row['location_source_url'].startswith('https://')
                                  or not day(row['location_checked_at'])):
                raise ValueError(f'Missing location source or check date for {code}')
            for field in ('region', 'address', 'location_source_url', 'location_source_type',
                          'location_source_as_of', 'location_checked_at',
                          'location_status', 'location_notes'):
                c.at[code, field] = row[field] or None
            c.at[code, 'address_normalized'] = normalized_address(row['address'])
        c = c.reset_index()

    bid_groups = {k:g.to_dict('records') for k,g in b.groupby('tender_id',sort=False)}
    dated_lots = defaultdict(list)
    pair_dates = defaultdict(list)
    gap_history = defaultdict(list)
    gaps = {}
    for row in t.to_dict('records'):
        key = row['tender_id']
        group = tuple(sorted(x['company_stir'] for x in bid_groups.get(key, [])))
        day_visible = row['award_date']
        segment = tuple(row[f] for f in GROUP_FIELDS)
        reserves = [x['bid_price_uzs'] for x in bid_groups.get(key, [])
                    if x['is_reserve'] and not x['is_disqualified'] and pd.notna(x['bid_price_uzs'])]
        if row['bid_coverage']=='complete' and len(reserves)==1 and pd.notna(row['winning_price_uzs']):
            won = row['winning_price_uzs']
            gaps[key] = (reserves[0]-won)/won
            if day_visible and all(pd.notna(s) for s in segment) and row['cohort']=='catalog_2026':
                gap_history[segment].append((day_visible,gaps[key]))
        if row['bid_coverage']=='complete' and day_visible and row['cohort']=='catalog_2026':
            for pair in combinations(group,2):
                pair_dates[pair].append(day_visible)
            if all(pd.notna(s) for s in segment) and len(group)>=2:
                dated_lots[segment,group].append((day_visible,row['winner_stir']))
    links = []
    for (a,z), days in sorted(pair_dates.items()):
        if len(days)>=2:
            links.append((a,z,'co_bid',len(days),min(days),max(days),None,'https://tender.mc.uz/tender-list'))
    registry_edges = {}
    for (kind,_), members in linked_registry.items():
        for a,z in combinations(sorted(members),2):
            as_of=max(registry_as_of[a],registry_as_of[z])
            registry_edges[a,z,kind]=as_of
    for (a,z,kind), as_of in sorted(registry_edges.items()):
        links.append((a,z,'shared_'+kind,len(pair_dates.get((a,z),[])),None,None,as_of,'https://registr.stat.uz/'))
    cl = pd.DataFrame(links,columns=LINK_COLUMNS)

    features=[]
    keys = ['tender_id','lot_number','cohort','published_date','award_date','bid_coverage','is_road_candidate']
    for row in t.to_dict('records'):
        key=row['tender_id']
        observed = bid_groups.get(key, [])
        complete = row['bid_coverage']=='complete'
        eligible = [x for x in observed if not x['is_disqualified']]
        prices = [x['bid_price_uzs'] for x in eligible if pd.notna(x['bid_price_uzs'])]
        won = row['winning_price_uzs']
        group = tuple(sorted(x['company_stir'] for x in observed))
        segment = tuple(row[f] for f in GROUP_FIELDS)
        when = row['award_date']
        history, rotation = None, None
        if complete and when and len(group)>=2 and row['cohort']=='catalog_2026' and all(pd.notna(s) for s in segment):
            records = sorted(x for x in dated_lots.get((segment,group),[]) if x[0] < when and x[1])
            history = sum(1 for d,w in dated_lots.get((segment,group),[]) if d < when)
            # The current result and the preceding results cover the complete
            # group, without counting ties or other observations on the same day.
            k=len(group)
            latest=records[-(k-1):]
            window=latest+[(when,row['winner_stir'])]
            if len(window)==k and row['winner_stir'] and len({d for d,w in window})==k:
                rotation=int(len({w for d,w in window})==k)
        coverage = sum(bool(when and registry_as_of.get(s,'9999-12-31')<=when) for s in group)
        linked = None
        if complete and len(group)>=2 and coverage==len(group):
            linked=len({s for a,z in combinations(group,2) for s in (a,z)
                        if any(registry_edges.get((a,z,k),'9999-12-31')<=when
                               for k in ('founder','director','phone','address'))})
        count = row['portal_bidders']
        if pd.isna(count) and complete:
            count=len(observed)
        gap = gaps.get(key)
        prior_gaps = [value for d, value in gap_history.get(segment, []) if d < when] if when and gap is not None else []
        typical_gap = median(prior_gaps) if len(prior_gaps) >= 5 else None
        features.append(dict(
            **{k:row[k] for k in keys}, observed_bids=len(observed), n_bidders=count,
            one_bidder=int(count==1) if pd.notna(count) else None,
            cv_bids=pstdev(prices)/mean(prices) if complete and len(prices)>=2 else None,
            rel_distance=gap, rel_distance_baseline=typical_gap,
            rel_distance_vs_history=(gap-typical_gap) if typical_gap is not None else None,
            discount=1-won/row['starting_price_uzs'] if pd.notna(won) else None,
            group_repeat=history,winner_rotation=rotation,
            registry_covered_bidders=coverage,linked_bidders=linked))
    f=pd.DataFrame(features)
    for name in ('n_bidders','one_bidder','group_repeat','winner_rotation','linked_bidders'):
        f[name]=f[name].astype('Int64')
    for name in ('cv_bids','rel_distance','rel_distance_baseline','rel_distance_vs_history','discount'):
        f[name]=pd.to_numeric(f[name]).astype(float)
    for name,df in [('tenders',t),('bids',b),('companies',c),('company_links',cl)]:
        df.to_csv(OUT/f'{name}.csv',index=False,encoding='utf-8')
    f.to_parquet(OUT/'features.parquet',index=False)
    assert t.tender_id.is_unique and f.tender_id.is_unique
    assert set(f.tender_id)==set(t.tender_id)
    assert set(b.tender_id)<=set(t.tender_id)
    assert set(b.company_stir)==set(c.company_stir)
    assert set(cl.company_a_stir)|set(cl.company_b_stir) <= set(c.company_stir)
    assert not b.duplicated(['tender_id','company_stir']).any()
    assert b.loc[b.is_winner.eq(True),'tender_id'].is_unique
    print(json.dumps(dict(raw_catalog=len(catalog),retained_tenders=len(t),bids=len(b),
                          companies=len(c),links=len(cl),cleanup=tracked),
                     indent=2,ensure_ascii=False))
if __name__ == '__main__':
    main()
