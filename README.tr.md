# NetPulse

[![CI](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NyxSha/netpulse/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![Platform Windows | Linux | macOS | Termux](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS%20%7C%20Termux-0078d4)
![Dependencies None](https://img.shields.io/badge/dependencies-zero-10b981)
![License MIT](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | Türkçe | [简体中文](README.zh-CN.md)

**Windows, Linux, macOS ve Android Termux için modern TUI CLI, yerel Workbench Web Paneli, SQLite geçmişi ve canlı kesinti izleyicisiyle sıfır bağımlılıklı Wi-Fi ve ağ darboğaz tanılama aracı.**

NetPulse, internetinizin *nerede* yavaşladığını tespit eder: Wi-Fi radyo/bağlantı sınırları, çakışan RF kanalları, yerel yönlendirici gecikme sıçramaları, çift yönlü (indirme/yükleme) bufferbloat, CGNAT / Çift NAT, Path MTU parçalanması, ISS yönlendirme atlamaları, DNS yönlendirme (NXDOMAIN hijacking), çoklu akış hız limitleri ve arka plan uygulamalarını yalnızca **Python standart kütüphanesi** ile analiz eder.

![NetPulse v0.2.0 Workbench Web Paneli](docs/screenshots/dashboard.png)

---

## Öne Çıkan Yenilikler (v0.2.0)

- **%100 Sıfır Bağımlılık** — Python 3.10+ stdlib + saf HTML/CSS/JS/SVG. npm, Electron veya CDN yok.
- **Workbench Web Paneli** — 3 görünüm (**Tanılama**, **Canlı İzleme**, **Geçmiş**), Koyu/Açık tema, **EN / TR / 中文** dil değiştirici, 6 hücreli özet cetveli, 4 satırlı ağ yolu görünümü, yatay alt puan çubukları, çakışmasız RF spektrum SVG ve tek tıkla **Gizle (Redact)** gizlilik modu.
- **4 Platform Desteği** — **Windows** (`netsh` EN/TR/ZH), **Linux** (`iw`/`nmcli`/`resolvectl`/`ss`), **macOS** (`system_profiler`/`scutil`/`netstat`/`lsof`) ve **Android Termux** (`termux-api` + SELinux güvenli geri dönüşler + `termux-open-url`).
- **Çift Yönlü Bufferbloat + Kaynak Tespiti + SQM Hesaplayıcı** — Boşta / **İndirme** / **Yükleme** gecikmelerini hem yönlendirici hem `1.1.1.1` üzerinde ölçer, sorunun Wi-Fi'den mi ISS'den mi kaynaklandığını belirtir ve `%90` SQM hız sınırlarını önerir.
- **IPv6, CGNAT, Çift NAT & Path MTU (`net_env`)** — Çift yığın IPv6 erişimi, `100.64.0.0/10` CGNAT, Çift NAT ve platforma özel DF Path MTU sorunlarını saptar.
- **SQLite Geçmişi & Önce/Sonra Kıyaslama** — Sonuçları `~/.netpulse/history.db` içinde saklar; bir testi sabitleyerek ayar değişikliklerinin etkisini ölçebilirsiniz.
- **Canlı Kesinti İzleyici (`netpulse watch`)** — Mikro kesintileri ve gecikme patlamalarını otomatik kaydeder.

---

## Kurulum (Windows / Linux / macOS / Termux)

```bash
# Windows, Linux veya macOS
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
python -m pip install -e .
```

- **Linux (isteğe bağlı sistem araçları):** `network-manager` (`nmcli`), `iw`, `iproute2` (`ss`), `traceroute`
- **macOS:** Yerleşik araçlarla (`system_profiler`, `scutil`, `netstat`, `lsof`, `ping -D`) kutudan çıktığı gibi çalışır.
- **Android Termux (rootsuz):** Wi-Fi ve kanal taraması için Play Store/F-Droid'den **Termux:API** uygulamasını yükleyip Konum iznini verin:

```bash
pkg install python git traceroute termux-api
git clone https://github.com/NyxSha/netpulse.git
cd netpulse
pip install -e .
```

## Kullanım

```bash
netpulse run                              # Tam 10 modül denetimi (paralel aşamalı)
netpulse run --profile gaming             # Profiller: full | quick | gaming | wifi | isp
netpulse run --profile isp --isp-ticket rapor.txt
netpulse run --quick --redact --html rapor.html
netpulse watch --target 1.1.1.1 --interval 1
netpulse ui                               # Yerel Web Paneli (http://127.0.0.1:8765)
```

---

## Lisans

MIT Lisansı — ayrıntılar için [LICENSE](LICENSE).
