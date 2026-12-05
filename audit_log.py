import os, re
from datetime import datetime, timedelta, timezone

path = r'trading_log.txt'
size = os.path.getsize(path)

# Read last 200KB to get a good sample
with open(path, 'rb') as f:
    f.seek(max(0, size - 200000))
    raw = f.read().decode('utf-8', errors='replace')

lines = raw.split('\n')
lines = lines[1:]  # drop possibly partial first line

print('=== LAST 100 LOG LINES ===')
for l in lines[-100:]:
    print(l)

# Analyse the whole tail
print('\n=== ANALYSIS ===')
buys3d = 0
sells3d = 0
errors = []
warnings = []
timestamps = []
cutoff = datetime.now(timezone.utc) - timedelta(days=3)

TS_PATTERN = re.compile(r'(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})')

for line in lines:
    m = TS_PATTERN.search(line)
    if m:
        try:
            ts = datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            timestamps.append(ts)
            if ts >= cutoff:
                if 'BUY' in line or 'buy' in line.lower():
                    buys3d += 1
                if 'SELL' in line or 'sell' in line.lower():
                    sells3d += 1
        except:
            pass
    if ' ERROR ' in line or line.strip().startswith('ERROR'):
        errors.append(line.strip())
    if ' WARNING ' in line or line.strip().startswith('WARNING'):
        warnings.append(line.strip())

print(f'BUYs in last 3 days (from tail): {buys3d}')
print(f'SELLs in last 3 days (from tail): {sells3d}')
print(f'Total timestamps found in tail: {len(timestamps)}')
if timestamps:
    print(f'Earliest ts in tail: {min(timestamps)}')
    print(f'Latest ts in tail: {max(timestamps)}')

# Gap analysis
if len(timestamps) > 1:
    timestamps.sort()
    max_gap = timedelta(0)
    gap_at = None
    for i in range(1, len(timestamps)):
        gap = timestamps[i] - timestamps[i-1]
        if gap > max_gap:
            max_gap = gap
            gap_at = timestamps[i]
    print(f'Max gap between log entries: {max_gap} (at {gap_at})')
    gaps_over_5min = [(timestamps[i], timestamps[i]-timestamps[i-1]) for i in range(1,len(timestamps)) if (timestamps[i]-timestamps[i-1]).total_seconds() > 300]
    print(f'Gaps > 5 min: {len(gaps_over_5min)}')
    for g in gaps_over_5min[:10]:
        print(f'  Gap at {g[0]}: {g[1]}')

print(f'\nERRORS found ({len(errors)}):')
for e in errors[:20]:
    print(f'  {e}')

print(f'\nWARNINGS found ({len(warnings)}):')
for w in warnings[:20]:
    print(f'  {w}')
