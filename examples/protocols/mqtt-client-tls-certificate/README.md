# MQTT Communication with Client Certificate Authentication

## Overview

This example demonstrates how to publish measurements to an MQTT broker over a secure TLS connection using the Geolux SmartObserverPlus datalogger. The script uses wired Ethernet and authenticates with a client certificate and private key.

### Requirements

The application requires a persistent MQTT connection with mutual TLS authentication and transmission of the datalogger's input voltage once per minute. The JSON payload and MQTT topic are modeled after USGS-style data messages.

The example requires SmartObserverPlus firmware version **1.3.0 or higher**, a working Ethernet connectio,n and an MQTT broker configured to accept the supplied client certificate. MQTT username and password authentication are not used in this example.

### Implementation

The application uses a standalone MicroPython script, `mqtt_certificate.py`, with its own continuous execution loop.

The script:

1. Connects to the configured MQTT broker over Ethernet using TLS.
2. Supplies a CA certificate, client certificate, and client private key embedded in the script.
3. Waits for the next UTC minute boundary.
4. Reads the datalogger's input voltage and converts it from millivolts to volts.
5. Creates a JSON message containing the site identifier, coordinates, timestamps, record number, and voltage.
6. Publishes the message with QoS 1 and waits for acknowledgment.
7. Keeps the connection open for subsequent messages.
8. Prints diagnostic information and attempts to reconnect after an error.

## Hardware Setup

- Geolux SmartObserverPlus datalogger running firmware 1.3.0 or higher
- Wired Ethernet connection with access to the MQTT broker
- MQTT broker with TLS and client certificate authentication enabled

The script reads the datalogger's own input voltage; no external sensor is required.

## Network Configuration

The following parameters are defined at the beginning of the script:

```python
SITE_ID = "SOP-Test-1"
BROKER_HOST = "mqtt.example.com"
BROKER_PORT = 8883
CLIENT_ID = SITE_ID
TOPIC = "tid/prodv1/data/" + SITE_ID
NETIF = logger.NETIF_ETHERNET
COORDINATES = [15, 45.7]
RECORD_START = 1
RECONNECT_DELAY_MS = 5000
```

| Parameter | Purpose |
|---|---|
| `SITE_ID` | Site identifier included in the payload and used to construct the default client ID and topic |
| `BROKER_HOST` | MQTT broker hostname; replace the example hostname with the actual address |
| `BROKER_PORT` | MQTT TLS port, set to `8883` by default |
| `CLIENT_ID` | MQTT client identifier, initially equal to `SITE_ID` |
| `TOPIC` | Publication topic, initially `tid/prodv1/data/SOP-Test-1` |
| `NETIF` | Network interface, set to wired Ethernet |
| `COORDINATES` | Site location as `[longitude, latitude]` |
| `RECORD_START` | Initial record number each time the script starts |
| `RECONNECT_DELAY_MS` | Delay before reconnecting after an error, set to 5 seconds |

Configure the datalogger's Ethernet connection and UTC clock before running the script. The script does not configure the network or synchronize the clock itself.

## Certificate Configuration

Open the three certificate/key files in a text editor and copy their complete PEM contents into the corresponding multiline strings:

| Variable | Contents |
|---|---|
| `CA_CERT` | CA certificate used to verify the broker's server certificate |
| `CLIENT_CERT` | Client certificate used to authenticate the datalogger to the broker |
| `CLIENT_KEY` | Private key corresponding to the client certificate |

Replace each placeholder, preserving the complete PEM header, encoded content, footer, and line breaks. The supplied key placeholder uses `BEGIN RSA PRIVATE KEY`; copy the actual key file in the format supported by the firmware.

The broker must trust the client certificate and permit it to publish to the configured topic. The broker hostname must match its server certificate, and the datalogger's UTC clock must be correct for certificate validity checks.

**Note:** The configured script will contain a private key. Keep it private and remove credentials before sharing the script or committing it to a repository.

## MQTT Connection and Publishing

The connection is established using:

```python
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
```

A positive result is used as the connection handle. A result of zero or less is treated as a connection failure.

Each message is sent using:

```python
result = mqtt.publish(handle, TOPIC, payload, 1, False)
```

The final two arguments select **QoS 1** and disable the retained-message flag. A return value of `0` is treated as success, and the script prints `PUBACK received:` followed by the topic and payload.

QoS 1 permits duplicate delivery. If an acknowledgment is lost, the broker may have received a message even though the publish operation reports a failure.

## Measurement Data Format

The input voltage is read using:

```python
voltage = logger.get_status()["runtime"]["input_voltage"] / 1000.0
```

Each payload is a GeoJSON-style `Feature` with a point location and observation data:

```json
{
  "type": "Feature",
  "geometry": {
    "type": "Point",
    "coordinates": [15, 45.7]
  },
  "properties": {
    "loggerID": "SOP-Test-1",
    "publish_ts": "2026-12-10T12:01:00Z",
    "observationNames": ["record", "BV"],
    "observations": {
      "2026-12-10T12:01:00Z": [1, 12.45]
    }
  }
}
```

The values above are illustrative.

- `loggerID`: Configured site identifier.
- `publish_ts`: UTC timestamp captured when the payload is created.
- `observationNames`: Names corresponding to the values in each observation array.
- `record`: Incrementing record number.
- `BV`: Datalogger input voltage in volts.
- `observations`: An object keyed by the observation's UTC minute timestamp, with values ordered as `[record, voltage]`.

Timestamps use the format `YYYY-MM-DDTHH:MM:SSZ`. The topic and payload are modeled after USGS-style messages; this example does not validate compliance with an external data specification.


## Error Handling and Reconnection

Connection and publication errors are converted into readable messages using the script's `ERRORS` dictionary. The script prints `MQTT test error:`, closes an existing connection, waits 5 seconds, and attempts to connect again.

Common diagnostics include:

| Code | Meaning / checks |
|---|---|
| `-2` | Network interface is not ready; check Ethernet configuration and link |
| `-3` | DNS lookup or TCP connection failed; check hostname, routing, and broker port |
| `-4` | TLS handshake failed; check UTC clock, hostname, and certificates |
| `-5` | Operation timed out |
| `-6` | Connection lost; check broker logs and certificate policy |
| `-25` | Broker refused authorization; check certificate activation and publishing permissions |

An unavailable or nonpositive logger timestamp also raises an error. A positive timestamp alone does not establish that the clock is accurate.

The record counter is incremented before publishing. Failed publication attempts can therefore leave gaps in the sequence. The counter continues across reconnections within the same script run and resets to `RECORD_START` when the script restarts.

## SmartObserverPlus Python APIs Demonstrated

| Module | Function / Constant | Purpose |
|---|---|---|
| `mqtt` | `connect()` | Establish an MQTT connection using TLS and client certificates |
| `mqtt` | `publish()` | Publish a JSON measurement with QoS 1 |
| `mqtt` | `close()` | Close the MQTT connection during cleanup |
| `logger` | `NETIF_ETHERNET` | Select the wired Ethernet interface |
| `logger` | `get_timestamp()` | Read the UTC timestamp for scheduling and payload timestamps |
| `logger` | `get_status()` | Read the datalogger's input voltage |
| `logger` | `delay_ms()` | Pace clock checks and delay reconnection attempts |
| `json` | `dumps()` | Serialize the measurement payload |

## Important Notes

- Run `mqtt_certificate.py` on SmartObserverPlus using its firmware-provided `logger` and `mqtt` modules.
- Replace the example broker hostname and all certificate/key placeholders before running the script.
- The example uses its own continuous execution loop rather than SmartObserverPlus lifecycle hooks.
- Only input voltage is measured; the script does not read configured external instruments or store observations in the internal datalog.
- The script does not implement persistent record numbering, offline storage, or application-level replay of failed messages.
- The script does not configure or service a watchdog.
