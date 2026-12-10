"""Continuous mutual-TLS MQTT test for SmartObserverPlus MicroPython.

The script uses wired Ethernet to connect with MQTT broker through secure TLS (MQTTS). 
Authentication is performed through client certificate. The certificate data needs to be
embedded in this Python script in variables CA_CERT, CLIENT_CERT and CLIENT_KEY. You need to 
open the three certificate files (CA, CERT and KEY) files with a text editor, and copy-paste
their contents to this script.

You also need to change the address of the MQTT broker in variable BROKER_HOST.

MQTT Username and Password are not used in this example.

The script attempts to establish connection to the broker and keep it open, and then every 
minute it sends out a payload. Right now the payload consists of only input voltage measurement.

The data payload format and MQTT topic are modeled similar to USGS standards. 

Works with SmartObserverPlus firmware version 1.3.0 or higher.
"""

import json
import logger
import mqtt

# Connection settings
SITE_ID = "SOP-Test-1"
BROKER_HOST = "mqtt.example.com"
BROKER_PORT = 8883
CLIENT_ID = SITE_ID
TOPIC = "tid/prodv1/data/" + SITE_ID
NETIF = logger.NETIF_ETHERNET
COORDINATES = [15, 45.7]
RECORD_START = 1
RECONNECT_DELAY_MS = 5000

# TODO: fill certificate contents here
CA_CERT = """-----BEGIN CERTIFICATE-----
  PUT CERTIFICATE CONTENT HERE
-----END CERTIFICATE-----
"""

CLIENT_CERT = """-----BEGIN CERTIFICATE-----
  PUT CERTIFICATE CONTENT HERE
-----END CERTIFICATE-----
"""

CLIENT_KEY = """-----BEGIN RSA PRIVATE KEY-----
  PUT KEY CONTENT HERE
-----END RSA PRIVATE KEY-----
"""

ERRORS = {
    -1: "no free MQTT connection",
    -2: "network interface not ready",
    -3: "DNS lookup or TCP connection failed",
    -4: "TLS handshake failed (check UTC clock, hostname and certificates)",
    -5: "timeout",
    -6: "connection lost (check broker logs and certificate policy)",
    -7: "MQTT protocol error",
    -8: "not connected",
    -9: "out of memory",
    -10: "previous MQTT operation still busy",
    -11: "subscription rejected",
    -12: "connection closed",
    -21: "broker refused protocol version",
    -22: "broker refused client ID",
    -23: "broker unavailable",
    -24: "broker refused username/password",
    -25: "broker refused authorization (check certificate activation and policy)",
}


def fail(operation, code):
    raise RuntimeError("%s failed: %s (%s)" %
                       (operation, ERRORS.get(code, "unknown MQTT error"), code))


def utc_timestamp():
    timestamp = logger.get_timestamp()
    if timestamp is None or timestamp is False or timestamp <= 0:
        raise RuntimeError("Logger UTC clock is unavailable")
    return timestamp


def utc_iso(timestamp):
    days = timestamp // 86400
    seconds = timestamp % 86400
    year = 1970
    while True:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        year_days = 366 if leap else 365
        if days < year_days:
            break
        days -= year_days
        year += 1
    month_days = (31, 29 if leap else 28, 31, 30, 31, 30,
                  31, 31, 30, 31, 30, 31)
    month = 1
    for count in month_days:
        if days < count:
            break
        days -= count
        month += 1
    hour = seconds // 3600
    seconds = seconds % 3600
    minute = seconds // 60
    second = seconds % 60
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % (
        year, month, days + 1, hour, minute, second)


def wait_for_minute():
    target = (utc_timestamp() // 60 + 1) * 60
    while True:
        now = utc_timestamp()
        if now >= target:
            # Skip any minutes lost to a forward clock adjustment.
            return now - now % 60
        logger.delay_ms(100)


def make_payload(record, observation_time):
    voltage = logger.get_status()["runtime"]["input_voltage"] / 1000.0
    return json.dumps({
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": COORDINATES},
        "properties": {
            "loggerID": SITE_ID,
            "publish_ts": utc_iso(utc_timestamp()),
            "observationNames": ["record", "BV"],
            "observations": {
                utc_iso(observation_time): [record, voltage],
            },
        },
    })


def main():
    record = RECORD_START
    while True:
        handle = None
        try:
            print("Connecting to", BROKER_HOST, BROKER_PORT, "as", CLIENT_ID)
            result = mqtt.connect(
                NETIF, BROKER_HOST, BROKER_PORT, CLIENT_ID,
                tls=True,
                ca_cert=CA_CERT,
                client_cert=CLIENT_CERT,
                client_key=CLIENT_KEY,
                keepalive=60,
                clean_session=True,
                timeout=30,
            )
            if result <= 0:
                fail("connect", result)
            handle = result
            print("Connected with mutual TLS over Ethernet")
            while True:
                observation_time = wait_for_minute()
                payload = make_payload(record, observation_time)
                # Consume the number before publishing: a lost PUBACK can mean
                # the broker received this record even though publish fails.
                record += 1
                result = mqtt.publish(handle, TOPIC, payload, 1, False)
                if result != 0:
                    fail("publish", result)
                print("PUBACK received:", TOPIC, payload)
        except Exception as error:
            print("MQTT test error:", error)
        finally:
            if handle is not None:
                mqtt.close(handle)
        logger.delay_ms(RECONNECT_DELAY_MS)


if __name__ == "__main__":
    main()
