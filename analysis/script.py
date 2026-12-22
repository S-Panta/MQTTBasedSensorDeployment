import os
import paho.mqtt.client as mqtt

BROKER = "i2177973.ala.us-east-1.emqxsl.com"
PORT = 8883

from dotenv import load_dotenv

load_dotenv()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Connected")
        client.subscribe("wcwcd/Reservoirs")
    else:
        print(f"Connection failed: {reason_code}")
        print(reason_code.value)
        print(userdata)
        print(properties)


def on_message(client, userdata, msg):
    print(f"{msg.topic}: {msg.payload.decode()}")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="my-client")

client.tls_set(ca_certs="emqxsl-ca.crt")

# If the broker requires a login
client.username_pw_set(os.environ["MQTT_USER"], os.environ["MQTT_PASS"])


client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, keepalive=60)
client.loop_forever()
