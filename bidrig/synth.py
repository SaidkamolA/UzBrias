"""Seeded procurement simulation. Company IDs and money refer to fictional entities."""
from pathlib import Path

import numpy as np
import pandas as pd

REGIONS = ["Ташкент", "Самаркандская область", "Ферганская область",
           "Бухарская область", "Андижанская область"]
CATEGORIES = ["Строительство", "Медикаменты", "Продукты питания", "ИТ",
              "Мебель", "ГСМ", "Транспорт"]
MEDIAN_UZS = np.array([1_200, 280, 140, 340, 125, 220, 490]) * 1_000_000
DEFAULT_SEED = 2026


def generate_data(n_tenders=3000, n_companies=150, seed=DEFAULT_SEED):
    if n_companies < 40 or n_tenders < 1:
        raise ValueError("Нужно не менее 40 компаний и одного тендера")
    rng = np.random.default_rng(seed)
    ids = np.array([f"C{i:04d}" for i in range(1, n_companies + 1)])
    home = rng.integers(5, size=n_companies)
    sector = rng.integers(7, size=n_companies)
    secondary = rng.integers(7, size=n_companies)
    groups = rng.permutation(n_companies)[:23]
    groups = np.split(groups, [5, 9, 14, 18])
    for g, members in enumerate(groups):
        home[members] = g
        sector[members] = g
    # Independent specialists repeatedly qualify for the same regional contracts.
    independent = rng.permutation(np.setdiff1d(np.arange(n_companies), np.concatenate(groups)))
    panels = np.array_split(independent[:min(35, len(independent))], 5)
    for k, panel in enumerate(panels):
        home[panel] = k
        sector[panel] = (k + 2) % len(CATEGORIES)
    efficiency = rng.normal(0, .038, n_companies)
    names = ["Zarafshon", "Ipak", "Turon", "Atlas", "Chinor", "Samar", "Ziyo"]
    companies = pd.DataFrame({
        "company_id": ids,
        "name": [f"ООО «{names[sector[i]]} {i + 101}»" for i in range(n_companies)],
        "region": [REGIONS[r] for r in home],
        "registration_date": (pd.Timestamp("2005-01-01") +
                              pd.to_timedelta(rng.integers(6200, size=n_companies), unit="D")).strftime("%Y-%m-%d"),
        "director": [f"Директор {i + 101}" for i in range(n_companies)],
        "address": [f"{REGIONS[r]}, ул. Навои, {i + 1}" for i, r in enumerate(home)],
        "phone": [f"+998 00 {i + 1000000}" for i in range(n_companies)],
    })
    for g, members in enumerate(groups):
        col = ["address", "director", "phone", "address", "director"][g]
        companies.loc[members[1:3], col] = companies.at[members[0], col]
    # Realistic confounders: shared business centres and outsourced reception.
    for _ in range(n_companies // 8):
        a, b = rng.choice(n_companies, 2, replace=False)
        col = rng.choice(["address", "phone"])
        companies.at[a, col] = companies.at[b, col]

    rotations = [0] * len(groups)
    tenders, bids = [], []
    for i in range(n_tenders):
        tid = f"T{i + 1:05d}"
        date = pd.Timestamp("2023-01-01") + pd.Timedelta(days=i // 3)
        local_market = rng.random() < .33
        g = int(rng.integers(5))
        region = g if local_market and rng.random() < .8 else int(rng.integers(5))
        cat = g if local_market else int(rng.integers(7))
        buyer = int(rng.integers(8))
        panel_market = not local_market and rng.random() < .23
        if panel_market:
            region, cat = g, (g + 2) % len(CATEGORIES)
        entity = f"Заказчик {region + 1}-{buyer + 1:02d}"
        estimated = int(round(MEDIAN_UZS[cat] * rng.lognormal(0, .65) * (1 + i // 3 * .00019), -3))
        active = local_market and rng.random() < .64
        narrow = rng.random() < .115
        participants = []
        leader = None
        banned = set()
        n = int(np.clip(2 + rng.poisson(3.3), 2, 11))
        if local_market:
            members = groups[g]
            if g in (0, 4):
                leader = members[rotations[g] % len(members)]
                if active:
                    rotations[g] += 1
            elif g == 3:
                leader = members[(buyer + region) % len(members)]
            elif g == 2:
                leader = members[buyer % 2]
            else:
                leader = rng.choice(members)
            others = [m for m in members if m != leader]
            if active and g in (2, 3):
                # Typically the other designated supplier abstains on this buyer's lots.
                banned.add(others.pop(0))
                if rng.random() < .6:
                    banned.add(others.pop())
            companions = int(rng.integers(1, min(len(others), n - 1) + 1))
            participants = [leader, *rng.choice(others, companions, replace=False)]
        elif panel_market:
            panel = panels[g]
            size = int(rng.integers(2, min(n, len(panel)) + 1))
            participants = list(rng.choice(panel, size, replace=False))
        weights = (1 + 4 * (home == region)) * (1 + 7 * (sector == cat) + 2 * (secondary == cat))
        weights = weights.astype(float)
        weights[list(set(participants) | banned)] = 0
        participants += list(rng.choice(n_companies, n - len(participants), replace=False,
                                        p=weights / weights.sum()))
        participants = np.array(participants)
        common = rng.normal(.94, .059)
        sigma = rng.uniform(.013, .042) if narrow else rng.uniform(.035, .123)
        ratios = np.clip(common + rng.normal(0, sigma, n) + efficiency[participants], .55, 1.32)
        # Weak/incomplete coordination leaves independent outside bids free to win.
        coordinated_price = active and rng.random() < [.75, .96, .55, .45, .85][g]
        if coordinated_price:
            ratios[0] = np.clip(rng.normal(.94, .047), .76, 1.10)
            margin = rng.uniform(.04, .135)
            for j, company in enumerate(participants[1:], start=1):
                if company in groups[g]:
                    ratios[j] = ratios[0] * (1 + np.clip(rng.normal(margin, .009), .03, .15))
                else:
                    ratios[j] += rng.uniform(.01, .075)
        elif active and g in (0, 2, 3, 4):
            ratios[0] = max(.56, ratios.min() * rng.uniform(.976, 1.0))
        amounts = np.round(estimated * ratios, -2).astype(int)
        win = int(np.argmin(amounts))
        minutes = rng.integers(0, 3 * 1440, n)
        if narrow and rng.random() < .45:
            minutes = rng.integers(0, 85, n)
        if active and rng.random() < (.80 if g == 4 else .35):
            close = rng.integers(120, 4000)
            linked = np.isin(participants, groups[g])
            minutes[linked] = close + rng.integers(0, 12, linked.sum())
        start = date + pd.Timedelta(days=int(rng.integers(3, 9)), hours=8)
        for j, company in enumerate(participants):
            bids.append((tid, ids[company], amounts[j], int(j == win),
                         (start + pd.Timedelta(minutes=int(minutes[j]))).isoformat()))
        tenders.append((tid, entity, REGIONS[region], CATEGORIES[cat], date.date().isoformat(),
                        estimated, n, ids[participants[win]], amounts[win], int(active),
                        f"K{g + 1:02d}" if active else ""))
    tenders = pd.DataFrame(tenders, columns=["tender_id", "procuring_entity", "region", "category",
                           "announce_date", "estimated_price", "n_bidders", "winner_id", "winning_bid",
                           "is_collusive", "cartel_id"])
    bids = pd.DataFrame(bids, columns=["tender_id", "bidder_id", "bid_amount", "is_winner", "submit_time"])
    # Registry order must carry no information about the orchestrating bidder.
    return tenders, bids.sample(frac=1, random_state=seed).reset_index(drop=True), companies


def write_data(path, **kwargs):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    for name, frame in zip(("tenders", "bids", "companies"), generate_data(**kwargs)):
        frame.to_csv(path / f"{name}.csv", index=False)

