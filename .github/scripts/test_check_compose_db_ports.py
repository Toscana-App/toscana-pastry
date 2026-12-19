import unittest

from check_compose_db_ports import violations


def _config(**db):
    return {"services": {"db": db}}


class ComposeDbPortsTest(unittest.TestCase):
    def test_loopback_port_is_allowed(self):
        config = _config(ports=[{"host_ip": "127.0.0.1", "target": 5432, "published": "5432"}])
        self.assertEqual(violations(config), [])

    def test_ipv6_loopback_is_allowed(self):
        config = _config(ports=[{"host_ip": "::1", "target": 5432, "published": "5432"}])
        self.assertEqual(violations(config), [])

    def test_no_published_ports_is_allowed(self):
        self.assertEqual(violations(_config()), [])

    def test_port_without_host_ip_binds_every_interface(self):
        config = _config(ports=[{"target": 5432, "published": "5432"}])
        self.assertEqual(len(violations(config)), 1)

    def test_explicit_all_interfaces_is_rejected(self):
        config = _config(ports=[{"host_ip": "0.0.0.0", "target": 5432, "published": "5432"}])
        self.assertEqual(len(violations(config)), 1)

    def test_lan_address_is_rejected(self):
        config = _config(ports=[{"host_ip": "192.168.1.10", "target": 5432, "published": "5432"}])
        self.assertEqual(len(violations(config)), 1)

    def test_host_network_mode_is_rejected(self):
        self.assertEqual(len(violations(_config(network_mode="host"))), 1)

    def test_missing_db_service_is_rejected(self):
        self.assertEqual(len(violations({"services": {}})), 1)


if __name__ == "__main__":
    unittest.main()
