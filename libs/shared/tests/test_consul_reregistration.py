"""The registration watchdog restores an instance that Consul has removed."""
import threading

from shared.service_discovery.consul import ConsulUnavailableError, keep_registered


class FakeClient:
    def __init__(self, states, stop):
        self.states = list(states)  # what is_registered returns on each check
        self.stop = stop
        self.registrations = 0
        self.config = type("Config", (), {"service_id": "budget-service-1"})()

    def is_registered(self):
        state = self.states.pop(0)
        if not self.states:
            self.stop.set()
        if isinstance(state, Exception):
            raise state
        return state

    def register(self):
        self.registrations += 1


def run(states):
    stop = threading.Event()
    client = FakeClient(states, stop)
    keep_registered(client, stop, interval=0)
    return client


def test_registers_again_when_consul_dropped_the_instance():
    assert run([True, False, True]).registrations == 1


def test_does_not_register_while_instance_is_present():
    assert run([True, True, True]).registrations == 0


def test_survives_unavailable_consul():
    assert run([ConsulUnavailableError("down"), False]).registrations == 1
