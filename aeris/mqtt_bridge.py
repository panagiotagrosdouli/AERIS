"""TLS MQTT subscriber forwarding validated real observations to local API."""
import os,ssl,json,logging,urllib.request,urllib.error
from .api import Observation

def api_headers():
    headers={"Content-Type":"application/json"}
    token=os.environ.get("AERIS_API_TOKEN")
    if token:headers["Authorization"]="Bearer "+token
    return headers

def main():
    import paho.mqtt.client as mqtt
    logging.basicConfig(level=logging.INFO)
    host=os.environ["AERIS_MQTT_HOST"]
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(os.environ["AERIS_MQTT_USERNAME"],os.environ["AERIS_MQTT_PASSWORD"])
    client.tls_set_context(ssl.create_default_context(cafile=os.environ.get("AERIS_MQTT_CA")))
    def on_connect(c,userdata,flags,reason_code,properties):
        if reason_code.is_failure:
            logging.error("MQTT rejected: %s",reason_code)
            return
        c.subscribe("aeris/observations",qos=1)
    def on_message(c,userdata,msg):
        if msg.retain:
            logging.warning("Ignoring retained observation")
            return
        if len(msg.payload)>16384:
            logging.warning("Observation payload too large")
            return
        try:
            obs=Observation.model_validate_json(msg.payload)
            request=urllib.request.Request("http://127.0.0.1:8000/observations",data=obs.model_dump_json().encode(),headers=api_headers())
            with urllib.request.urlopen(request,timeout=10) as response:
                logging.info("Stored observation: HTTP %s",response.status)
        except urllib.error.HTTPError as e:
            logging.warning("Observation rejected: HTTP %s",e.code)
        except Exception as e:
            logging.error("Observation not delivered: %s",type(e).__name__)
    client.on_connect=on_connect
    client.on_message=on_message
    client.connect(host,8883,60)
    client.loop_forever()
if __name__=="__main__": main()
