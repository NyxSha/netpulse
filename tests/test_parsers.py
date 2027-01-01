"""Unit tests for NetPulse CLI/packet parsers and bufferbloat grading."""

from __future__ import annotations

import struct
import unittest

from netpulse.checks.bufferbloat import compute_bloat_grade
from netpulse.checks.channel_scan import parse_channel_scan
from netpulse.checks.dns_bench import build_dns_query, parse_dns_response
from netpulse.checks.ping_jitter import parse_ping_output
from netpulse.checks.traceroute import parse_traceroute
from netpulse.checks.wifi_link import parse_wifi_interface


class TestWifiInterfaceParser(unittest.TestCase):
    def test_english_5ghz_wifi6(self) -> None:
        sample = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 12345678-1234-1234-1234-1234567890ab
    Physical address       : aa:bb:cc:dd:ee:ff
    State                  : connected
    SSID                   : HomeFiber_5G
    BSSID                  : 11:22:33:44:55:66
    Network type           : Infrastructure
    Radio type             : 802.11ax
    Authentication         : WPA2-Personal
    Cipher                 : CCMP
    Connection mode        : Auto Connect
    Band                   : 5 GHz
    Channel                : 36
    Receive rate (Mbps)    : 1201
    Transmit rate (Mbps)   : 866.7
    Signal                 : 88%
"""
        parsed = parse_wifi_interface(sample)
        self.assertEqual(parsed["adapter"], "Intel(R) Wi-Fi 6 AX201 160MHz")
        self.assertEqual(parsed["state"], "connected")
        self.assertEqual(parsed["ssid"], "HomeFiber_5G")
        self.assertEqual(parsed["bssid"], "11:22:33:44:55:66")
        self.assertEqual(parsed["radio_type"], "802.11ax")
        self.assertEqual(parsed["band"], "5 GHz")
        self.assertEqual(parsed["channel"], 36)
        self.assertEqual(parsed["est_width_mhz"], 80)
        self.assertEqual(parsed["rx_mbps"], 1201.0)
        self.assertAlmostEqual(parsed["tx_mbps"], 866.7)
        self.assertEqual(parsed["signal_pct"], 88)
        self.assertEqual(parsed["est_rssi_dbm"], -56)

    def test_24ghz_single_stream(self) -> None:
        sample = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : MediaTek Wi-Fi 6 MT7921 Wireless LAN Card
    State                  : connected
    SSID                   : HomeNet_24G
    AP BSSID               : 22:33:44:55:66:77
    Radio type             : 802.11n
    Band                   : 2.4 GHz
    Channel                : 6
    Receive rate (Mbps)    : 72.2
    Transmit rate (Mbps)   : 65
    Signal                 : 74%
"""
        parsed = parse_wifi_interface(sample)
        self.assertEqual(parsed["adapter"], "MediaTek Wi-Fi 6 MT7921 Wireless LAN Card")
        self.assertEqual(parsed["state"], "connected")
        self.assertEqual(parsed["ssid"], "HomeNet_24G")
        self.assertEqual(parsed["bssid"], "22:33:44:55:66:77")
        self.assertEqual(parsed["radio_type"], "802.11n")
        self.assertEqual(parsed["band"], "2.4 GHz")
        self.assertEqual(parsed["channel"], 6)
        self.assertEqual(parsed["est_width_mhz"], 20)
        self.assertAlmostEqual(parsed["rx_mbps"], 72.2)
        self.assertEqual(parsed["tx_mbps"], 65.0)
        self.assertEqual(parsed["signal_pct"], 74)
        self.assertEqual(parsed["est_rssi_dbm"], -63)

    def test_no_adapter(self) -> None:
        parsed = parse_wifi_interface("There is no wireless interface on the system.")
        self.assertEqual(parsed["state"], "no_adapter")

        zh = parse_wifi_interface("系统上没有无线接口。")
        self.assertEqual(zh["state"], "no_adapter")

    def test_chinese_wifi_interface(self) -> None:
        sample = """
系统上有 1 个接口:

    名称                   : WLAN
    说明                   : Intel(R) Wi-Fi 6 AX201 160MHz
    状态                   : 已连接
    SSID                   : HomeFiber_5G
    BSSID                  : 11:22:33:44:55:66
    无线电类型             : 802.11ax
    波段                   : 5 GHz
    频道                   : 36
    接收速率 (Mbps)        : 1201
    传输速率 (Mbps)        : 866.7
    信号                   : 92%
"""
        parsed = parse_wifi_interface(sample)
        self.assertEqual(parsed["adapter"], "Intel(R) Wi-Fi 6 AX201 160MHz")
        self.assertEqual(parsed["state"], "已连接")
        self.assertEqual(parsed["ssid"], "HomeFiber_5G")
        self.assertEqual(parsed["radio_type"], "802.11ax")
        self.assertEqual(parsed["band"], "5 GHz")
        self.assertEqual(parsed["channel"], 36)
        self.assertEqual(parsed["est_width_mhz"], 80)
        self.assertEqual(parsed["rx_mbps"], 1201.0)
        self.assertAlmostEqual(parsed["tx_mbps"], 866.7)
        self.assertEqual(parsed["signal_pct"], 92)

    def test_chinese_wifi_interface_compact_labels(self) -> None:
        sample = """
系统上有 1 个接口:

    名称                   : WLAN
    描述                   : Intel(R) Wi-Fi 6E AX211 160MHz
    状态                   : 已连接
    SSID                   : Office_5G
    BSSID                  : aa:bb:cc:dd:ee:11
    无线电类型             : 802.11ax
    频段                   : 5 GHz
    信道                   : 149
    接收速率(Mbps)         : 2402
    传输速率(Mbps)         : 1201
    信号                   : 95%
"""
        parsed = parse_wifi_interface(sample)
        self.assertEqual(parsed["adapter"], "Intel(R) Wi-Fi 6E AX211 160MHz")
        self.assertEqual(parsed["state"], "已连接")
        self.assertEqual(parsed["band"], "5 GHz")
        self.assertEqual(parsed["channel"], 149)
        self.assertEqual(parsed["rx_mbps"], 2402.0)
        self.assertEqual(parsed["tx_mbps"], 1201.0)
        self.assertEqual(parsed["est_width_mhz"], 160)
        self.assertEqual(parsed["signal_pct"], 95)


class TestChannelScanParser(unittest.TestCase):
    def test_english_multi_bssid_scan(self) -> None:
        sample = """
Interface name : Wi-Fi
There are 3 networks currently visible.

SSID 1 : HomeFiber
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : 10:20:30:40:50:60
         Signal             : 90%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 36
    BSSID 2                 : 10:20:30:40:50:61
         Signal             : 72%
         Radio type         : 802.11n
         Channel            : 6

SSID 2 :
    Network type            : Infrastructure
    BSSID 1                 : aa:bb:cc:dd:ee:01
         Signal             : 45%
         Radio type         : 802.11n
         Channel            : 11
"""
        nets = parse_channel_scan(sample)
        self.assertEqual(len(nets), 3)
        self.assertEqual(nets[0]["ssid"], "HomeFiber")
        self.assertEqual(nets[0]["channel"], 36)
        self.assertEqual(nets[0]["band"], "5 GHz")
        self.assertEqual(nets[0]["signal_pct"], 90)

        self.assertEqual(nets[1]["ssid"], "HomeFiber")
        self.assertEqual(nets[1]["channel"], 6)
        self.assertEqual(nets[1]["band"], "2.4 GHz")

        self.assertEqual(nets[2]["ssid"], "")
        self.assertEqual(nets[2]["channel"], 11)
        self.assertEqual(nets[2]["signal_pct"], 45)

    def test_congested_24ghz_channel_scan(self) -> None:
        sample = """
Interface name : Wi-Fi
There are 2 networks currently visible.

SSID 1 : NeighborNet
    Network type            : Infrastructure
    BSSID 1                 : 00:11:22:33:44:55
         Signal             : 81%
         Radio type         : 802.11ac
         Band               : 5 GHz
         Channel            : 44

SSID 2 : Router_24
    BSSID 1                 : 66:77:88:99:aa:bb
         Signal             : 62%
         Radio type         : 802.11n
         Band               : 2.4 GHz
         Channel            : 1
"""
        nets = parse_channel_scan(sample)
        self.assertEqual(len(nets), 2)
        self.assertEqual(nets[0]["ssid"], "NeighborNet")
        self.assertEqual(nets[0]["signal_pct"], 81)
        self.assertEqual(nets[0]["channel"], 44)
        self.assertEqual(nets[0]["band"], "5 GHz")
        self.assertEqual(nets[0]["radio_type"], "802.11ac")

        self.assertEqual(nets[1]["ssid"], "Router_24")
        self.assertEqual(nets[1]["channel"], 1)
        self.assertEqual(nets[1]["band"], "2.4 GHz")

    def test_chinese_channel_scan(self) -> None:
        sample = """
接口名称 : WLAN
当前有 2 个网络可见。

SSID 1 : Neighbor_5G
    网络类型                : 结构
    BSSID 1                 : 00:11:22:33:44:55
         信号               : 78%
         无线电类型         : 802.11ac
         波段               : 5 GHz
         频道               : 44

SSID 2 : Home_24
    BSSID 1                 : 66:77:88:99:aa:bb
         信号               : 55%
         无线电类型         : 802.11n
         波段               : 2.4 GHz
         频道               : 6
"""
        nets = parse_channel_scan(sample)
        self.assertEqual(len(nets), 2)
        self.assertEqual(nets[0]["ssid"], "Neighbor_5G")
        self.assertEqual(nets[0]["signal_pct"], 78)
        self.assertEqual(nets[0]["channel"], 44)
        self.assertEqual(nets[0]["band"], "5 GHz")
        self.assertEqual(nets[1]["ssid"], "Home_24")
        self.assertEqual(nets[1]["channel"], 6)
        self.assertEqual(nets[1]["band"], "2.4 GHz")


class TestPingParser(unittest.TestCase):
    def test_english_ping_with_loss_and_spike(self) -> None:
        sample = """
Pinging 192.168.1.1 with 32 bytes of data:
Reply from 192.168.1.1: bytes=32 time<1ms TTL=64
Reply from 192.168.1.1: bytes=32 time=2ms TTL=64
Request timed out.
Reply from 192.168.1.1: bytes=32 time=3ms TTL=64
Reply from 192.168.1.1: bytes=32 time=65ms TTL=64

Ping statistics for 192.168.1.1:
    Packets: Sent = 5, Received = 4, Lost = 1 (20% loss),
Approximate round trip times in milli-seconds:
    Minimum = 0ms, Maximum = 65ms, Average = 17ms
"""
        stats = parse_ping_output(sample)
        self.assertEqual(stats["sent"], 5)
        self.assertEqual(stats["received"], 4)
        self.assertEqual(stats["loss_pct"], 20.0)
        self.assertEqual(stats["samples_ms"], [1.0, 2.0, 3.0, 65.0])
        self.assertEqual(stats["min_ms"], 1.0)
        self.assertEqual(stats["max_ms"], 65.0)
        self.assertAlmostEqual(stats["avg_ms"], 17.75)
        self.assertGreater(stats["jitter_ms"], 0.0)
        self.assertEqual(stats["spikes"], 1)

    def test_generic_ttl_ping_fallback(self) -> None:
        sample = """
Reply 1.1.1.1: size=32 rtt=12ms TTL=56
Reply 1.1.1.1: size=32 rtt=14ms TTL=56
Reply 1.1.1.1: size=32 rtt=13ms TTL=56
Request timed out.
Reply 1.1.1.1: size=32 rtt=15ms TTL=56
"""
        stats = parse_ping_output(sample)
        self.assertEqual(stats["sent"], 5)
        self.assertEqual(stats["received"], 4)
        self.assertEqual(stats["loss_pct"], 20.0)
        self.assertEqual(stats["samples_ms"], [12.0, 14.0, 13.0, 15.0])
        self.assertEqual(stats["min_ms"], 12.0)
        self.assertEqual(stats["max_ms"], 15.0)
        self.assertEqual(stats["avg_ms"], 13.5)
        self.assertAlmostEqual(stats["jitter_ms"], 1.67)
        self.assertEqual(stats["spikes"], 0)

    def test_chinese_ping_output(self) -> None:
        sample = """
正在 Ping 1.1.1.1 具有 32 字节的数据:
来自 1.1.1.1 的回复: 字节=32 时间=12ms TTL=56
来自 1.1.1.1 的回复: 字节=32 时间=14ms TTL=56
来自 1.1.1.1 的回复: 字节=32 时间=13ms TTL=56
请求超时。
来自 1.1.1.1 的回复: 字节=32 时间=15ms TTL=56

1.1.1.1 的 Ping 统计信息:
    数据包: 已发送 = 5，已接收 = 4，丢失 = 1 (20% 丢失)，
往返行程的估计时间(以毫秒为单位):
    最短 = 12ms，最长 = 15ms，平均 = 13ms
"""
        stats = parse_ping_output(sample)
        self.assertEqual(stats["sent"], 5)
        self.assertEqual(stats["received"], 4)
        self.assertEqual(stats["loss_pct"], 20.0)
        self.assertEqual(stats["samples_ms"], [12.0, 14.0, 13.0, 15.0])
        self.assertEqual(stats["min_ms"], 12.0)
        self.assertEqual(stats["max_ms"], 15.0)
        self.assertEqual(stats["avg_ms"], 13.5)
        self.assertEqual(stats["spikes"], 0)

    def test_complete_packet_loss(self) -> None:
        sample = """
Request timed out.
Request timed out.
Packets: Sent = 2, Received = 0, Lost = 2 (100% loss),
"""
        stats = parse_ping_output(sample)
        self.assertEqual(stats["sent"], 2)
        self.assertEqual(stats["received"], 0)
        self.assertEqual(stats["loss_pct"], 100.0)
        self.assertIsNone(stats["avg_ms"])
        self.assertEqual(stats["samples_ms"], [])


class TestTracerouteParser(unittest.TestCase):
    def test_english_traceroute(self) -> None:
        sample = """
Tracing route to 1.1.1.1 over a maximum of 12 hops

  1    <1 ms     1 ms     2 ms  192.168.1.1
  2     9 ms    10 ms    11 ms  10.20.0.1
  3     *        *        *     Request timed out.
  4    24 ms     *       28 ms  1.1.1.1

Trace complete.
"""
        hops = parse_traceroute(sample)
        self.assertEqual(len(hops), 4)
        self.assertEqual(hops[0]["hop"], 1)
        self.assertEqual(hops[0]["ip"], "192.168.1.1")
        self.assertEqual(hops[0]["rtts_ms"], [1.0, 1.0, 2.0])
        self.assertAlmostEqual(hops[0]["avg_ms"], 1.33)
        self.assertFalse(hops[0]["timeout"])

        self.assertEqual(hops[2]["hop"], 3)
        self.assertIsNone(hops[2]["ip"])
        self.assertIsNone(hops[2]["avg_ms"])
        self.assertTrue(hops[2]["timeout"])

        self.assertEqual(hops[3]["hop"], 4)
        self.assertEqual(hops[3]["ip"], "1.1.1.1")
        self.assertEqual(hops[3]["rtts_ms"], [24.0, 28.0])
        self.assertEqual(hops[3]["avg_ms"], 26.0)
        self.assertFalse(hops[3]["timeout"])

    def test_traceroute_all_timeout_hop(self) -> None:
        sample = """
Tracing route to 1.1.1.1 over a maximum of 12 hops

  1     2 ms     2 ms     3 ms  192.168.1.1
  2     *        *        *     Request timed out.
  3     *        *        *
  4    18 ms    19 ms    20 ms  1.1.1.1

Trace complete.
"""
        hops = parse_traceroute(sample)
        self.assertEqual(len(hops), 4)
        self.assertEqual(hops[0]["ip"], "192.168.1.1")
        self.assertTrue(hops[1]["timeout"])
        self.assertEqual(hops[2]["hop"], 3)
        self.assertTrue(hops[2]["timeout"])
        self.assertEqual(hops[3]["ip"], "1.1.1.1")
        self.assertEqual(hops[3]["avg_ms"], 19.0)

    def test_chinese_traceroute(self) -> None:
        sample = """
通过最多 12 个跃点跟踪到 1.1.1.1 的路由

  1     1 ms     1 ms     2 ms  192.168.1.1
  2     *        *        *     请求超时。
  3    18 ms    19 ms    20 ms  1.1.1.1

跟踪完成。
"""
        hops = parse_traceroute(sample)
        self.assertEqual(len(hops), 3)
        self.assertEqual(hops[0]["ip"], "192.168.1.1")
        self.assertTrue(hops[1]["timeout"])
        self.assertEqual(hops[2]["ip"], "1.1.1.1")
        self.assertEqual(hops[2]["avg_ms"], 19.0)


class TestDnsPacketCodec(unittest.TestCase):
    def test_build_dns_query_structure(self) -> None:
        tx_id, packet = build_dns_query("www.example.com", tx_id=0x1A2B)
        self.assertEqual(tx_id, 0x1A2B)
        header = struct.unpack("!HHHHHH", packet[:12])
        self.assertEqual(header, (0x1A2B, 0x0100, 1, 0, 0, 0))
        expected_qname = b"\x03www\x07example\x03com\x00"
        expected_tail = expected_qname + struct.pack("!HH", 1, 1)
        self.assertEqual(packet[12:], expected_tail)

    def test_build_dns_query_rejects_empty_domain(self) -> None:
        with self.assertRaises(ValueError):
            build_dns_query("   ")
        with self.assertRaises(ValueError):
            build_dns_query("bad..domain.com")

    def test_parse_dns_response_validation(self) -> None:
        valid = struct.pack("!HHHHHH", 0xABCD, 0x8180, 1, 1, 0, 0)
        self.assertTrue(parse_dns_response(valid, 0xABCD))

        wrong_tx = struct.pack("!HHHHHH", 0x0001, 0x8180, 1, 1, 0, 0)
        self.assertFalse(parse_dns_response(wrong_tx, 0xABCD))

        not_response = struct.pack("!HHHHHH", 0xABCD, 0x0100, 1, 0, 0, 0)
        self.assertFalse(parse_dns_response(not_response, 0xABCD))

        nxdomain = struct.pack("!HHHHHH", 0xABCD, 0x8183, 1, 0, 0, 0)
        self.assertFalse(parse_dns_response(nxdomain, 0xABCD))

        self.assertFalse(parse_dns_response(b"\xab\xcd", 0xABCD))


class TestBufferbloatGrade(unittest.TestCase):
    def test_grade_boundaries(self) -> None:
        self.assertEqual(compute_bloat_grade(0.0), "A+")
        self.assertEqual(compute_bloat_grade(5.0), "A+")
        self.assertEqual(compute_bloat_grade(5.1), "A")
        self.assertEqual(compute_bloat_grade(15.0), "A")
        self.assertEqual(compute_bloat_grade(15.1), "B")
        self.assertEqual(compute_bloat_grade(30.0), "B")
        self.assertEqual(compute_bloat_grade(30.1), "C")
        self.assertEqual(compute_bloat_grade(60.0), "C")
        self.assertEqual(compute_bloat_grade(60.1), "D")
        self.assertEqual(compute_bloat_grade(120.0), "D")
        self.assertEqual(compute_bloat_grade(120.1), "F")


if __name__ == "__main__":
    unittest.main()
