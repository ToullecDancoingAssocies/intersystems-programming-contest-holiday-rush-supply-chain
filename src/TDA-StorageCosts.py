"""Track storage intervals as warehouse quantities enter, leave or split."""
from datetime import datetime
from decimal import Decimal
import json
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def issue(run_id, inventory_id, reason, stamp, target=''):
    key = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-storage-issue:' + str(run_id) + ':' + str(inventory_id) + ':' + reason + ':' + str(target)).hex
    if query('SELECT ID FROM SC_Data.TDASimulationEvent WHERE ID=?', key):
        return
    payload = json.dumps({'inventoryId': str(inventory_id), 'reason': reason, 'targetId': str(target)}, separators=(',', ':'))
    query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', key, run_id, 'STORAGE_ISSUE', stamp, 'OPEN', payload)


def rate_from_snapshot(snapshot):
    settings = json.loads(str(snapshot))['settings']
    value = settings['STORAGE_USD_PER_KG_HOUR']['value']
    if value in (None, ''):
        return None
    rate = Decimal(str(value))
    return rate if rate.is_finite() and rate >= 0 else None


def open_segment(run_id, inventory_id, quantity, weight, rate, at):
    quantity = Decimal(str(quantity))
    if weight in (None, '') or rate is None:
        issue(run_id, inventory_id, 'MISSING_WEIGHT_OR_RATE', at)
        return
    weight = Decimal(str(weight))
    if not quantity.is_finite() or quantity <= 0 or not weight.is_finite() or weight <= 0:
        raise ValueError('Invalid storage quantity or weight')
    query('INSERT INTO SC_Data.TDAStorageSegment (ID,RunID,InventoryID,Quantity,UnitWeightKg,RateUSDPerKgHour,StartedAt,EndedAt,EndReason,TargetID) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP),NULL,NULL,NULL)', uuid.uuid4().hex, run_id, inventory_id, str(quantity), str(weight), str(rate), at)


def initialize(run_id, snapshot, at):
    """Called in the game-start transaction with the global stock lock held."""
    rate = rate_from_snapshot(snapshot)
    stocks = query("SELECT i.uid,i.quantity,i.quantityUom,p.UnitWeightKg FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber LEFT JOIN SC_Data.TDAInventoryProvenance p ON p.InventoryID=i.uid WHERE i.quantity>0 AND c.AreaID IN ('A','B') ORDER BY i.uid")
    for inventory_id, quantity, unit, weight in stocks:
        if str(unit).upper() != 'EACH':
            issue(run_id, inventory_id, 'UNSUPPORTED_UNIT', at)
        else:
            open_segment(run_id, inventory_id, quantity, weight, rate, at)


def close(run_id, inventory_id, quantity, at, reason, target):
    """Close up to quantity in FIFO order; report missing tracking explicitly."""
    remaining = Decimal(str(quantity))
    if not remaining.is_finite() or remaining <= 0:
        raise ValueError('Invalid storage closure quantity')
    end = datetime.fromisoformat(str(at))
    rows = query('SELECT ID,Quantity,UnitWeightKg,RateUSDPerKgHour,CAST(StartedAt AS VARCHAR(40)) FROM SC_Data.TDAStorageSegment WHERE RunID=? AND InventoryID=? AND EndedAt IS NULL ORDER BY StartedAt,ID', run_id, inventory_id)
    for segment, amount, weight, rate, started in rows:
        amount = Decimal(str(amount))
        if end < datetime.fromisoformat(str(started)):
            raise ValueError('Storage time cannot move backwards')
        take = min(remaining, amount)
        if take == amount:
            query('UPDATE SC_Data.TDAStorageSegment SET EndedAt=CAST(? AS TIMESTAMP),EndReason=?,TargetID=? WHERE ID=?', at, reason, target, segment)
        else:
            query('UPDATE SC_Data.TDAStorageSegment SET Quantity=? WHERE ID=?', str(amount-take), segment)
            query('INSERT INTO SC_Data.TDAStorageSegment (ID,RunID,InventoryID,Quantity,UnitWeightKg,RateUSDPerKgHour,StartedAt,EndedAt,EndReason,TargetID) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP),CAST(? AS TIMESTAMP),?,?)', uuid.uuid4().hex, run_id, inventory_id, str(take), str(weight), str(rate), str(started), at, reason, target)
        remaining -= take
        if remaining == 0:
            break
    if remaining:
        issue(run_id, inventory_id, 'MISSING_OPEN_QUANTITY', at, target)
    return remaining
