"""A session with everything connected, for the pictures: Zwift Click, Shimano Di2 and riding app."""
from types import SimpleNamespace

# What MyWhoosh 5.7.0 announces when it connects.
MYWHOOSH_BUTTONS = (1, 2, 3, *range(16, 26), 64)


def connect_controllers(w):
    controller, link = w.controller, w.controller.di2
    controller.config["devices"] = "both"
    controller.config["di2"].update(address="F1:22:33:44:55:66", name="RDR8150 4821")
    w.devices_choice.setCurrentIndex(w.devices_choice.findData("both"))
    controller.connected, controller.battery, controller.last_pressed = True, 80, ("y",)
    link.connected, link.mode, link.battery = True, "buttons", 82
    link.last_pressed = ("di2_right_inner",)


def connect_app(w, app_id="mywhoosh", name="MyWhoosh", buttons=MYWHOOSH_BUTTONS):
    """The riding app as Swift Click lists it once connected; nothing listens on the network."""
    w.is_ready = True
    w.service_task = SimpleNamespace(done=lambda: False)
    w.shifter.connected_apps = lambda: [
        {"id": app_id, "name": name, "version": "", "buttons": list(buttons)}]


def disconnect_app(w):
    w.is_ready, w.service_task = False, None
