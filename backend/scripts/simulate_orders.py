"""Optional background worker; tracking also catches up from persisted timestamps."""
import time
from app.db import SessionLocal
from app.services.simulator import tick_all

if __name__ == "__main__":
    print("Order simulator running (Ctrl+C to stop)")
    try:
        while True:
            with SessionLocal() as db:
                tick_all(db)
            time.sleep(2)
    except KeyboardInterrupt:
        print("Stopped")
