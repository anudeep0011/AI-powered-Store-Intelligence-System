import random
from datetime import date, timedelta
from sqlalchemy.orm import Session
from app.models import DailyMetricsModel, POSTransactionModel

def seed_historical_averages(db: Session):
    target_stores = ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]
    base_date = date(2026, 4, 10)
    baseline_conversion = 0.53

    for store_id in target_stores:
        count = db.query(DailyMetricsModel).filter(DailyMetricsModel.store_id == store_id).count()
        if count >= 7:
            continue

        print(f"Seeding 7-day historical averages for store {store_id} conversion_drop anomaly detection baseline...")
        for i in range(1, 8):
            target_date = base_date - timedelta(days=i)
            exists = db.query(DailyMetricsModel).filter(
                DailyMetricsModel.store_id == store_id,
                DailyMetricsModel.date == target_date
            ).first()
            
            if not exists:
                rate = round(baseline_conversion + random.uniform(-0.05, 0.05), 4)
                metric_record = DailyMetricsModel(
                    store_id=store_id,
                    date=target_date,
                    conversion_rate=rate
                )
                db.add(metric_record)
                
    try:
        db.commit()
        print("Historical averages seeding completed successfully.")
    except Exception as e:
        db.rollback()
        print(f"Error seeding historical averages: {e}")


def seed_pos_transactions(db: Session):
    target_stores = ["ST1008", "STORE_BLR_002", "STORE_BLR_001", "ST1076"]
    
    # Check if we already have records in pos_transactions
    count = db.query(POSTransactionModel).count()
    if count >= 24 * len(target_stores):
        print("POS transactions already seeded.")
        return

    import csv
    import os
    from datetime import datetime, timezone

    print("Seeding POS transactions from CSV...")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(base_dir, "Brigade_Bangalore_10_April_26.csv")
    
    if not os.path.exists(csv_path):
        # Fallback to Updated Resources directory if path is different
        csv_path = os.path.join(base_dir, "../Updated Resources/POS - sample transactionsb1e826f.csv")
        if not os.path.exists(csv_path):
            print(f"POS CSV file not found at: {csv_path}")
            return

    # Parse and group by order_id
    transactions = {}
    try:
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                order_id = row.get("order_id")
                if not order_id:
                    continue
                
                order_time = row.get("order_time", "12:00:00")
                total_amount = float(row.get("total_amount", 0.0) or row.get("basket_value_inr", 0.0) or 0.0)
                
                # Reconstruct timestamp as 2026-04-10T{time}Z
                ts_str = f"2026-04-10T{order_time}Z"
                timestamp = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                
                if order_id not in transactions:
                    transactions[order_id] = {
                        "timestamp": timestamp,
                        "basket_value_inr": 0.0
                    }
                transactions[order_id]["basket_value_inr"] += total_amount

        for store_id in target_stores:
            for txn_id, data in transactions.items():
                composite_txn_id = f"{store_id}_{txn_id}"
                exists = db.query(POSTransactionModel).filter(
                    POSTransactionModel.transaction_id == composite_txn_id
                ).first()
                if not exists:
                    db_txn = POSTransactionModel(
                        transaction_id=composite_txn_id,
                        store_id=store_id,
                        timestamp=data["timestamp"],
                        basket_value_inr=round(data["basket_value_inr"], 2)
                    )
                    db.add(db_txn)
        db.commit()
        print(f"Successfully seeded POS transactions for {target_stores}.")
    except Exception as e:
        db.rollback()
        print(f"Error seeding POS transactions: {e}")
