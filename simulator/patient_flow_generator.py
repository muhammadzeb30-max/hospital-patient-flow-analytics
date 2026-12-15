#!/usr/bin/env python3
"""
patient_flow_generator.py
=========================
Simulates hospital admission events and streams them to Azure Event Hubs
over the Kafka protocol. Reads configuration from .env (local) or
environment variables (production).
"""

import json
import logging
import os
import random
import time
import uuid
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from kafka import KafkaProducer

# ---------------------------------------------------------------------------
# Configuration — loaded from .env (project root or parent) or env vars
# ---------------------------------------------------------------------------
load_dotenv()

EVENTHUBS_NAMESPACE = os.environ["EVENTHUBS_NAMESPACE"]
EVENT_HUB_NAME = os.environ["EVENT_HUB_NAME"]
CONNECTION_STRING = os.environ["EVENTHUBS_CONNECTION_STRING"]
EVENTS_PER_SECOND = float(os.environ.get("EVENTS_PER_SECOND", "1"))

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Kafka producer — Event Hubs Kafka endpoint on port 9093
# ---------------------------------------------------------------------------
producer = KafkaProducer(
    bootstrap_servers=[f"{EVENTHUBS_NAMESPACE}:9093"],
    security_protocol="SASL_SSL",
    sasl_mechanism="PLAIN",
    sasl_plain_username="$ConnectionString",
    sasl_plain_password=CONNECTION_STRING,
    value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    retries=5,
    acks="all",
    linger_ms=100,
)

# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------
DEPARTMENTS = [
    "Emergency", "Surgery", "ICU", "Pediatrics",
    "Maternity", "Oncology", "Cardiology",
]
GENDERS = ["Male", "Female"]

# ---------------------------------------------------------------------------
# Dirty-data injector
# ---------------------------------------------------------------------------
def inject_dirty_data(record):
    if random.random() < 0.05:
        record["age"] = random.randint(101, 150)

    if random.random() < 0.05:
        record["admission_time"] = (
            datetime.now(timezone.utc) + timedelta(hours=random.randint(1, 72))
        ).isoformat()

    return record

# ---------------------------------------------------------------------------
# Event generator
# ---------------------------------------------------------------------------
def generate_patient_event():
    admission_time = datetime.now(timezone.utc) - timedelta(hours=random.randint(0, 72))
    discharge_time = admission_time + timedelta(hours=random.randint(1, 72))

    event = {
        "patient_id": str(uuid.uuid4()),
        "gender": random.choice(GENDERS),
        "age": random.randint(1, 100),
        "department": random.choice(DEPARTMENTS),
        "admission_time": admission_time.isoformat(),
        "discharge_time": discharge_time.isoformat(),
        "bed_id": random.randint(1, 500),
        "hospital_id": random.randint(1, 7),
    }

    return inject_dirty_data(event)

# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main():
    interval = 1.0 / EVENTS_PER_SECOND
    log.info(
        "Starting producer to %s/%s (%.1f events/sec)",
        EVENTHUBS_NAMESPACE, EVENT_HUB_NAME, EVENTS_PER_SECOND,
    )

    sent = 0
    try:
        while True:
            event = generate_patient_event()
            future = producer.send(EVENT_HUB_NAME, event)
            future.add_errback(lambda exc: log.error("Send failed: %s", exc))

            sent += 1
            if sent % 60 == 0:
                log.info("Sent %d events so far", sent)

            time.sleep(interval)

    except KeyboardInterrupt:
        log.info("Interrupted after %d events — shutting down gracefully", sent)
    finally:
        producer.flush(timeout=30)
        producer.close(timeout=30)
        log.info("Producer closed")


if __name__ == "__main__":
    main()