"""Unit tests for Linux, macOS, and Android Termux parsers and platform fallbacks."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from netpulse.checks._system import (
    freq_mhz_to_band_channel,
    is_termux,
    rssi_dbm_to_pct,
)
from netpulse.checks import bandwidth, channel_scan, dns_bench, net_env, ping_jitter, traceroute, wifi_link


class TestSystemHelpers(unittest.TestCase):
    def test_is_termux_env_detection(self) -> None:
        self.assertTrue(is_termux({"TERMUX_VERSION": "0.118.0"}))
        self.assertTrue(is_termux({"PREFIX": "/data/data/com.termux/files/usr"}))
        self.assertTrue(is_termux({"HOME": "/data/data/com.termux/files/home"}))
        self.assertFalse(is_termux({"HOME": "/home/alice", "PREFIX": "/usr"}))

    def test_freq_mhz_to_band_channel(self) -> None:
        self.assertEqual(freq_mhz_to_band_channel(2412), ("2.4 GHz", 1))
        self.assertEqual(freq_mhz_to_band_channel(2437), ("2.4 GHz", 6))
        self.assertEqual(freq_mhz_to_band_channel(2484), ("2.4 GHz", 14))
        self.assertEqual(freq_mhz_to_band_channel(5180), ("5 GHz", 36))
        self.assertEqual(freq_mhz_to_band_channel(5745), ("5 GHz", 149))
        self.assertEqual(freq_mhz_to_band_channel(5975), ("6 GHz", 5))
        self.assertEqual(freq_mhz_to_band_channel(6135), ("6 GHz", 37))
        self.assertEqual(freq_mhz_to_band_channel(900), (None, None))
        self.assertEqual(freq_mhz_to_band_channel(None), (None, None))

    def test_rssi_dbm_to_pct(self) -> None:
        self.assertEqual(rssi_dbm_to_pct(-50), 100)
        self.assertEqual(rssi_dbm_to_pct(-60), 80)
        self.assertEqual(rssi_dbm_to_pct(-100), 0)
        self.assertEqual(rssi_dbm_to_pct(-120), 0)
        self.assertIsNone(rssi_dbm_to_pct(None))


class TestTermuxAdapters(unittest.TestCase):
    def test_parse_termux_wifi_connection(self) -> None:
        sample = json.dumps(
            {
                "bssid": "c8:3a:35:19:4f:a2",
                "frequency_mhz": 5180,
                "link_speed_mbps": 1201,
                "rssi": -57,
                "ssid": "HomeFiber_5G",
                "supplicant_state": "COMPLETED",
            }
        )
        m = wifi_link.parse_termux_wifi_connection(sample)
        assert m is not None
        self.assertEqual(m["ssid"], "HomeFiber_5G")
        self.assertEqual(m["band"], "5 GHz")
        self.assertEqual(m["channel"], 36)
        self.assertEqual(m["est_rssi_dbm"], -57)
        self.assertEqual(m["signal_pct"], 86)
        self.assertEqual(m["wifi_gen"], "Wi-Fi 6")

        unknown = json.dumps(
            {
                "bssid": "02:00:00:00:00:00",
                "frequency_mhz": 5975,
                "link_speed_mbps": 866,
                "rssi": -65,
                "ssid": "<unknown ssid>",
                "supplicant_state": "COMPLETED",
            }
        )
        m2 = wifi_link.parse_termux_wifi_connection(unknown)
        assert m2 is not None
        self.assertIsNone(m2["ssid"])
        self.assertIsNone(m2["bssid"])
        self.assertEqual(m2["band"], "6 GHz")
        self.assertEqual(m2["channel"], 5)
        self.assertEqual(m2["wifi_gen"], "Wi-Fi 6E")

    def test_parse_termux_wifi_scan(self) -> None:
        raw = json.dumps(
            [
                {
                    "bssid": "11:22:33:44:55:66",
                    "frequency_mhz": 5180,
                    "rssi": -58,
                    "ssid": "HomeFiber_5G",
                    "channel_width_mhz": 2,
                },
                {
                    "bssid": "aa:bb:cc:dd:ee:ff",
                    "frequency_mhz": 2437,
                    "rssi": -72,
                    "ssid": "<unknown ssid>",
                    "channel_width_mhz": 20,
                },
            ]
        )
        nets = channel_scan.parse_termux_wifi_scan(raw)
        self.assertEqual(len(nets), 2)
        self.assertEqual(nets[0]["band"], "5 GHz")
        self.assertEqual(nets[0]["channel"], 36)
        self.assertEqual(nets[0]["width_mhz"], 80)
        self.assertEqual(nets[1]["ssid"], "")
        self.assertEqual(nets[1]["channel"], 6)
        self.assertEqual(nets[1]["width_mhz"], 20)

    def test_android_proc_net_route_and_bandwidth_skip(self) -> None:
        route_txt = (
            "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
            "wlan0\t00000000\t0101A8C0\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"
        )
        self.assertEqual(ping_jitter.parse_proc_net_route(route_txt), "192.168.1.1")

        with (
            mock.patch.object(bandwidth, "IS_WINDOWS", False),
            mock.patch.object(bandwidth, "IS_MACOS", False),
            mock.patch.object(bandwidth, "is_termux", return_value=True),
            mock.patch.object(bandwidth, "_collect_linux_bandwidth", return_value=None),
        ):
            res = bandwidth.run_bandwidth(sample_seconds=0.2)
            self.assertEqual(res.status, "skipped")
            self.assertIn("SELinux", res.summary)

    def test_termux_missing_traceroute_skips_with_hint(self) -> None:
        with (
            mock.patch.object(traceroute, "IS_WINDOWS", False),
            mock.patch.object(traceroute, "is_termux", return_value=True),
            mock.patch.object(traceroute, "run_command", side_effect=FileNotFoundError("no traceroute")),
        ):
            res = traceroute.run_traceroute("1.1.1.1")
            self.assertEqual(res.status, "skipped")
            self.assertIn("pkg install traceroute", res.summary)

    def test_termux_missing_api_skips_wifi_and_scan(self) -> None:
        with (
            mock.patch.object(wifi_link, "IS_WINDOWS", False),
            mock.patch.object(wifi_link, "is_termux", return_value=True),
            mock.patch.object(wifi_link, "run_command", side_effect=FileNotFoundError("missing")),
        ):
            res = wifi_link.run_wifi_link()
            self.assertEqual(res.status, "skipped")
            self.assertIn("pkg install termux-api", res.summary)

        with (
            mock.patch.object(channel_scan, "IS_WINDOWS", False),
            mock.patch.object(channel_scan, "is_termux", return_value=True),
            mock.patch.object(channel_scan, "run_command", side_effect=FileNotFoundError("missing")),
        ):
            res2 = channel_scan.run_channel_scan()
            self.assertEqual(res2.status, "skipped")
            self.assertIn("pkg install termux-api", res2.summary)


class TestMacOSAdapters(unittest.TestCase):
    SAMPLE_PROFILER = json.dumps(
        {
            "SPAirPortDataType": [
                {
                    "spairport_airport_interfaces": [
                        {
                            "_name": "en0",
                            "spairport_current_network_information": {
                                "_name": "<redacted>",
                                "spairport_network_channel": "36 (5GHz, 80MHz)",
                                "spairport_network_phymode": "802.11ax",
                                "spairport_network_rate": 1200,
                                "spairport_security_mode": "spairport_security_mode_wpa3_personal",
                                "spairport_signal_noise": "-54 dBm / -92 dBm",
                            },
                            "spairport_airport_other_local_wireless_networks": [
                                {
                                    "_name": "Neighbor_5G",
                                    "spairport_network_channel": "40 (5GHz, 80MHz)",
                                    "spairport_network_phymode": "802.11ax",
                                    "spairport_signal_noise": "-68 dBm / -91 dBm",
                                },
                                {
                                    "_name": "Legacy_24",
                                    "spairport_network_channel": "6 (2GHz, 20MHz)",
                                    "spairport_network_phymode": "802.11n",
                                    "spairport_signal_noise": "-75 dBm / -90 dBm",
                                },
                            ],
                        }
                    ]
                }
            ]
        }
    )

    def test_parse_macos_wifi_profiler_and_channel_scan(self) -> None:
        w = wifi_link.parse_macos_wifi_profiler(self.SAMPLE_PROFILER)
        assert w is not None
        self.assertEqual(w["adapter"], "en0")
        self.assertIsNone(w["ssid"])
        self.assertEqual(w["band"], "5 GHz")
        self.assertEqual(w["channel"], 36)
        self.assertEqual(w["est_width_mhz"], 80)
        self.assertEqual(w["est_rssi_dbm"], -54)
        self.assertEqual(w["signal_pct"], 92)
        self.assertEqual(w["auth"], "WPA3-Personal")
        self.assertEqual(w["wifi_gen"], "Wi-Fi 6")

        nets = channel_scan.parse_macos_channel_scan(self.SAMPLE_PROFILER)
        self.assertEqual(len(nets), 3)
        self.assertEqual(nets[0]["ssid"], "")
        self.assertEqual(nets[1]["ssid"], "Neighbor_5G")
        self.assertEqual(nets[1]["channel"], 40)
        self.assertEqual(nets[2]["channel"], 6)
        self.assertEqual(nets[2]["band"], "2.4 GHz")

    def test_macos_dns_netstat_lsof_and_ping_flags(self) -> None:
        scutil = (
            "resolver #1\n"
            "  nameserver[0] : 192.168.1.1\n"
            "  nameserver[1] : 1.1.1.1\n"
            "resolver #2\n"
            "  nameserver[0] : 1.1.1.1\n"
        )
        self.assertEqual(dns_bench.parse_scutil_dns(scutil), ["192.168.1.1", "1.1.1.1"])

        netstat_out = (
            "Name  Mtu   Network       Address            Ipkts Ierrs     Ibytes    Opkts Oerrs     Obytes  Coll\n"
            "lo0   16384 <Link#1>                         1000  0       500000     1000     0     500000     0\n"
            "en0   1500  <Link#6>      aa:bb:cc:dd:ee:ff  9000  0      9000000     4000     0    2000000     0\n"
        )
        self.assertEqual(bandwidth.parse_macos_netstat_ib(netstat_out), {"en0": (9000000, 2000000)})

        lsof_out = (
            "COMMAND   PID USER   FD   TYPE DEVICE SIZE/OFF NODE NAME\n"
            "Google    123 user   21u  IPv4 0x1    0t0      TCP  192.168.1.5:51000->1.1.1.1:443 (ESTABLISHED)\n"
            "Google    123 user   22u  IPv4 0x2    0t0      TCP  192.168.1.5:51001->8.8.8.8:443 (ESTABLISHED)\n"
            "Code      456 user   15u  IPv4 0x3    0t0      TCP  127.0.0.1:5000->127.0.0.1:6000 (ESTABLISHED)\n"
        )
        self.assertEqual(bandwidth.parse_lsof_processes(lsof_out), [{"name": "Google", "connections": 2}])

        captured: list[list[str]] = []

        def fake_run(cmd: list[str], timeout: float = 15.0) -> tuple[int, str, str]:
            captured.append(cmd)
            return 0, "64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=14.2 ms", ""

        with (
            mock.patch.object(net_env, "IS_WINDOWS", False),
            mock.patch.object(net_env, "IS_MACOS", True),
            mock.patch.object(net_env, "run_command", side_effect=fake_run),
        ):
            self.assertTrue(net_env.probe_df_ping("1.1.1.1", 1472))
            self.assertIn("-D", captured[0])
            self.assertIn("900", captured[0])


class TestLinuxAdapters(unittest.TestCase):
    def test_parse_linux_iw_link_and_nmcli(self) -> None:
        iw_out = (
            "Connected to c8:3a:35:19:4f:a2 (on wlan0)\n"
            "\tSSID: Lab_6E\n"
            "\tfreq: 5975.0\n"
            "\tsignal: -55 dBm\n"
            "\trx bitrate: 1200.9 MBit/s 80MHz HE-MCS 11 HE-NSS 2\n"
            "\ttx bitrate: 864.7 MBit/s 80MHz HE-MCS 8 HE-NSS 2\n"
        )
        w = wifi_link.parse_linux_iw_link("wlan0", iw_out)
        assert w is not None
        self.assertEqual(w["ssid"], "Lab_6E")
        self.assertEqual(w["band"], "6 GHz")
        self.assertEqual(w["channel"], 5)
        self.assertEqual(w["est_width_mhz"], 80)
        self.assertEqual(w["wifi_gen"], "Wi-Fi 6E")
        self.assertEqual(w["signal_pct"], 90)

        nm_active = "yes:Home\\:WiFi:C8\\:3A\\:35\\:19\\:4F\\:A2:36:5180 MHz:540 Mbit/s:82:WPA3:wlan0\n"
        nm_w = wifi_link.parse_nmcli_wifi_active(nm_active)
        assert nm_w is not None
        self.assertEqual(nm_w["ssid"], "Home:WiFi")
        self.assertEqual(nm_w["bssid"], "c8:3a:35:19:4f:a2")
        self.assertEqual(nm_w["auth"], "WPA3")

        nm_scan = (
            "*:C8\\:3A\\:35\\:19\\:4F\\:A2:Home\\:WiFi:36:5180 MHz:1200 Mbit/s:84:WPA3\n"
            " :10\\:20\\:30\\:40\\:50\\:60:Neighbor5G:40:5200 MHz:540 Mbit/s:62:WPA2\n"
        )
        nets = channel_scan.parse_nmcli_channel_scan(nm_scan)
        self.assertEqual(len(nets), 2)
        self.assertEqual(nets[0]["ssid"], "Home:WiFi")
        self.assertEqual(nets[0]["bssid"], "c8:3a:35:19:4f:a2")
        self.assertEqual(nets[0]["band"], "5 GHz")
        self.assertEqual(nets[1]["channel"], 40)

    def test_linux_resolvectl_and_ss_processes(self) -> None:
        rc_out = (
            "Link 2 (wlan0)\n"
            "Current Scopes: DNS\n"
            "Current DNS Server: 1.1.1.1\n"
            "       DNS Servers: 1.1.1.1 8.8.8.8\n"
            "                    9.9.9.9\n"
        )
        self.assertEqual(dns_bench.parse_resolvectl_dns(rc_out), ["1.1.1.1", "8.8.8.8", "9.9.9.9"])

        ss_out = (
            "tcp ESTAB 0 0 192.168.1.10:50000 1.1.1.1:443 users:((\"chrome\",pid=100,fd=12))\n"
            "tcp ESTAB 0 0 192.168.1.10:50001 8.8.8.8:443 users:((\"chrome\",pid=100,fd=13))\n"
            "tcp ESTAB 0 0 127.0.0.1:40000 127.0.0.1:8080 users:((\"local\",pid=200,fd=5))\n"
            "udp ESTAB 0 0 192.168.1.10:52000 1.1.1.1:443 users:((\"discord\",pid=300,fd=8))\n"
        )
        procs = bandwidth.parse_ss_processes(ss_out)
        self.assertEqual(procs[0], {"name": "chrome", "connections": 2})
        self.assertEqual(procs[1], {"name": "discord", "connections": 1, "udp_endpoints": 1})


if __name__ == "__main__":
    unittest.main()
